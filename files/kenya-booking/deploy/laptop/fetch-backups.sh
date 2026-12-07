#!/bin/bash
# Copy the server's database backups onto this computer.
#
#   ./fetch-backups.sh
#
# Runs on your own machine (Mac or Linux), not on the server. It pulls every
# dump in the server's backups folder into a folder here, replacing older copies
# of the same day. Nothing on the server changes.
#
# Before the first run:
#   1. Set SERVER below to your server's address.
#   2. Set up the key that lets this machine in without a password (see
#      deploy/hostafrica/HOSTAFRICA.md, "Keep a copy on your own computer").
#
# To change the folder it saves into, set LOCAL, or run with it set:
#   LOCAL="$HOME/Backups" ./fetch-backups.sh

set -uo pipefail

SERVER="${SERVER:-root@102.68.77.15}"
REMOTE="${REMOTE:-/srv/xpresstours/backups}"
LOCAL="${LOCAL:-$HOME/XpressTours backups}"

mkdir -p "$LOCAL"

echo "Fetching from $SERVER:$REMOTE to \"$LOCAL\""
if ! scp -q "$SERVER:$REMOTE/calito-*.dump" "$LOCAL/"; then
    echo "The copy did not work." >&2
    echo "  Check this computer is online, that SERVER is right, and that the" >&2
    echo "  key in ~/.ssh is in the server's authorized_keys." >&2
    exit 1
fi

echo "Done. The newest files here:"
ls -lt "$LOCAL" | head -5
echo
echo "These hold customer names, phone numbers and emails — keep the folder private."
