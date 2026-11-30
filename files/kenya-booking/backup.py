"""A daily, compressed copy of the booking database.

The live database lives in ``var/pg`` inside the project, so it survives a
restart. That still leaves one copy: a corrupt file, a bad upgrade or a
mistaken delete would take real guest bookings with it. This module writes one
``pg_dump`` per day into ``backups/`` — also inside the project, so the copies
survive restarts too — and keeps two weeks of them.

``app.py`` starts :func:`start_loop` in the background while the site runs, so
no cron daemon is needed. It is safe to call as often as you like: a day that
already has a dump is skipped.

    ./.venv/bin/python backup.py          # one dump now, then exit
"""

from __future__ import annotations

import fcntl
import os
import shutil
import subprocess
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import env_file

BASE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = BASE_DIR / "backups"
LOG_FILE = BASE_DIR / "logs" / "backup.log"

# Names match deploy/backup.sh and deploy/calito.cron, which the project has
# always used ("Calito" is the internal name; the guest brand is XpressTours).
PREFIX = "calito-"
KEEP_DAYS = 14
CHECK_EVERY_MINUTES = 60


def _log(message: str) -> str:
    """Write one timestamped line to logs/backup.log, or stay quiet if it can't."""
    line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {message}"
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass
    return line


def find_pg_dump() -> str | None:
    """The pg_dump program that goes with this database, or None."""
    explicit = os.environ.get("PG_DUMP", "").strip()
    if explicit and Path(explicit).is_file():
        return explicit
    packaged = sorted(
        (BASE_DIR / ".venv").glob("lib/python*/site-packages/pgserver/pginstall/bin/pg_dump")
    )
    for candidate in packaged:
        if candidate.is_file():
            return str(candidate)
    system = shutil.which("pg_dump")
    return system or None


def _prune(today: date) -> int:
    """Delete dumps older than KEEP_DAYS. Returns how many went."""
    cutoff = datetime.now() - timedelta(days=KEEP_DAYS)
    removed = 0
    for old in BACKUP_DIR.glob(f"{PREFIX}*.dump"):
        try:
            if datetime.fromtimestamp(old.stat().st_mtime) < cutoff:
                old.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def run(today: date | None = None) -> Path | None:
    """Write today's dump unless it exists. Returns the dump path, or None.

    Never raises: a backup problem must not take the site down.
    """
    day = today or date.today()
    target = BACKUP_DIR / f"{PREFIX}{day.isoformat()}.dump"

    try:
        if target.is_file() and target.stat().st_size > 0:
            return target

        url = env_file.database_url()
        if not url:
            _log("skipped: DATABASE_URL is not set in .env")
            return None

        program = find_pg_dump()
        if not program:
            _log("skipped: pg_dump not found (pip install pgserver)")
            return None

        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        try:
            BACKUP_DIR.chmod(0o700)
        except OSError:
            pass

        # One run at a time, even if two copies of the site start together.
        with (BACKUP_DIR / ".backup.lock").open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return None

            if target.is_file() and target.stat().st_size > 0:
                return target

            partial = target.with_name(target.name + ".part")
            result = subprocess.run(
                [program, "-d", url, "-Fc", "-f", str(partial)],
                capture_output=True,
                text=True,
                timeout=600,
            )
            if result.returncode != 0:
                partial.unlink(missing_ok=True)
                _log(f"FAILED: pg_dump exited {result.returncode}: {result.stderr.strip()[:300]}")
                return None

            os.replace(partial, target)

        size = target.stat().st_size
        pruned = _prune(day)
        _log(
            f"backup written: {target.name} ({size // 1024} KB)"
            + (f", {pruned} old dump(s) removed" if pruned else "")
        )
        return target
    except Exception as exc:  # noqa: BLE001 - backups must never stop the site
        _log(f"FAILED: {type(exc).__name__}: {exc}")
        return None


def start_loop(interval_minutes: int = CHECK_EVERY_MINUTES, logger=None):
    """Back up once at startup, then check hourly for a new day."""

    def loop():
        while True:
            path = run()
            if logger is not None:
                if path is not None:
                    logger.info("Database backup ready: %s", path.name)
                else:
                    logger.warning("Database backup did not run this hour — see logs/backup.log")
            time.sleep(max(interval_minutes, 1) * 60)

    thread = threading.Thread(target=loop, name="database-backup", daemon=True)
    thread.start()
    return thread


if __name__ == "__main__":
    written = run()
    print(f"Backup: {written}" if written else "No backup written — see logs/backup.log")
