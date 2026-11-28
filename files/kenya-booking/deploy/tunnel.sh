#!/usr/bin/env bash
# Keep a public HTTPS address for /mpesa/callback in front of the local site.
#
# Safaricom posts the payment result to whatever MPESA_CALLBACK_URL holds, so the
# value in .env must always match a tunnel that is actually running. This script
# starts the tunnel, works out the address it was given, rewrites .env when that
# address differs from the stored one, and restarts the site so it picks the new
# value up. Re-running it is safe: a healthy tunnel is left alone.
#
# Usage:  ./deploy/tunnel.sh
#
# Two providers:
#   ngrok       — needs NGROK_AUTHTOKEN in .env. Your free ngrok dev domain
#                 (e.g. calm-otter-42.ngrok-free.dev) never changes, so the
#                 callback address is stable across restarts. NGROK_DOMAIN is
#                 optional; without it the script asks ngrok which dev domain
#                 it used.
#   cloudflare  — quick tunnel, no account, but a NEW random address on every
#                 start (https://<random>.trycloudflare.com). Fine for tests.
#   cloudflare-named — your own domain through a Cloudflare named tunnel, which
#                 is also the CDN: visitors are served from the Cloudflare edge
#                 nearest them. Needs CLOUDFLARE_TUNNEL_TOKEN and CDN_HOSTNAME;
#                 see deploy/cdn.md for the account side.
#
# Pick one with TUNNEL_PROVIDER=ngrok|cloudflare|cloudflare-named in .env.
# Left blank, it uses cloudflare-named when CLOUDFLARE_TUNNEL_TOKEN is filled
# in, ngrok when NGROK_AUTHTOKEN is filled in, and cloudflare otherwise.
set -euo pipefail

cd "$(dirname "$0")/.."

APPDIR="$(pwd)"
PORT="${PORT:-3000}"
LOCAL_URL="http://127.0.0.1:${PORT}"
LOG="$APPDIR/tunnel.log"
PID_FILE="$APPDIR/tunnel.pid"
ENV_FILE="$APPDIR/.env"
NGROK_WEB_PORT="${NGROK_WEB_PORT:-4040}"

env_get() {
  [ -f "$ENV_FILE" ] || return 0
  grep -E "^$1=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d= -f2- \
    | sed -e 's/[[:space:]]*$//' || true
}

# ------------------------------------------------------------- which provider?
PROVIDER="$(env_get TUNNEL_PROVIDER)"
case "$PROVIDER" in
  named) PROVIDER=cloudflare-named ;;
  quick) PROVIDER=cloudflare ;;
esac
if [ -z "$PROVIDER" ]; then
  if [ -n "$(env_get CLOUDFLARE_TUNNEL_TOKEN)" ]; then
    PROVIDER=cloudflare-named
  elif [ -n "$(env_get NGROK_AUTHTOKEN)" ]; then
    PROVIDER=ngrok
  else
    PROVIDER=cloudflare
  fi
fi
case "$PROVIDER" in
  ngrok|cloudflare|cloudflare-named) ;;
  *) echo "TUNNEL_PROVIDER must be ngrok, cloudflare or cloudflare-named (got '$PROVIDER')." >&2; exit 1 ;;
esac

# The public hostname a named tunnel answers on (no scheme, no trailing slash).
CDN_HOSTNAME="$(env_get CDN_HOSTNAME)"
CDN_HOSTNAME="${CDN_HOSTNAME#https://}"
CDN_HOSTNAME="${CDN_HOSTNAME#http://}"
CDN_HOSTNAME="${CDN_HOSTNAME%%/*}"

PROVIDER_FILE="$APPDIR/tunnel.provider"

tunnel_pid() {
  local pid
  pid="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then echo "$pid"; fi
}

find_bin() {
  local name="$1" fallback="$2"
  local bin
  bin="$(command -v "$name" || true)"
  if [ -z "$bin" ] && [ -x "$fallback" ]; then bin="$fallback"; fi
  printf '%s' "$bin"
}

# Check what this provider needs BEFORE disturbing a tunnel that works.
require_prerequisites() {
  if [ "$PROVIDER" = ngrok ]; then
    if [ -z "$(find_bin ngrok /tmp/ngrok)" ]; then
      echo "ngrok not found. Install it with:" >&2
      echo "  curl -fsSL -o /tmp/ngrok.zip \\" >&2
      echo "    https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.zip \\" >&2
      echo "  && unzip -o /tmp/ngrok.zip -d /usr/local/bin && chmod +x /usr/local/bin/ngrok" >&2
      exit 1
    fi
    if [ -z "$(env_get NGROK_AUTHTOKEN)" ]; then
      echo "NGROK_AUTHTOKEN is empty in .env — add your ngrok authtoken first." >&2
      exit 1
    fi
  elif [ "$PROVIDER" = cloudflare-named ]; then
    if [ -z "$(env_get CLOUDFLARE_TUNNEL_TOKEN)" ]; then
      echo "CLOUDFLARE_TUNNEL_TOKEN is empty in .env." >&2
      echo "Create the tunnel in the Cloudflare dashboard and paste its token" >&2
      echo "there — deploy/cdn.md walks through it." >&2
      exit 1
    fi
    if [ -z "$CDN_HOSTNAME" ]; then
      echo "CDN_HOSTNAME is empty in .env (e.g. xpresstours.com)." >&2
      exit 1
    fi
    if [ -z "${CLOUDFLARED:-}$(find_bin cloudflared /tmp/cloudflared)" ]; then
      echo "cloudflared not found. Install it with:" >&2
      echo "  curl -fsSL -o /usr/local/bin/cloudflared \\" >&2
      echo "    https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \\" >&2
      echo "  && chmod +x /usr/local/bin/cloudflared" >&2
      exit 1
    fi
  else
    if [ -z "${CLOUDFLARED:-}$(find_bin cloudflared /tmp/cloudflared)" ]; then
      echo "cloudflared not found. Install it with:" >&2
      echo "  curl -fsSL -o /usr/local/bin/cloudflared \\" >&2
      echo "    https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \\" >&2
      echo "  && chmod +x /usr/local/bin/cloudflared" >&2
      echo "…or set TUNNEL_PROVIDER=ngrok and fill in NGROK_AUTHTOKEN." >&2
      exit 1
    fi
  fi
}

require_prerequisites

# ------------------------------------------------------------- address lookups
cloudflare_url() {
  grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" 2>/dev/null | head -1 || true
}

ngrok_api_url() {
  curl -fsS --max-time 3 "http://127.0.0.1:${NGROK_WEB_PORT}/api/tunnels" 2>/dev/null \
    | python3 -c 'import json,sys
try:
    data = json.load(sys.stdin)
except Exception:
    raise SystemExit(1)
urls = [t.get("public_url", "") for t in data.get("tunnels", [])]
urls = [u for u in urls if u.startswith("https://")]
print(urls[0] if urls else "")' 2>/dev/null || true
}

ngrok_domain() {
  local d
  d="$(env_get NGROK_DOMAIN)"
  d="${d#https://}"; d="${d#http://}"; d="${d%%/*}"
  printf '%s' "$d"
}

current_url() {
  case "$PROVIDER" in
    ngrok) ngrok_api_url ;;
    cloudflare-named) [ -n "$CDN_HOSTNAME" ] && printf 'https://%s' "$CDN_HOSTNAME" || true ;;
    *) cloudflare_url ;;
  esac
}

# ---------------------------------------------------------------- already up?
OLD_PID="$(tunnel_pid)"
if [ -n "$OLD_PID" ]; then
  LIVE="$(current_url)"
  OLD_PROVIDER="$(cat "$PROVIDER_FILE" 2>/dev/null || true)"
  if [ -n "$LIVE" ] && { [ -z "$OLD_PROVIDER" ] || [ "$OLD_PROVIDER" = "$PROVIDER" ]; }; then
    echo "Tunnel already running ($PROVIDER): $LIVE"
    echo "Callback:  $LIVE/mpesa/callback"
    exit 0
  fi
  if [ -n "$OLD_PROVIDER" ] && [ "$OLD_PROVIDER" != "$PROVIDER" ]; then
    echo "Switching tunnel from $OLD_PROVIDER to $PROVIDER (stopping pid $OLD_PID)…"
  else
    echo "Existing tunnel process $OLD_PID is not serving an address — restarting it…"
  fi
  kill "$OLD_PID" 2>/dev/null || true
  sleep 1
fi

# --------------------------------------------------------------- start tunnel
start_cloudflare() {
  local bin
  bin="${CLOUDFLARED:-}"
  [ -z "$bin" ] && bin="$(find_bin cloudflared /tmp/cloudflared)"
  : > "$LOG"
  nohup "$bin" tunnel --url "$LOCAL_URL" --no-autoupdate \
    >>"$LOG" 2>&1 </dev/null &
  TUNNEL_PID=$!
}

start_named() {
  local bin token
  bin="${CLOUDFLARED:-}"
  [ -z "$bin" ] && bin="$(find_bin cloudflared /tmp/cloudflared)"
  token="$(env_get CLOUDFLARE_TUNNEL_TOKEN)"
  : > "$LOG"
  # TUNNEL_TOKEN in the environment keeps the token out of `ps` output.
  TUNNEL_TOKEN="$token" nohup "$bin" tunnel --no-autoupdate run \
    >>"$LOG" 2>&1 </dev/null &
  TUNNEL_PID=$!
}

start_ngrok() {
  local bin token domain
  bin="$(find_bin ngrok /tmp/ngrok)"
  token="$(env_get NGROK_AUTHTOKEN)"
  # ngrok keeps the token in its own config file, so it never shows up in `ps`.
  "$bin" config add-authtoken "$token" >/dev/null

  domain="$(ngrok_domain)"
  local args=(http "$PORT" --log "$LOG" --log-format logfmt \
              --web-addr "127.0.0.1:${NGROK_WEB_PORT}")
  if [ -n "$domain" ]; then
    args+=(--url "https://${domain}")
  fi
  : > "$LOG"
  nohup "$bin" "${args[@]}" >>"$LOG" 2>&1 </dev/null &
  TUNNEL_PID=$!
}

case "$PROVIDER" in
  ngrok) start_ngrok ;;
  cloudflare-named) start_named ;;
  *) start_cloudflare ;;
esac

disown "$TUNNEL_PID" 2>/dev/null || true
echo "$TUNNEL_PID" > "$PID_FILE"
echo "$PROVIDER" > "$PROVIDER_FILE"
if ! kill -0 "$TUNNEL_PID" 2>/dev/null; then
  echo "$PROVIDER exited immediately; see $LOG" >&2
  tail -20 "$LOG" >&2
  exit 1
fi

NEW_URL=""
for _ in $(seq 1 40); do
  sleep 1
  NEW_URL="$(current_url)"
  [ -n "$NEW_URL" ] && break
done

if [ -z "$NEW_URL" ]; then
  echo "Tunnel did not report an address. Last lines of $LOG:" >&2
  tail -20 "$LOG" >&2
  exit 1
fi

# A tunnel that answers nothing is worse than no tunnel: the callback would be
# accepted by ngrok/Cloudflare and never reach the site. A brand-new CDN hostname
# can take a few seconds to resolve, so the check is retried before giving up.
REACHABLE=0
for _ in $(seq 1 10); do
  if curl -fsS -o /dev/null --max-time 15 \
        -A 'Calito-tunnel-check/1.0' -H 'ngrok-skip-browser-warning: 1' \
        "$NEW_URL/" 2>/dev/null; then
    REACHABLE=1
    break
  fi
  sleep 3
done
if [ "$REACHABLE" = 0 ]; then
  echo "Tunnel address $NEW_URL is not answering. Last lines of $LOG:" >&2
  tail -20 "$LOG" >&2
  exit 1
fi

CALLBACK="$NEW_URL/mpesa/callback"

# set_env KEY VALUE — rewrite that one line of .env and leave the rest untouched.
# Returns 1 (and says nothing) when the value is already right.
set_env() {
  local key="$1" value="$2"
  if [ "$(env_get "$key")" = "$value" ]; then return 1; fi
  if grep -qE "^${key}=" "$ENV_FILE"; then
    python3 - "$ENV_FILE" "$key" "$value" <<'PY'
import re, sys
path, key, value = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(path, encoding="utf-8").read()
new, n = re.subn(r"(?m)^" + re.escape(key) + r"=.*$", key + "=" + value, text)
if n != 1:
    raise SystemExit("could not update " + key)
open(path, "w", encoding="utf-8").write(new)
PY
  else
    printf '\n%s=%s\n' "$key" "$value" >> "$ENV_FILE"
  fi
  echo "Updated .env: $key=$value"
  return 0
}

# The site reads .env at startup, so a changed value needs a restart.
restart_site() {
  local app_pid listener_pid
  # Find the process actually holding the port: server.pid can be stale after a
  # reboot, and starting a second copy would just fail with EADDRINUSE.
  app_pid="$(cat "$APPDIR/server.pid" 2>/dev/null || true)"
  if [ -z "$app_pid" ] || ! kill -0 "$app_pid" 2>/dev/null; then
    app_pid="$(ss -ltnp 2>/dev/null | grep ":${PORT}" | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2)"
  fi
  if [ -n "$app_pid" ] && kill -0 "$app_pid" 2>/dev/null; then
    echo "Restarting the site (stopping pid $app_pid) so it reads the new address…"
    kill "$app_pid" 2>/dev/null || true
    sleep 2
  fi
  if [ -f "$APPDIR/.venv/bin/python" ]; then
    nohup "$APPDIR/.venv/bin/python" "$APPDIR/app.py" \
      >>"$APPDIR/server.log" 2>&1 </dev/null &
    disown $! 2>/dev/null || true
    for _ in $(seq 1 20); do
      sleep 1
      if curl -fsS -o /dev/null "$LOCAL_URL/" 2>/dev/null; then break; fi
    done
    # The real listener PID (python may be wrapped), so later restarts kill the
    # right process instead of starting a second copy on the same port.
    listener_pid="$(ss -ltnp 2>/dev/null | grep ":${PORT}" | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2)"
    [ -n "$listener_pid" ] && echo "$listener_pid" > "$APPDIR/server.pid"
    echo "Restarted the site (pid ${listener_pid:-unknown}); local check: $(curl -s -o /dev/null -w '%{http_code}' "$LOCAL_URL/")"
  else
    echo ".venv/bin/python is missing — start the site, then re-run this script." >&2
  fi
}

CHANGED=0
set_env MPESA_CALLBACK_URL "$CALLBACK" && CHANGED=1
if [ "$PROVIDER" = cloudflare-named ]; then
  # On your own domain, links in emails and the Paystack return address must
  # point at the public site, never at localhost.
  set_env SITE_URL "$NEW_URL" && CHANGED=1
fi

if [ "$CHANGED" = 0 ]; then
  echo "Address unchanged: $CALLBACK"
else
  restart_site
fi

echo "Public site: $NEW_URL/"
echo "Callback is live at: $CALLBACK"
if [ "$PROVIDER" = cloudflare-named ]; then
  echo "Next: ./deploy/cdn-check.sh $NEW_URL   (proves the CDN is caching)"
fi
