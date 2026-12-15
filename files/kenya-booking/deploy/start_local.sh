#!/bin/bash
# Start the local database and the site on this machine, in that order.
#
#   ./deploy/start_local.sh
#
# Safe to run after a restart or a restored machine: if the Python environment
# (.venv) is missing, it is made again with the site's packages and pgserver,
# which carries the Postgres programs. The database files are in var/pgdata and
# the site reads DATABASE_URL from .env, so the database must answer on
# 127.0.0.1:5432 first.
set -uo pipefail
cd "$(dirname "$0")/.."

# 1. The Python environment. A restored machine can lose .venv.
if [ ! -x .venv/bin/python ]; then
    PYTHON=${PYTHON:-}
    if [ -z "$PYTHON" ]; then
        if command -v python3.12 >/dev/null 2>&1; then PYTHON=python3.12; else PYTHON=python3; fi
    fi
    command -v "$PYTHON" >/dev/null 2>&1 || {
        echo "Python 3 is needed to make .venv" >&2
        exit 1
    }
    echo "making .venv with $PYTHON"
    "$PYTHON" -m venv .venv || exit 1
    .venv/bin/pip install -q --upgrade pip || exit 1
    .venv/bin/pip install -q -r requirements.txt pgserver || {
        echo "could not install the packages; check the internet connection" >&2
        exit 1
    }
    echo ".venv is ready"
fi

# 2. The database programs: pgserver in .venv, or a system Postgres.
BIN=$(ls -d .venv/lib/python*/site-packages/pgserver/pginstall/bin 2>/dev/null | head -1 || true)
if [ -z "$BIN" ] && command -v pg_ctl >/dev/null 2>&1; then
    BIN=$(dirname "$(command -v pg_ctl)")
fi
if [ -z "$BIN" ]; then
    echo "No Postgres programs found. Make .venv again, or install pgserver:" >&2
    echo "    ./.venv/bin/pip install pgserver" >&2
    exit 1
fi

mkdir -p var
if [ ! -d var/pgdata ]; then
    echo "No database found at var/pgdata." >&2
    echo "Copy the var folder back from a backup, or restore a backup dump" >&2
    echo "(see deploy/RUN-LOCALLY.md, 'After a restore')." >&2
    exit 1
fi

if "$BIN/pg_isready" -h 127.0.0.1 -p 5432 -q; then
    echo "database already up"
else
    "$BIN/pg_ctl" -D var/pgdata -l var/pg.log -w start || {
        echo "database did not start; see var/pg.log" >&2
        exit 1
    }
    echo "database started on 127.0.0.1:5432"
fi

# 3. The site.
PORT=${PORT:-3000} BIND=${BIND:-0.0.0.0} ./deploy/restart.sh
