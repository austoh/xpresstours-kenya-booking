"""Read the site's ``.env`` into the environment — one loader for every entry point.

``app.py`` loads ``.env`` on startup, but the one-off jobs cron runs
(``fx_job.py``, ``quote_expiry.py``, the backup script) are separate processes
and used to rely on the shell sourcing the file. That breaks on ordinary values
like ``SMTP_FROM=XpressTours Bookings <bookings@example.com>``: the shell reads
the spaces as separate words and stops at the ``<``, so nothing after it —
``DATABASE_URL`` included — ever loads.

This module is the same parser ``app.py`` already used, in its own file so the
jobs can load it without importing the whole Flask app. Values already in the
environment win (``setdefault``), so an exported ``DATABASE_URL`` still overrides
the file, which is what the tests rely on.
"""

from __future__ import annotations

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load(path: str | None = None) -> None:
    """Set every KEY=VALUE pair in ``.env`` that is not already set."""
    path = path or os.path.join(BASE_DIR, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


def database_url() -> str:
    """The PostgreSQL address from the environment, after ``load()``."""
    load()
    return os.environ.get("DATABASE_URL", "").strip()
