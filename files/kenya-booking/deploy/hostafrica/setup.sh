#!/usr/bin/env bash
# Put the site on a fresh Ubuntu server (HostAfrica, DigitalOcean, anything Debian).
#
# Run it ONCE, as root, from inside the uploaded copy of the project:
#
#     DOMAIN=xpresstours.co.ke EMAIL=you@gmail.com ./deploy/hostafrica/setup.sh
#
# What it does, in order: installs the packages, creates a system user, creates
# the PostgreSQL database with a random password, writes .env, builds the Python
# environment, loads the database, installs gunicorn under systemd, puts nginx in
# front of it, gets a free HTTPS certificate, turns on the firewall, installs the
# cron jobs, and then checks the site answers.
#
# Safe to run twice: every step checks whether it is already done. It never
# overwrites an existing .env and never touches a database that already has the
# site's tables in it.
#
# Variables (all optional except DOMAIN):
#   DOMAIN   the public hostname, no https:// and no trailing slash
#   EMAIL    address for the HTTPS certificate (Let's Encrypt). Without it the
#            site is set up on plain http and HTTPS is skipped.
#   APP_DIR  where the site lives          (default /srv/xpresstours)
#   APP_USER the Linux user it runs as     (default xpresstours)
#   DB_NAME  database name                 (default xpresstours)
#   DB_USER  database role                 (default xpresstours)
#   PORT     the port gunicorn listens on  (default 3000, loopback only)
#   WORKERS  gunicorn worker processes     (default 2)
#   DUMP     path to a pg_dump file to load instead of the starter prices
#   REPO     git address to clone the code from, if APP_DIR is empty

set -euo pipefail

DOMAIN="${DOMAIN:-}"
EMAIL="${EMAIL:-}"
APP_DIR="${APP_DIR:-/srv/xpresstours}"
APP_USER="${APP_USER:-xpresstours}"
DB_NAME="${DB_NAME:-xpresstours}"
DB_USER="${DB_USER:-xpresstours}"
PORT="${PORT:-3000}"
WORKERS="${WORKERS:-2}"
DUMP="${DUMP:-}"
REPO="${REPO:-}"

say() { printf '\n==> %s\n' "$*"; }
die() { printf '\n!!  %s\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------- good to go?

[ "$(id -u)" = "0" ] || die "Run this as root:  sudo ./deploy/hostafrica/setup.sh"
[ -n "$DOMAIN" ] || die "Set DOMAIN first, for example:
    DOMAIN=xpresstours.co.ke EMAIL=you@gmail.com ./deploy/hostafrica/setup.sh"

DOMAIN="${DOMAIN#http://}"; DOMAIN="${DOMAIN#https://}"; DOMAIN="${DOMAIN%/}"
case "$DOMAIN" in
    */*|*' '*) die "DOMAIN should be just the hostname, e.g. xpresstours.co.ke" ;;
esac

command -v apt-get >/dev/null 2>&1 || die "This script is for Debian and Ubuntu only."

# The code has to be here already, or there has to be a repo to fetch.
if [ ! -f "$APP_DIR/app.py" ]; then
    if [ -n "$REPO" ]; then
        say "Fetching the code into $APP_DIR"
        mkdir -p "$APP_DIR"
        git clone --depth 1 "$REPO" "$APP_DIR"
    else
        die "No site code at $APP_DIR/app.py.

Upload the project first (see deploy/hostafrica/HOSTAFRICA.md, step 4), e.g.:
    rsync -av --exclude .venv --exclude var --exclude backups --exclude .env \\
        ./kenya-booking/ root@THIS-SERVER:$APP_DIR/
or let this script clone it:
    DOMAIN=$DOMAIN REPO=git@github.com:austoh/xpresstours-kenya-booking.git \\
        ./deploy/hostafrica/setup.sh"
    fi
fi

cd "$APP_DIR"

# --------------------------------------------------------------- 1. packages

say "Installing system packages (this takes a couple of minutes)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq \
    python3 python3-venv python3-dev build-essential libpq-dev \
    postgresql postgresql-contrib \
    nginx certbot python3-certbot-nginx \
    git curl rsync cron ufw ca-certificates >/dev/null

systemctl enable --now postgresql >/dev/null 2>&1 || service postgresql start

# A 1 GB server can run out of memory while pip compiles; a little swap prevents
# the install being killed halfway through.
if ! swapon --show | grep -q .; then
    say "Adding 2 GB of swap"
    fallocate -l 2G /swapfile 2>/dev/null || dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
    chmod 600 /swapfile
    mkswap /swapfile >/dev/null
    swapon /swapfile
    grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# ------------------------------------------------------------ 2. the app user

if ! id "$APP_USER" >/dev/null 2>&1; then
    say "Creating the $APP_USER user"
    adduser --system --group --home "$APP_DIR" --shell /bin/bash "$APP_USER" >/dev/null
fi
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
mkdir -p "$APP_DIR/logs" "$APP_DIR/backups"
chown "$APP_USER:$APP_USER" "$APP_DIR/logs" "$APP_DIR/backups"
chmod 700 "$APP_DIR/backups"

# -------------------------------------------------------------- 3. database

say "Making sure the database exists"

# The password is generated once and then read back from .env, so re-running the
# script never changes it under the site's feet.
DB_PASS=""
if [ -f "$APP_DIR/.env" ]; then
    DB_PASS=$(sed -n 's|^DATABASE_URL=postgresql://[^:]*:\([^@]*\)@.*|\1|p' "$APP_DIR/.env" | head -1)
fi
[ -n "$DB_PASS" ] || DB_PASS=$(openssl rand -hex 16)

sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'" | grep -q 1 ||
    sudo -u postgres psql -qc "CREATE ROLE \"$DB_USER\" LOGIN PASSWORD '$DB_PASS'"
# Keep the password in step if .env already had one from an earlier run.
sudo -u postgres psql -qc "ALTER ROLE \"$DB_USER\" PASSWORD '$DB_PASS'" >/dev/null

sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 ||
    sudo -u postgres psql -qc "CREATE DATABASE \"$DB_NAME\" OWNER \"$DB_USER\""

DSN="postgresql://$DB_USER:$DB_PASS@127.0.0.1:5432/$DB_NAME"

# ---------------------------------------------------------------- 4. .env

if [ ! -f "$APP_DIR/.env" ]; then
    say "Writing .env"
    if [ -f "$APP_DIR/.env.example" ]; then
        cp "$APP_DIR/.env.example" "$APP_DIR/.env"
    else
        printf '%s\n' \
            'NOTIFY_EMAIL=' 'SMTP_HOST=' 'SMTP_PORT=587' 'SMTP_TLS=starttls' \
            'SMTP_USER=' 'SMTP_PASSWORD=' 'SMTP_FROM=' \
            'MPESA_ENV=sandbox' 'MPESA_CONSUMER_KEY=' 'MPESA_CONSUMER_SECRET=' \
            'MPESA_SHORTCODE=' 'MPESA_PASSKEY=' 'MPESA_CALLBACK_URL=' \
            'MPESA_TRANSACTION_TYPE=CustomerPayBillOnline' \
            'DEPOSIT_RATE=0.30' 'USD_KES_RATE=129' 'ADMIN_KEY=' 'SECRET_KEY=' \
            'SITE_URL=' 'DATABASE_URL=' > "$APP_DIR/.env"
    fi
    SECRET=$(openssl rand -hex 32)
    ADMIN=$(openssl rand -hex 16)
    python3 - "$APP_DIR/.env" "$DSN" "https://$DOMAIN" "$SECRET" "$ADMIN" "$DOMAIN" <<'PY'
import sys
path, dsn, site, secret, admin, domain = sys.argv[1:7]
lines, wanted = [], {
    "DATABASE_URL": dsn,
    "SITE_URL": site,
    "SECRET_KEY": secret,
    "ADMIN_KEY": admin,
    # Safaricom must be able to reach this exact address from the internet.
    "MPESA_CALLBACK_URL": f"https://{domain}/mpesa/callback",
}
for line in open(path, encoding="utf-8"):
    key = line.split("=", 1)[0].strip()
    if key in wanted and not line.lstrip().startswith("#"):
        lines.append(f"{key}={wanted.pop(key)}\n")
    else:
        lines.append(line)
for key, value in wanted.items():
    lines.append(f"{key}={value}\n")
open(path, "w", encoding="utf-8").writelines(lines)
PY
    chown "$APP_USER:$APP_USER" "$APP_DIR/.env"
    chmod 600 "$APP_DIR/.env"
else
    say "Keeping the .env that is already here"
    # The domain may be new even when .env is not.
    sed -i "s|^SITE_URL=.*|SITE_URL=https://$DOMAIN|" "$APP_DIR/.env"
    sed -i "s|^MPESA_CALLBACK_URL=$|MPESA_CALLBACK_URL=https://$DOMAIN/mpesa/callback|" "$APP_DIR/.env"
fi

# ------------------------------------------------------- 5. Python + packages

say "Installing the Python environment"
if [ ! -x "$APP_DIR/.venv/bin/python" ]; then
    sudo -u "$APP_USER" -H python3 -m venv "$APP_DIR/.venv"
fi
sudo -u "$APP_USER" -H "$APP_DIR/.venv/bin/pip" install --quiet --upgrade pip >/dev/null
sudo -u "$APP_USER" -H "$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"

# ------------------------------------------------------- 6. the actual prices

HAS_TABLES=$(cd "$APP_DIR" && sudo -u "$APP_USER" -H "$APP_DIR/.venv/bin/python" - "$DSN" <<'PY'
import sys
try:
    import psycopg
    with psycopg.connect(sys.argv[1], connect_timeout=5) as conn:
        row = conn.execute("SELECT to_regclass('public.booking')").fetchone()
        print("yes" if row and row[0] else "no")
except Exception:
    print("no")
PY
)

if [ "$HAS_TABLES" = "yes" ]; then
    say "The database already holds the site's tables — leaving the data alone"
elif [ -n "$DUMP" ]; then
    say "Loading the database from $DUMP"
    [ -f "$DUMP" ] || die "No file at $DUMP"
    sudo -u "$APP_USER" -H pg_restore --no-owner --clean --if-exists -d "$DSN" "$DUMP" 2>&1 |
        grep -v 'does not exist, skipping' || true
else
    say "Loading the schema and the starter prices"
    ( cd "$APP_DIR" && sudo -u "$APP_USER" -H env DATABASE_URL="$DSN" \
        "$APP_DIR/.venv/bin/python" deploy/prepare-db.py )
    # price lists, seasons and the 2027 rates; each file is loaded once and the
    # site's own prepare-db.py has already created their tables
    for f in db/seed_web_pricing.sql db/seed_2027_pricing.sql db/seed_staycation_rates_flat.sql \
             db/add_budget_mara_product.sql db/add_kicheche_nanyuki_product.sql \
             db/add_mombasa_city_break.sql db/update_mara_pricing_2026.sql \
             db/fix_mara_stray_seasons.sql db/seed_fx.sql; do
        [ -f "$APP_DIR/$f" ] || continue
        printf '    %s\n' "$f"
        PGPASSWORD="$DB_PASS" psql -q -v ON_ERROR_STOP=1 -h 127.0.0.1 -U "$DB_USER" -d "$DB_NAME" \
            -f "$APP_DIR/$f" || die "Could not load $f — the database is only partly set up.
Run this script again after fixing the error above; it will not duplicate what loaded."
    done
fi

# ------------------------------------------------------------ 7. systemd unit

say "Installing the systemd service"
cat > /etc/systemd/system/xpresstours.service <<UNIT
[Unit]
Description=XpressTours booking site (gunicorn)
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=simple
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$APP_DIR
Environment=PYTHONUNBUFFERED=1
Environment=TZ=Africa/Nairobi
ExecStart=$APP_DIR/.venv/bin/gunicorn --workers $WORKERS --threads 4 --timeout 90 \\
    --graceful-timeout 20 --access-logfile - --error-logfile - \\
    --bind 127.0.0.1:$PORT app:app
Restart=always
RestartSec=3
KillSignal=SIGTERM
TimeoutStopSec=45

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable xpresstours >/dev/null 2>&1 || true
systemctl restart xpresstours

# ------------------------------------------------------------------ 8. nginx

say "Pointing nginx at the site"
if [ -f "$APP_DIR/deploy/nginx/xpresstours.conf" ]; then
    sed "s|xpresstours\\.co\\.ke|$DOMAIN|g" "$APP_DIR/deploy/nginx/xpresstours.conf" \
        > /etc/nginx/sites-available/xpresstours
else
cat > /etc/nginx/sites-available/xpresstours <<CONF
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN;

    # Photos on supplier and hotel records can be a few megabytes.
    client_max_body_size 30m;

    # Everything goes to gunicorn: it serves the pages, the styles, the uploaded
    # photos and the payment callbacks from one place, so nothing is missed.
    location / {
        proxy_pass http://127.0.0.1:$PORT;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 120s;
        proxy_connect_timeout 10s;
    }
}
CONF
fi
ln -sf /etc/nginx/sites-available/xpresstours /etc/nginx/sites-enabled/xpresstours
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

# ------------------------------------------------------------------- 9. HTTPS

if [ -n "$EMAIL" ]; then
    say "Getting the HTTPS certificate for $DOMAIN"
    if certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL" --redirect; then
        say "HTTPS is on"
    else
        say "The certificate did not go through. That is almost always DNS: $DOMAIN
must point at this server before a certificate can be issued. Once it does, run:
    certbot --nginx -d $DOMAIN --redirect -m $EMAIL --agree-tos"
    fi
else
    say "No EMAIL given, so HTTPS was skipped. Add it later with:
    certbot --nginx -d $DOMAIN --redirect -m you@example.com --agree-tos"
fi

# --------------------------------------------------------------- 10. firewall

say "Turning on the firewall (SSH, http, https)"
ufw allow OpenSSH >/dev/null 2>&1 || ufw allow 22/tcp >/dev/null 2>&1 || true
ufw allow 'Nginx Full' >/dev/null 2>&1 || { ufw allow 80/tcp >/dev/null 2>&1; ufw allow 443/tcp >/dev/null 2>&1; } || true
yes | ufw enable >/dev/null 2>&1 || true

# ------------------------------------------------------ 11. the nightly jobs

say "Installing the cron jobs (backups, reminders, price check, updates)"
if sudo -u "$APP_USER" -H "$APP_DIR/deploy/install-cron.sh" >/dev/null 2>&1; then
    say "Cron jobs installed for $APP_USER"
else
    say "The cron jobs did not install. Add them by hand with:
    sudo -u $APP_USER crontab -e     (the lines are in deploy/calito.cron)"
fi
systemctl enable --now cron >/dev/null 2>&1 || service cron start || true

# --------------------------------------------------------------- 12. does it answer?

say "Checking the site"
ok=no
for _ in $(seq 1 20); do
    if curl -fsS --max-time 4 "http://127.0.0.1:$PORT/book" >/dev/null 2>&1; then ok=yes; break; fi
    sleep 1
done

if [ "$ok" = "yes" ]; then
    printf '\nThe site is running.\n\n'
    printf '    https://%s\n\n' "$DOMAIN"
    printf 'If that address does not load yet, the domain is still pointing here (DNS can\n'
    printf 'take a few hours) — the site itself is answering on the server.\n\n'
else
    printf '\nThe site did not answer on port %s. See what happened with:\n\n' "$PORT"
    printf '    systemctl status xpresstours\n    journalctl -u xpresstours -n 50 --no-pager\n\n'
    exit 1
fi

cat <<SUMMARY
Where things are
    code        $APP_DIR
    settings    $APP_DIR/.env          (edit, then: systemctl restart xpresstours)
    database    $DB_NAME, user $DB_USER on 127.0.0.1:5432
    backups     $APP_DIR/backups/      (one a night at 02:15, kept 14 days)
    logs        journalctl -u xpresstours -f   and  $APP_DIR/logs/

Day to day
    systemctl restart xpresstours      restart after changing .env
    systemctl status xpresstours       is it running?
    $APP_DIR/deploy/update.sh          pull the latest code and restart
    $APP_DIR/deploy/backup.sh          take a backup now
    $APP_DIR/deploy/hostafrica/restore-dump.sh FILE    put a backup back
SUMMARY
