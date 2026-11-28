"""Quotes past their expiry are retired, and only those (§4.6).

    # once, against a fresh pricing database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_web_pricing.sql

    # then
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_quote_expiry.py

Quotes are built and stored with the real engine, then given the expiry and
status under test. Every check reads the row back on a new connection.
"""

from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)

import psycopg  # noqa: E402

import pricing  # noqa: E402
import quote_store  # noqa: E402
import quote_expiry  # noqa: E402

DSN = os.environ["DATABASE_URL"]
CREATED: list[str] = []


def _quote():
    with psycopg.connect(DSN) as conn:
        return pricing.build_quote(
            conn,
            variant_code="MARA-3D2N-ROAD-4X4",
            check_in=date(2026, 7, 14),
            check_out=date(2026, 7, 16),
            residency_tier="RESIDENT",
            adults=2,
            children_ages=[9],
        )


def _save(minutes_from_now: int, status: str = "OPEN") -> dict:
    """Store a quote expiring ``minutes_from_now`` (negative = already expired)."""
    with psycopg.connect(DSN) as conn:
        saved = quote_store.save_quote(
            conn,
            _quote(),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=minutes_from_now),
            status=status,
            commit=True,
        )
    CREATED.append(saved["id"])
    return saved


def _status(quote_id: str) -> str:
    with psycopg.connect(DSN) as conn:
        return conn.execute(
            "SELECT status FROM quote WHERE id = %s::uuid", (quote_id,)
        ).fetchone()[0]


def _clean():
    if not CREATED:
        return
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "DELETE FROM quote_line WHERE quote_id = ANY(%s::uuid[])", (CREATED,)
        )
        conn.execute("DELETE FROM quote WHERE id = ANY(%s::uuid[])", (CREATED,))
    CREATED.clear()


def test_an_open_quote_past_its_expiry_is_retired():
    stale = _save(-5)
    fresh = _save(30)

    summary = quote_expiry.expire()

    assert stale["reference"] in summary["references"]
    assert fresh["reference"] not in summary["references"]
    assert _status(stale["id"]) == "EXPIRED"
    assert _status(fresh["id"]) == "OPEN"


def test_converted_and_abandoned_quotes_keep_their_status():
    converted = _save(-5, status="CONVERTED")
    abandoned = _save(-5, status="ABANDONED")

    summary = quote_expiry.expire()

    assert converted["reference"] not in summary["references"]
    assert abandoned["reference"] not in summary["references"]
    assert _status(converted["id"]) == "CONVERTED"
    assert _status(abandoned["id"]) == "ABANDONED"


def test_a_second_run_has_nothing_left_to_do():
    _save(-5)
    first = quote_expiry.expire()
    assert first["expired"] >= 1

    second = quote_expiry.expire()
    assert second["expired"] == 0
    assert second["references"] == []


def test_dry_run_reports_without_changing_anything():
    stale = _save(-5)

    summary = quote_expiry.expire(dry_run=True)

    assert stale["reference"] in summary["references"]
    assert summary["expired"] >= 1
    assert _status(stale["id"]) == "OPEN"

    # The real run then does what the dry run promised.
    real = quote_expiry.expire()
    assert stale["reference"] in real["references"]
    assert _status(stale["id"]) == "EXPIRED"


def test_an_explicit_clock_drives_the_sweep():
    soon = _save(5)
    later = datetime.now(timezone.utc) + timedelta(minutes=10)

    summary = quote_expiry.expire(at=later)

    assert soon["reference"] in summary["references"]
    assert _status(soon["id"]) == "EXPIRED"


if __name__ == "__main__":
    try:
        test_an_open_quote_past_its_expiry_is_retired()
        print("  ✓ an OPEN quote past expiry becomes EXPIRED; a live one does not")
        test_converted_and_abandoned_quotes_keep_their_status()
        print("  ✓ CONVERTED and ABANDONED quotes are left alone")
        test_a_second_run_has_nothing_left_to_do()
        print("  ✓ a second run finds nothing to retire")
        test_dry_run_reports_without_changing_anything()
        print("  ✓ --dry-run lists what would go and writes nothing")
        test_an_explicit_clock_drives_the_sweep()
        print("  ✓ the sweep follows the clock it is given")
    finally:
        _clean()
    print("Checks passed.")
