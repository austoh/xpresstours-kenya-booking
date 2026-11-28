"""The nightly CBK job stores each day's USD→KES mean once (§4.7).

    # once, against a fresh pricing database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql

    # then
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_fx_job.py

The network is never used here: a recorded CBK response is injected, so the
test exercises the parsing, validation and insert rules. The live endpoint is
checked separately by running ``python fx_job.py``.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)

import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import fx_job  # noqa: E402

DSN = os.environ["DATABASE_URL"]
TEST_DAYS = ("2019-03-01", "2019-03-02", "2019-03-03")


def _payload(*rows):
    return {"draw": 1, "recordsTotal": len(rows), "data": [list(r) for r in rows]}


FIXTURE = _payload(
    ["03/03/2019", "US DOLLAR", "101.5000", "101.0000", "102.0000"],
    ["02/03/2019", "US DOLLAR", "101.2500", "100.9000", "101.6000"],
    ["02/03/2019", "EURO", "115.0000", "114.0000", "116.0000"],
    ["01/03/2019", "US DOLLAR", "101.0000", "100.5000", "101.5000"],
    ["30/02/2019", "US DOLLAR", "999.0000"],        # impossible date
    ["28/02/2019", "US DOLLAR", "9999.0000"],       # implausible mean
)


def _clean():
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "DELETE FROM fx_rate WHERE source = 'CBK' "
            "AND fetched_at >= TIMESTAMPTZ '2019-03-01 00:00+03' "
            "AND fetched_at < TIMESTAMPTZ '2019-03-04 00:00+03'"
        )


def _stored():
    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        return conn.execute(
            "SELECT * FROM fx_rate WHERE source = 'CBK' "
            "AND fetched_at >= TIMESTAMPTZ '2019-03-01 00:00+03' "
            "AND fetched_at < TIMESTAMPTZ '2019-03-04 00:00+03' "
            "ORDER BY fetched_at"
        ).fetchall()


def test_parsing_keeps_the_usable_usd_days_newest_first():
    parsed, skipped = fx_job.parse_daily_means(FIXTURE)

    assert [day.isoformat() for day, _ in parsed] == list(reversed(TEST_DAYS))
    assert parsed[0][1] == Decimal("101.500000")
    assert len(skipped) == 2                      # bad date + implausible mean
    assert any("30/02/2019" in note for note in skipped)
    assert any("9999" in note for note in skipped)


def test_refresh_stores_each_day_once_and_is_idempotent():
    _clean()
    with psycopg.connect(DSN) as conn:
        first = fx_job.refresh(conn=conn, fetch=lambda: FIXTURE)
        conn.commit()
    assert len(first["inserted"]) == 3
    assert first["latest"] == {"date": "2019-03-03", "rate": "101.500000"}

    rows = _stored()
    assert len(rows) == 3
    assert [(r["base_ccy"], r["quote_ccy"], r["source"]) for r in rows] == [
        ("USD", "KES", "CBK")
    ] * 3
    assert [str(r["rate"]) for r in rows] == [
        "101.000000", "101.250000", "101.500000",
    ]
    # 09:00 EAT on the rate's own date, so a day can only be inserted once.
    assert (
        rows[0]["fetched_at"].astimezone(fx_job.NAIROBI).isoformat()
        == "2019-03-01T09:00:00+03:00"
    )

    with psycopg.connect(DSN) as conn:
        second = fx_job.refresh(conn=conn, fetch=lambda: FIXTURE)
        conn.commit()
    assert second["inserted"] == []
    assert len(_stored()) == 3


def test_a_response_without_usd_rows_writes_nothing_and_raises():
    _clean()
    payload = _payload(["03/03/2019", "EURO", "115.0000"])

    try:
        fx_job.refresh(fetch=lambda: payload)
    except fx_job.FxJobError as exc:
        assert "no usable" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("an empty USD response was accepted")
    assert _stored() == []


def test_dry_run_reads_without_writing():
    _clean()
    summary = fx_job.refresh(fetch=lambda: FIXTURE, dry_run=True)

    assert summary["would_insert"] == list(reversed(TEST_DAYS))
    assert summary["inserted"] == []
    assert _stored() == []


def test_the_nightly_delay_targets_0115_nairobi_time():
    nairobi = fx_job.NAIROBI
    afternoon = datetime(2026, 11, 26, 12, 0, tzinfo=nairobi)
    assert fx_job.next_run_delay(now=afternoon) == 13 * 3600 + 15 * 60

    just_after_midnight = datetime(2026, 11, 26, 0, 30, tzinfo=nairobi)
    assert fx_job.next_run_delay(now=just_after_midnight) == 45 * 60

    # A UTC clock is converted, not read as Nairobi time.
    utc_noon = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
    assert fx_job.next_run_delay(now=utc_noon) == 10 * 3600 + 15 * 60


if __name__ == "__main__":
    try:
        test_parsing_keeps_the_usable_usd_days_newest_first()
        print("  ✓ parses newest-first and skips bad dates and absurd rates")
        test_refresh_stores_each_day_once_and_is_idempotent()
        print("  ✓ stores three days at 09:00 EAT; a re-run inserts nothing")
        test_a_response_without_usd_rows_writes_nothing_and_raises()
        print("  ✓ a response with no USD rows raises and writes nothing")
        test_dry_run_reads_without_writing()
        print("  ✓ --dry-run reads and validates without writing")
        test_the_nightly_delay_targets_0115_nairobi_time()
        print("  ✓ the nightly delay targets 01:15 Africa/Nairobi")
        print("Checks passed.")
    finally:
        _clean()
