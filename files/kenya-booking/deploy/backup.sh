#!/bin/bash
# Nightly database backup for Calito Tours.
#
# Keeps one compressed dump per day in backups/ and prints a line so the cron log
# shows whether it ran. Reads DATABASE_URL through env_file.py rather than
# sourcing .env, so a value with spaces (SMTP_FROM) can't break it.
#
#   ./deploy/backup.sh
#
# The dump holds customer names, emails and phone numbers: keep backups/ private.

set -euo pipefail
cd "$(dirname "$0")/.."

URL=$(python3 -c 'import env_file; print(env_file.database_url())')
if [ -z "$URL" ]; then
    echo "backup: DATABASE_URL is not set in .env" >&2
    exit 1
fi

mkdir -p backups
chmod 700 backups 2>/dev/null || true

FILE="backups/calito-$(date +%F).dump"
pg_dump "$URL" -Fc -f "$FILE"

echo "$(date '+%F %T') backup written: $FILE ($(du -h "$FILE" | cut -f1))"
