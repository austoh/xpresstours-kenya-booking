#!/bin/bash
# Put pushed changes live: pull from GitHub, then reload the server.
#
#   ./deploy/update.sh        (by hand, or from cron every couple of minutes)
#
# Written to be harmless when there is nothing to do: with no new commits it
# exits without touching anything and without writing to the log, so cron sends
# no mail on a normal day. When there is something to deploy it writes one line
# per step to logs/update.log.
#
# It refuses to pull over files somebody edited on the server, installs new
# requirements when they changed, and if the new code does not answer it goes
# back to the commit that was running and reloads that instead — the site is
# never left on a checkout that does not serve.

set -uo pipefail
cd "$(dirname "$0")/.."
PROJECT=$(pwd)

PORT=${PORT:-3000}
BRANCH=${BRANCH:-main}
LOG=$PROJECT/logs/update.log
mkdir -p "$PROJECT/logs"

say() { echo "$(date '+%F %T') $*" >> "$LOG"; }

# One run at a time. Two pulls at the same moment would fight over the checkout.
if command -v flock >/dev/null 2>&1; then
    exec 9>"$PROJECT/logs/update.lock"
    if ! flock -n 9; then
        exit 0
    fi
else
    say "no 'flock' command on this machine, so runs are not locked against each other"
fi

# Which remote to pull from: REMOTE if it is set, then whatever this branch
# tracks, then the two names the project has used (github, origin).
choose_remote() {
    if [ -n "${REMOTE:-}" ]; then printf '%s\n' "$REMOTE"; return; fi
    local upstream
    upstream=$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)
    if [ -n "$upstream" ]; then printf '%s\n' "${upstream%%/*}"; return; fi
    local candidate
    for candidate in github origin upstream; do
        if git remote get-url "$candidate" >/dev/null 2>&1; then
            printf '%s\n' "$candidate"
            return
        fi
    done
}

REMOTE=$(choose_remote)
if [ -z "$REMOTE" ]; then
    say "no git remote named github or origin on this machine; cannot pull"
    exit 0
fi

if ! git fetch --quiet "$REMOTE" "$BRANCH" 2>>"$LOG"; then
    say "could not reach $REMOTE ($BRANCH) — offline, or the deploy key is not working. Nothing changed."
    exit 0
fi

TARGET=$(git rev-parse FETCH_HEAD)
CURRENT=$(git rev-parse HEAD)
if [ "$TARGET" = "$CURRENT" ]; then
    exit 0   # nothing new
fi

# A commit that was already tried and did not answer is not tried again: without
# this, a broken push would be deployed, rolled back and logged every two
# minutes until somebody fixed it. The next push moves past it on its own.
FAILED=$PROJECT/logs/update.failed
if [ -f "$FAILED" ] && [ "$(cat "$FAILED" 2>/dev/null)" = "$TARGET" ]; then
    exit 0
fi

# A file edited on the server would be overwritten by the pull. Stop and say so
# in the log rather than lose somebody's fix.
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    say "$REMOTE has new commits, but files here have been edited by hand:"
    git status --short --untracked-files=no >> "$LOG" 2>&1
    say "nothing was pulled. Commit or undo those edits and the next run will go ahead."
    exit 0
fi

if ! git merge --ff-only "$TARGET" >/dev/null 2>>"$LOG"; then
    say "could not fast-forward to $TARGET (this branch has commits of its own?). Left everything as it was."
    exit 1
fi
say "deploying $(git log --format='%h %s' -1)"

healthy() {
    local attempt
    for attempt in $(seq 1 30); do
        if curl -fsS --max-time 3 "http://127.0.0.1:$PORT/" >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    return 1
}

go_back() {
    echo "$TARGET" > "$FAILED"
    git reset --hard "$CURRENT" >/dev/null 2>&1
    if [ -n "${REQS_CHANGED:-}" ]; then
        ./.venv/bin/pip install --quiet -r requirements.txt >>"$LOG" 2>&1 || true
    fi
    # 9>&- so the new server does not inherit the run lock: a gunicorn holding
    # it would block every future run until it was restarted.
    ./deploy/restart.sh >>"$LOG" 2>&1 9>&-
}

REQS_CHANGED=""
if ! git diff --quiet "$CURRENT" "$TARGET" -- requirements.txt; then
    say "requirements.txt changed; installing before the restart"
    REQS_CHANGED=1
    if ! ./.venv/bin/pip install --quiet -r requirements.txt >>"$LOG" 2>&1; then
        say "installing the new requirements failed; going back to $(git rev-parse --short "$CURRENT")"
        go_back
        exit 1
    fi
fi

./deploy/restart.sh >>"$LOG" 2>&1 9>&-

if healthy; then
    rm -f "$FAILED"
    say "live on $(git rev-parse --short HEAD), answering on port $PORT"
    exit 0
fi

say "the new code did not answer within 30 seconds; going back to $(git rev-parse --short "$CURRENT")"
go_back
if healthy; then
    say "rolled back — the site is answering again on the old code. Check logs/gunicorn.log for why the new one failed."
else
    say "STILL NOT ANSWERING on port $PORT after the rollback. Check logs/gunicorn.log by hand."
fi
exit 1
