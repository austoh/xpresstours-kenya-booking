#!/bin/bash
# Install the Calito Tours cron jobs for the current user.
#
#   ./deploy/install-cron.sh
#
# Writes deploy/calito.cron with this project's real path, installs it, and
# prints the crontab so you can see what is scheduled. Running it again replaces
# the previous Calito entries (it installs the whole crontab), so put any other
# jobs you have into deploy/calito.cron before running it.

set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT=$(pwd)

if ! command -v crontab >/dev/null 2>&1; then
    echo "install-cron: this machine has no 'crontab' command, so cron isn't installed." >&2
    echo "  Debian/Ubuntu:  sudo apt-get install cron && sudo service cron start" >&2
    echo "  Then run:       $PROJECT/deploy/install-cron.sh" >&2
    exit 1
fi

mkdir -p logs backups
chmod 700 backups 2>/dev/null || true

TMP=$(mktemp)
trap 'rm -f "$TMP"' EXIT
sed "s|^PROJECT=.*|PROJECT=$PROJECT|" deploy/calito.cron > "$TMP"

crontab "$TMP"
echo "Installed for user $(id -un). Current crontab:"
echo "--------------------------------------------------------------------"
crontab -l
echo "--------------------------------------------------------------------"
echo "Jobs write to $PROJECT/logs/*.log; backups land in $PROJECT/backups/."
