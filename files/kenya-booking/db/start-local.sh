#!/usr/bin/env bash
# Start (or stop) the site's PostgreSQL database from its permanent copy.
#
#   ./db/start-local.sh          start it if it is not already running
#   ./db/start-local.sh stop     stop it cleanly
#
# The data lives in var/pg/data, inside the project, so restarting the site or
# the machine never loses bookings. The PostgreSQL programs come from the
# `pgserver` package in .venv (pip install pgserver) or from a system install.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="$ROOT/var/pg/data"
SOCK="$ROOT/var/pg"
LOG="$ROOT/var/pg/postgres.log"

find_bin() {
  if [ -n "${PGSERVER_BIN:-}" ] && [ -x "$PGSERVER_BIN/pg_ctl" ]; then
    echo "$PGSERVER_BIN"
    return
  fi
  local venv_bin
  venv_bin="$(ls -d "$ROOT"/.venv/lib/python*/site-packages/pgserver/pginstall/bin 2>/dev/null | head -1 || true)"
  if [ -n "$venv_bin" ] && [ -x "$venv_bin/pg_ctl" ]; then
    echo "$venv_bin"
    return
  fi
  if command -v pg_ctl >/dev/null 2>&1; then
    dirname "$(command -v pg_ctl)"
    return
  fi
  echo ""
}

BIN="$(find_bin)"

if [ "${1:-start}" = "stop" ]; then
  if [ -z "$BIN" ]; then
    echo "PostgreSQL programs not found; nothing to stop." >&2
    exit 1
  fi
  "$BIN/pg_ctl" -D "$DATA" -m fast stop
  exit 0
fi

if [ ! -d "$DATA" ]; then
  echo "No database found at $DATA." >&2
  echo "If this is a fresh checkout, create it with:" >&2
  echo "  createdb mk_pricing && psql -d mk_pricing -f db/schema.sql" >&2
  exit 1
fi

if [ -z "$BIN" ]; then
  echo "PostgreSQL programs are not installed." >&2
  echo "Install them into the project's environment with:" >&2
  echo "  ./.venv/bin/pip install pgserver" >&2
  exit 1
fi

mkdir -p "$SOCK"

if "$BIN/pg_isready" -h 127.0.0.1 -p 5432 -q; then
  echo "Database already running on 127.0.0.1:5432."
  exit 0
fi

"$BIN/pg_ctl" -D "$DATA" -l "$LOG" \
  -o "-k $SOCK -c listen_addresses=127.0.0.1 -p 5432" start

echo "Database started. Bookings live in $DATA."
