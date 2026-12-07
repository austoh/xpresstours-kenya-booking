#!/usr/bin/env bash
# Put a database backup back — on the server, or on a laptop.
#
#     ./deploy/hostafrica/restore-dump.sh backups/calito-2026-12-07.dump
#
# It REPLACES everything in the site's database with what is in the file, so it
# asks first. That is what you want when moving the real prices and bookings from
# a working copy onto a new server, or when undoing a mistake.
#
# The dump is a normal pg_dump custom-format file, which is what deploy/backup.sh
# writes.

set -euo pipefail
cd "$(dirname "$0")/../.."
PROJECT=$(pwd)

FILE="${1:-}"
if [ -z "$FILE" ] || [ "$FILE" = "-h" ] || [ "$FILE" = "--help" ]; then
    echo "usage: $0 path/to/file.dump [--yes]" >&2
    echo "       (deploy/backup.sh writes files like backups/calito-2026-12-07.dump)" >&2
    exit 1
fi
[ -f "$FILE" ] || { echo "No file at $FILE" >&2; exit 1; }

URL=$("$PROJECT/.venv/bin/python" -c 'import env_file; print(env_file.database_url())')
[ -n "$URL" ] || { echo "DATABASE_URL is not set in .env" >&2; exit 1; }

if [ "${2:-}" != "--yes" ]; then
    printf 'This replaces everything in the database with the contents of\n    %s\nType "yes" to go ahead: ' "$FILE"
    read -r answer
    [ "$answer" = "yes" ] || { echo "Nothing was changed."; exit 0; }
fi

STOP_SERVICE=""
if systemctl list-unit-files 2>/dev/null | grep -q '^xpresstours\.service'; then
    STOP_SERVICE=yes
    systemctl stop xpresstours
fi

pg_restore --no-owner --clean --if-exists -d "$URL" "$FILE" 2>&1 |
    grep -v 'does not exist, skipping' || true

# Whatever the dump held, the site may be newer than it: this adds any table or
# column that arrived since the dump was taken. It never removes data.
"$PROJECT/.venv/bin/python" deploy/prepare-db.py || true

if [ -n "$STOP_SERVICE" ]; then
    systemctl start xpresstours
fi

# Count something we can see, so a silent failure is not reported as success.
COUNT=$(psql "$URL" -tAc "select count(*) from package" 2>/dev/null || echo "?")
echo "Restored $FILE — the database now holds $COUNT packages."
echo "If the site is not answering, check: systemctl status xpresstours"
