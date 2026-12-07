#!/bin/bash
# Keep a copy of the database somewhere that is not the server.
#
#   ./deploy/offsite-backup.sh
#
# Sends the newest dump in backups/ as an email attachment, using the same
# Gmail app password the site already sends its booking alerts with. The point
# is that the copy lives in a mailbox, so losing the server does not lose the
# database.
#
# Who receives it: BACKUP_EMAIL in .env (comma-separated for more than one
# inbox), or NOTIFY_EMAIL if BACKUP_EMAIL is not set. Nothing is sent until
# SMTP_USER and SMTP_PASSWORD are filled in — the site needs those anyway.
#
# The dump holds customer names, emails and phone numbers: whatever mailbox
# this lands in should be one only you can open.

set -euo pipefail
cd "$(dirname "$0")/.."

PY=./.venv/bin/python
[ -x "$PY" ] || PY=python3

"$PY" - <<'PYTHON'
import glob
import os
import smtplib
import ssl
import subprocess
import sys
import time
from email.message import EmailMessage
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

import env_file  # noqa: E402

env_file.load()


def newest_dump():
    files = [Path(name) for name in glob.glob(str(ROOT / "backups" / "calito-*.dump"))]
    files = [path for path in files if path.is_file()]
    return max(files, key=lambda path: path.stat().st_mtime) if files else None


def fail(message):
    print(f"offsite-backup: {message}", file=sys.stderr)
    raise SystemExit(1)


dump = newest_dump()
if dump is None:
    print("offsite-backup: no backup yet, taking one now", flush=True)
    subprocess.run([str(ROOT / "deploy" / "backup.sh")], check=True)
    dump = newest_dump()
if dump is None:
    fail("nothing in backups/ to send")

to = (os.environ.get("BACKUP_EMAIL") or os.environ.get("NOTIFY_EMAIL") or "").strip()
recipients = [address.strip() for address in to.split(",") if address.strip()]
if not recipients:
    fail("set BACKUP_EMAIL (or NOTIFY_EMAIL) in .env — that is the inbox the copy goes to")

user = os.environ.get("SMTP_USER", "").strip()
password = os.environ.get("SMTP_PASSWORD", "").strip()
if not user or not password or password.startswith(("PASTE-", "your-")):
    fail(
        "email is not set up yet: fill in SMTP_USER and SMTP_PASSWORD in .env "
        "(a Gmail app password) and run this again"
    )

size = dump.stat().st_size
limit = 20 * 1024 * 1024
if size > limit:
    fail(
        f"{dump.name} is {size / 1_048_576:.1f} MB, too big to email. "
        "Copy it down with scp instead, or trim the backup with pg_dump "
        "--exclude-table-data for the big tables."
    )

message = EmailMessage()
message["Subject"] = f"XpressTours database backup - {dump.stem.replace('calito-', '')}"
message["From"] = os.environ.get("SMTP_FROM") or user
message["To"] = ", ".join(recipients)
message.set_content(
    "\n".join(
        [
            "Attached is the nightly copy of the XpressTours database.",
            "",
            f"File: {dump.name}",
            f"Size: {size / 1024:.0f} KB",
            f"Taken: {time.strftime('%Y-%m-%d %H:%M', time.localtime(dump.stat().st_mtime))}",
            "",
            "You do not need to do anything with this email. It is here so that the",
            "database still exists if the server is lost. Keep it; delete old ones",
            "whenever you like.",
            "",
            "To use it, copy it to the server and load it:",
            "    scp calito-YYYY-MM-DD.dump root@SERVER_IP:/srv/xpresstours/db/prod.dump",
            "    cd /srv/xpresstours && ./deploy/hostafrica/restore-dump.sh db/prod.dump",
            "",
            "It contains customer names, phone numbers and emails. Do not forward it.",
        ]
    )
)
message.add_attachment(
    dump.read_bytes(),
    maintype="application",
    subtype="octet-stream",
    filename=dump.name,
)

host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
port = int(os.environ.get("SMTP_PORT", "587"))
mode = os.environ.get("SMTP_TLS", "starttls").strip().lower()

try:
    if mode == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=30)
    else:
        server = smtplib.SMTP(host, port, timeout=30)
    with server:
        if mode == "starttls":
            server.starttls(context=ssl.create_default_context())
        if user:
            server.login(user, password)
        server.send_message(message)
except (OSError, smtplib.SMTPException) as exc:
    fail(f"the mail server refused the message: {exc}")

print(
    f"{time.strftime('%Y-%m-%d %H:%M')} sent {dump.name} "
    f"({size / 1024:.0f} KB) to {', '.join(recipients)}",
    flush=True,
)
PYTHON
