#!/usr/bin/env bash
# Bring the whole site back up in one step, or check that it is up.
#
#   ./preview.sh          start the database and the site, then check it answers
#   ./preview.sh status   just check it answers
#   ./preview.sh stop     stop the site (the database keeps running, as on a server)
#
# The site runs in two parts: PostgreSQL, which holds the bookings, and the
# gunicorn server, which serves the pages. Starting only one of them is the usual
# reason a page says it cannot reach the records, so this starts both in order
# and waits for the site to actually answer before saying it is ready.
#
# A fresh copy of the project may not have its Python packages yet (they are
# rebuilt, not copied, when a machine is restored). If .venv is missing this
# installs them from requirements.txt plus pgserver, which supplies PostgreSQL.
#
# PORT can be overridden: PORT=3001 ./preview.sh

set -uo pipefail
cd "$(dirname "$0")"

PORT=${PORT:-3000}
URL="http://127.0.0.1:$PORT/"

answers() {
    curl -fsS -o /dev/null --max-time 5 "$URL"
}

status() {
    if answers; then
        echo "The site is up on port $PORT."
        return 0
    fi
    echo "The site is not answering on port $PORT."
    return 1
}

case "${1:-start}" in
    status)
        status
        exit $?
        ;;
    stop)
        PID=""
        if command -v ss >/dev/null 2>&1; then
            PID=$(ss -ltnp "sport = :$PORT" 2>/dev/null | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2 || true)
        fi
        if [ -z "$PID" ] && [ -f server.pid ]; then
            PID=$(cat server.pid 2>/dev/null || true)
        fi
        # A port belongs to the worker that accepts connections, but the worker's
        # parent is the gunicorn master. Killing only the worker leaves the master
        # to start a fresh one, so the site would still answer. Stop the master.
        if [ -n "$PID" ] && [ -r "/proc/$PID/stat" ]; then
            PARENT=$(awk '{print $4}' "/proc/$PID/stat" 2>/dev/null || true)
            if [ -n "$PARENT" ] && tr '\0' ' ' < "/proc/$PARENT/cmdline" 2>/dev/null | grep -q gunicorn; then
                PID="$PARENT"
            fi
        fi
        if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
            kill "$PID" 2>/dev/null || true
            echo "Stopped the site (pid $PID)."
        else
            echo "The site was not running."
        fi
        exit 0
        ;;
esac

# 1. The Python packages the site needs, from requirements.txt.
if [ ! -x .venv/bin/python3 ]; then
    echo "Setting up the site's Python packages (this takes a minute)..."
    python3 -m venv .venv || { echo "Could not create .venv; is python3 installed?" >&2; exit 1; }
    .venv/bin/pip install -q --upgrade pip
    .venv/bin/pip install -q -r requirements.txt
fi
if ! .venv/bin/python3 -c "import pgserver" >/dev/null 2>&1; then
    echo "Installing the database program (pgserver)..."
    .venv/bin/pip install -q pgserver
fi

# 2. PostgreSQL, where the bookings and the contacts list live.
if ! ./db/start-local.sh >/dev/null 2>&1; then
    echo "Could not start the database; run ./db/start-local.sh on its own to see why." >&2
    exit 1
fi

# 3. The server, through the same script a deploy uses so there is one way to
#    restart it. It replaces whatever is already on the port. BIND widens the
#    listen address so a preview on another machine can reach it; the live site
#    keeps its loopback default.
if ! PORT="$PORT" BIND=0.0.0.0 ./deploy/restart.sh >/dev/null 2>&1; then
    echo "The server did not start; run PORT=$PORT ./deploy/restart.sh on its own to see why." >&2
    exit 1
fi

# 4. Wait for a real answer, not just for the process to exist.
for _ in $(seq 1 30); do
    if answers; then
        echo "The site is up on port $PORT."
        exit 0
    fi
    sleep 1
done

echo "The server started but the site is not answering on port $PORT; see server.log." >&2
exit 1
