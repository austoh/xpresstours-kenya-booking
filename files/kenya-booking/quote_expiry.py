"""Retire quotes past their expiry — OPEN becomes EXPIRED (§4.6).

``quote_store.save_quote`` gives every quote a life of ``QUOTE_TTL_MINUTES``
(40 minutes by default). A quote is an offer: once ``expires_at`` has gone by it
can no longer be converted at the price it shows, and nothing else on the site
ever revisits it. Without a sweep the table slowly fills with OPEN rows nobody
can act on, and "OPEN" stops meaning "a price a customer can still accept".

This job is the janitor. It marks those rows EXPIRED, so the quote table reads
as the live shop window plus a history of what was offered.

Only OPEN quotes are touched:

* ``CONVERTED`` — a booking claimed this price, and its ``quote_id`` still
  points here. That history must not be rewritten.
* ``ABANDONED`` — someone already decided the offer was dead.

The update is guarded by ``status = 'OPEN' AND expires_at <= now``, so a re-run
(or two app instances racing) simply matches nothing the second time. That
makes it safe to run from cron and from the web app's thread at the same time.

Run it from cron::

    */10 * * * *  cd /path/to/site && .venv/bin/python quote_expiry.py

The web app also runs it on a thread by default; see ``QUOTE_EXPIRY_ENABLED``
and ``QUOTE_EXPIRY_MINUTES`` in ``.env.example``.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone

import env_file
import quote_service

env_file.load()   # cron passes no environment; DATABASE_URL comes from .env

try:
    import psycopg
    from psycopg.rows import tuple_row
except ImportError:  # pragma: no cover - the job cannot run without it
    psycopg = None
    tuple_row = None

# Row locks are not needed: a quote the booking step is converting is committed
# as CONVERTED in the same statement order, and a row this sweeps in between is
# one the customer can no longer convert anyway.
_EXPIRE_SQL = """
UPDATE quote
   SET status = 'EXPIRED'
 WHERE status = 'OPEN'
   AND expires_at <= %s
RETURNING reference
"""

_DRY_RUN_SQL = """
SELECT reference
  FROM quote
 WHERE status = 'OPEN'
   AND expires_at <= %s
 ORDER BY expires_at
"""


class QuoteExpiryError(RuntimeError):
    """The sweep could not run (no psycopg, no database, unreachable)."""


def expire(
    *,
    conn=None,
    at: datetime | None = None,
    dry_run: bool = False,
) -> dict:
    """Mark every OPEN quote past its expiry as EXPIRED. Returns a summary.

    Pass ``conn`` to run inside a transaction the caller controls (nothing is
    committed here); leave it None and the job opens, commits and closes its own
    connection. ``at`` exists for tests and backfills; it defaults to now (UTC).
    """
    moment = at or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)

    owns_connection = conn is None
    if owns_connection:
        if psycopg is None:  # pragma: no cover
            raise QuoteExpiryError("psycopg is not installed")
        if not quote_service.dsn():
            raise QuoteExpiryError("DATABASE_URL is not set")
        try:
            conn = psycopg.connect(quote_service.dsn(), connect_timeout=10)
        except Exception as exc:  # psycopg.Error, DNS, refused socket
            raise QuoteExpiryError(f"Could not connect to the database: {exc}") from exc

    try:
        # Ask for tuples explicitly: the caller may hand over a dict-row
        # connection (the web app's), and a job should not care.
        cursor = conn.cursor(row_factory=tuple_row)
        cursor.execute(_DRY_RUN_SQL if dry_run else _EXPIRE_SQL, (moment,))
        references = [row[0] for row in cursor.fetchall()]
        if owns_connection and not dry_run:
            conn.commit()
    except Exception:
        if owns_connection:
            conn.rollback()
        raise
    finally:
        if owns_connection:
            conn.close()

    return {
        "at": moment.isoformat(timespec="seconds"),
        "expired": len(references),
        "references": references,
        "dry_run": dry_run,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Mark OPEN quotes whose expiry has passed as EXPIRED."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="list what would be retired, but change nothing",
    )
    args = parser.parse_args(argv)

    try:
        summary = expire(dry_run=args.dry_run)
    except QuoteExpiryError as exc:
        print(f"quote_expiry: {exc}", file=sys.stderr)
        return 1

    verb = "would expire" if summary["dry_run"] else "expired"
    print(f"{verb} {summary['expired']} quote(s) as of {summary['at']}")
    for reference in summary["references"][:20]:
        print(f"  {reference}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
