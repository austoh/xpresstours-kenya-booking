"""Nightly CBK USD→KES pull into ``fx_rate`` (§4.7).

``fx.current_rate`` reads the newest row in ``fx_rate``; this job is what puts
rows there. It asks the Central Bank of Kenya's own daily rates table for the
US DOLLAR mean and stores each day it has not seen before, so nobody has to run
``db/seed_fx.sql`` by hand and a gap after downtime fills itself in.

Source: the CBK "Foreign Exchange Rates" page
(https://www.centralbank.go.ke/rates/forex-exchange-rates). The table is a
server-side wpDataTable; a DataTables query against its ajax endpoint returns
``[date dd/mm/yyyy, currency, mean, buy, sell]`` rows, newest first. Only the
mean is used, which is what the quote and payment paths convert at.

Rules this job keeps:

* **One row per day.** ``fetched_at`` is the rate's own date at 09:00 EAT, and
  the table's ``UNIQUE (base_ccy, quote_ccy, fetched_at)`` makes a re-run a
  no-op. The rate history is append-only; nothing is updated in place.
* **Never invent a rate.** A fetch, parse or sanity failure writes nothing and
  raises, leaving the last good rate in place for the site to keep using.
* **Backfill, don't spam.** Each run asks for the last ``HISTORY_ROWS`` USD
  rows, so a weekend, a holiday or a few days offline costs nothing.

Run it from cron at 01:15 EAT::

    15 1 * * *  cd /path/to/site && .venv/bin/python fx_job.py

The web app also calls ``refresh()`` from a nightly thread by default; see
``FX_REFRESH_ENABLED`` in ``.env.example``. Both paths are safe to run together
because of the unique key.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

import env_file
import quote_service

env_file.load()   # cron passes no environment; DATABASE_URL comes from .env

try:
    import psycopg
except ImportError:  # pragma: no cover - the job cannot run without it
    psycopg = None

try:
    from zoneinfo import ZoneInfo

    NAIROBI = ZoneInfo("Africa/Nairobi")
except Exception:  # pragma: no cover - no tzdata on the box
    NAIROBI = timezone(timedelta(hours=3))

CBK_URL = (
    "https://www.centralbank.go.ke/wp-admin/admin-ajax.php"
    "?action=get_wdtable&table_id=193"
)
CBK_PAGE = "https://www.centralbank.go.ke/rates/forex-exchange-rates"
BASE, QUOTE = "USD", "KES"
CURRENCY_LABEL = "US DOLLAR"
SOURCE = "CBK"

# The US DOLLAR mean has been between ~85 and ~160 since 2012. A value outside
# this band means the page changed shape or the parse picked the wrong column.
MIN_RATE, MAX_RATE = Decimal("50"), Decimal("500")

HISTORY_ROWS = 40
TIMEOUT_SECONDS = 30

_INSERT_SQL = """
INSERT INTO fx_rate (base_ccy, quote_ccy, rate, source, fetched_at)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (base_ccy, quote_ccy, fetched_at) DO NOTHING
RETURNING id
"""


class FxJobError(RuntimeError):
    """The CBK feed could not be read, or had nothing usable in it."""


def fetch_daily_means(url: str = CBK_URL, rows: int = HISTORY_ROWS) -> dict[str, Any]:
    """Ask CBK's daily table for its newest rows. Returns the decoded JSON."""
    payload = {
        "draw": "1",
        "start": "0",
        "length": str(max(int(rows), 1)),
        "order[0][column]": "0",
        "order[0][dir]": "desc",
        # The table filters per column; the global search box would look for the
        # literal string in one cell and find nothing.
        "search[value]": "",
        "search[regex]": "false",
    }
    for index in range(3):  # date, currency, mean
        payload[f"columns[{index}][data]"] = str(index)
        payload[f"columns[{index}][name]"] = ""
        payload[f"columns[{index}][searchable]"] = "true"
        payload[f"columns[{index}][orderable]"] = "true"
        payload[f"columns[{index}][search][value]"] = (
            CURRENCY_LABEL if index == 1 else ""
        )
        payload[f"columns[{index}][search][regex]"] = "false"

    request = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(payload).encode(),
        headers={
            "User-Agent": "CalitoTours-fx/1.0 (+https://calitotours.example)",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": CBK_PAGE,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FxJobError(f"Could not reach CBK: {exc}") from exc

    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise FxJobError(f"CBK did not return JSON: {body[:200]!r}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise FxJobError(f"Unexpected CBK response: {body[:200]!r}")
    return data


def parse_daily_means(
    payload: dict[str, Any], currency: str = CURRENCY_LABEL
) -> tuple[list[tuple[date, Decimal]], list[str]]:
    """``[(day, mean), …]`` newest first, plus notes about rows that were skipped."""
    parsed: dict[date, Decimal] = {}
    skipped: list[str] = []
    wanted = currency.upper()

    for row in payload.get("data") or []:
        if not isinstance(row, list) or len(row) < 3:
            skipped.append(f"short row: {row!r}")
            continue
        raw_date, raw_currency, raw_mean = row[0], row[1], row[2]
        if str(raw_currency).strip().upper() != wanted:
            continue
        try:
            day = datetime.strptime(str(raw_date).strip(), "%d/%m/%Y").date()
        except ValueError:
            skipped.append(f"unreadable date {raw_date!r}")
            continue
        try:
            rate = Decimal(str(raw_mean).strip()).quantize(Decimal("0.000001"))
        except (InvalidOperation, ValueError):
            skipped.append(f"unreadable mean {raw_mean!r} on {day}")
            continue
        if not (MIN_RATE <= rate <= MAX_RATE):
            skipped.append(f"implausible {BASE}/{QUOTE} mean {rate} on {day}")
            continue
        parsed[day] = rate

    return sorted(parsed.items(), reverse=True), skipped


def day_slot(day: date, hour: int = 9) -> datetime:
    """The canonical ``fetched_at`` for a published daily rate: 09:00 EAT."""
    return datetime.combine(day, time(hour=hour), tzinfo=NAIROBI)


def refresh(
    *,
    conn=None,
    fetch: Callable[[], dict[str, Any]] | None = None,
    dry_run: bool = False,
    url: str = CBK_URL,
    rows: int = HISTORY_ROWS,
) -> dict[str, Any]:
    """Fetch, validate and store the newest CBK means. Returns a run summary.

    Pass ``conn`` to use an existing transaction (the caller commits); leave it
    None and the job opens, commits and closes its own connection.
    """
    payload = (fetch or (lambda: fetch_daily_means(url=url, rows=rows)))()
    parsed, skipped = parse_daily_means(payload)
    if not parsed:
        raise FxJobError(
            "CBK returned no usable " + CURRENCY_LABEL + " rows"
            + (f" ({'; '.join(skipped[:3])})" if skipped else "")
        )

    summary: dict[str, Any] = {
        "seen": len(parsed),
        "latest": {"date": parsed[0][0].isoformat(), "rate": str(parsed[0][1])},
        "inserted": [],
        "skipped": skipped,
        "dry_run": dry_run,
    }
    if dry_run:
        summary["would_insert"] = [day.isoformat() for day, _ in parsed]
        return summary

    if psycopg is None:  # pragma: no cover
        raise FxJobError("psycopg is not installed")

    owns_connection = conn is None
    if owns_connection:
        if not quote_service.dsn():
            raise FxJobError("DATABASE_URL is not set")
        try:
            conn = psycopg.connect(quote_service.dsn(), connect_timeout=10)
        except Exception as exc:  # psycopg.Error, DNS, refused socket
            raise FxJobError(f"Could not connect to the pricing database: {exc}") from exc

    try:
        cursor = conn.cursor()
        for day, rate in parsed:
            cursor.execute(
                _INSERT_SQL, (BASE, QUOTE, rate, SOURCE, day_slot(day))
            )
            row = cursor.fetchone()
            if row is not None:
                summary["inserted"].append(
                    {"date": day.isoformat(), "rate": str(rate), "id": str(row[0])}
                )
        if owns_connection:
            conn.commit()
    except Exception:
        if owns_connection:
            conn.rollback()
        raise
    finally:
        if owns_connection:
            conn.close()

    return summary


def next_run_delay(
    now: datetime | None = None, hour: int = 1, minute: int = 15
) -> float:
    """Seconds until the next HH:MM in Nairobi (used by the app's nightly thread)."""
    now = now or datetime.now(NAIROBI)
    if now.tzinfo is None:
        now = now.replace(tzinfo=NAIROBI)
    now = now.astimezone(NAIROBI)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return max((target - now).total_seconds(), 1.0)


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Pull the CBK USD→KES daily mean into fx_rate."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="fetch and validate, but write nothing",
    )
    parser.add_argument(
        "--rows", type=int, default=HISTORY_ROWS,
        help=f"how many recent USD rows to ask for (default {HISTORY_ROWS})",
    )
    parser.add_argument("--url", default=CBK_URL, help="override the CBK endpoint")
    args = parser.parse_args(argv)

    try:
        summary = refresh(dry_run=args.dry_run, url=args.url, rows=args.rows)
    except FxJobError as exc:
        print(f"fx_job: {exc}", file=sys.stderr)
        return 1

    print(
        f"CBK {BASE}/{QUOTE}: {summary['seen']} day(s) read, "
        f"latest {summary['latest']['date']} at {summary['latest']['rate']}"
    )
    if summary["dry_run"]:
        print(f"dry run: would insert {len(summary['would_insert'])} day(s)")
    else:
        print(f"stored {len(summary['inserted'])} new day(s)")
    for note in summary["skipped"][:5]:
        print(f"  skipped: {note}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
