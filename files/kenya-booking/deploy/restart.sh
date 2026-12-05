#!/bin/bash
# Restart the gunicorn that serves the site, or start it if it is not running.
#
#   ./deploy/restart.sh
#
# A reload (HUP) would be gentler, but it cannot be trusted as a check: while the
# new workers are booting, the old ones keep answering, so a site that comes back
# for a second looks healthy even when the new code cannot start at all. This
# script stops the old server, waits for it to go, and starts a fresh one, so
# anything answering afterwards is running the code on disk. The gap is about a
# second; --graceful-timeout lets a request that is already in flight finish.
#
# PORT, WORKERS and THREADS can be overridden. BIND is the address gunicorn
# listens on; it stays loopback because the live site is reached through the
# Cloudflare tunnel, and only a preview on another machine needs to widen it:
#   PORT=3001 ./deploy/restart.sh
#   BIND=0.0.0.0 ./deploy/restart.sh

set -uo pipefail
cd "$(dirname "$0")/.."

PORT=${PORT:-3000}
BIND=${BIND:-127.0.0.1}
WORKERS=${WORKERS:-2}
THREADS=${THREADS:-4}
PIDFILE=server.pid

# Whoever is listening on the port is the process to restart, so a server started
# by hand or by systemd is handled too instead of a second one being started on
# the same port. The pidfile is only a shortcut.
listening_pid() {
    local pid=""
    if command -v ss >/dev/null 2>&1; then
        pid=$(ss -ltnp "sport = :$PORT" 2>/dev/null | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2 || true)
    fi
    if [ -z "$pid" ] && command -v lsof >/dev/null 2>&1; then
        pid=$(lsof -ti "tcp:$PORT" -sTCP:LISTEN 2>/dev/null | head -1 || true)
    fi
    if [ -z "$pid" ] && command -v fuser >/dev/null 2>&1; then
        pid=$(fuser -n tcp "$PORT" 2>/dev/null | tr -s ' ' '\n' | grep -E '^[0-9]+$' | head -1 || true)
    fi
    printf '%s' "$pid"
}

# A process that has exited but has not been collected by its parent still answers
# kill -0, and on a machine whose first process does not reap them it does so for
# ever. Those are stopped, not running.
still_running() {
    local pid=$1 state
    kill -0 "$pid" 2>/dev/null || return 1
    if [ -r "/proc/$pid/stat" ]; then
        state=$(sed 's/.*) //' "/proc/$pid/stat" 2>/dev/null | cut -c1)
        case "$state" in Z|X|x) return 1 ;; esac
    fi
    return 0
}

is_gunicorn() {
    local pid=$1 cmd
    [ -n "$pid" ] || return 1
    still_running "$pid" || return 1
    if [ -r "/proc/$pid/cmdline" ]; then
        cmd=$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null || true)
        case "$cmd" in *gunicorn*) return 0 ;; *) return 1 ;; esac
    fi
    return 0   # no /proc to ask (macOS): trust the caller
}

# The pidfile can be stale, or point at a server that has since moved to another
# port, so the pid in it is only used when it really is a gunicorn.
PID=""
for candidate in "$(cat "$PIDFILE" 2>/dev/null || true)" "$(listening_pid)"; do
    if is_gunicorn "$candidate"; then
        PID=$candidate
        break
    fi
done

if [ -n "$PID" ]; then
    kill -TERM "$PID" 2>/dev/null || true
    # gunicorn gives its workers up to their graceful timeout (30 seconds by
    # default) to finish what they are doing, so a short wait here would declare
    # a perfectly healthy server stuck.
    for _ in $(seq 1 40); do
        still_running "$PID" || break
        sleep 1
    done
    if still_running "$PID"; then
        echo "$(date '+%F %T') the old server (pid $PID) would not stop after 40 seconds; killing it" >&2
        kill -KILL "$PID" 2>/dev/null || true
        sleep 2
        if still_running "$PID"; then
            echo "$(date '+%F %T') pid $PID is still there after a kill; not starting a second server on port $PORT" >&2
            exit 1
        fi
    fi
    echo "$(date '+%F %T') stopped the old server (pid $PID)"
fi

# Nothing should be on the port now. If something is, a supervisor such as systemd
# has already put a server back — and it is running the code on disk, so leave it.
STILL=$(listening_pid || true)
if [ -n "$STILL" ]; then
    echo "$STILL" > "$PIDFILE"
    echo "$(date '+%F %T') port $PORT picked up again by pid $STILL (a supervisor?); leaving it to serve"
    exit 0
fi

rm -f "$PIDFILE"
mkdir -p logs
nohup ./.venv/bin/gunicorn -w "$WORKERS" --threads "$THREADS" --graceful-timeout 20 \
    -b "$BIND:$PORT" --timeout 60 --pid "$PIDFILE" app:app \
    >> logs/gunicorn.log 2>&1 9>&- &
echo "$(date '+%F %T') started gunicorn on port $PORT"
