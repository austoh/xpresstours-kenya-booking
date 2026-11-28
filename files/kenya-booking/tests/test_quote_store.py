"""A built quote is stored in quote/quote_line and can be read back later (§4.6).

    # once, against a fresh pricing database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_web_pricing.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_fx.sql

    # then
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_quote_store.py

Every read happens on a connection opened after the write, so what is checked
is the stored row, not a value the builder handed back in memory.
"""

from __future__ import annotations

import copy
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
from psycopg.rows import dict_row  # noqa: E402

import pricing  # noqa: E402
import quote_store  # noqa: E402

DSN = os.environ["DATABASE_URL"]
CREATED: list[str] = []


def _resident_quote(with_promo=True):
    with psycopg.connect(DSN) as conn:
        return pricing.build_quote(
            conn,
            variant_code="MARA-3D2N-ROAD-4X4",
            check_in=date(2026, 7, 14),
            check_out=date(2026, 7, 16),
            residency_tier="RESIDENT",
            adults=2,
            children_ages=[9],
            promo_code="JULY10" if with_promo else None,
        )


def _usd_quote():
    with psycopg.connect(DSN) as conn:
        return pricing.build_quote(
            conn,
            variant_code="MARA-3D2N-ROAD-4X4",
            check_in=date(2026, 12, 22),
            check_out=date(2026, 12, 24),
            residency_tier="NON_RESIDENT",
            adults=2,
            children_ages=[8],
        )


def _save(quote, **kwargs):
    with psycopg.connect(DSN) as conn:
        saved = quote_store.save_quote(conn, quote, commit=True, **kwargs)
    CREATED.append(saved["id"])
    return saved


def _rows(quote_id):
    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        quote = conn.execute(
            "SELECT * FROM quote WHERE id = %s", (quote_id,)
        ).fetchone()
        lines = conn.execute(
            "SELECT * FROM quote_line WHERE quote_id = %s ORDER BY sort_order",
            (quote_id,),
        ).fetchall()
    return quote, lines


def test_quote_and_lines_are_stored_and_reread_after_a_restart():
    quote = _resident_quote()
    saved = _save(quote)

    # A brand-new connection is the restart: nothing here is in memory.
    row, lines = _rows(saved["id"])

    assert row is not None and len(lines) == len(quote["lines"])
    assert row["reference"] == saved["reference"]
    assert row["status"] == "OPEN"
    assert row["currency"] == "KES"
    assert row["residency_tier"] == "RESIDENT"
    assert row["check_in"] == date(2026, 7, 14)
    assert row["check_out"] == date(2026, 7, 16)
    assert (row["adults"], row["children"], row["infants"]) == (2, 1, 0)
    assert row["fees_mode"] == quote["fees_mode"]

    # The money adds up three ways: totals, constraint, and the line sum.
    assert row["subtotal_minor"] == quote["totals"]["subtotal"]["amount"]
    assert row["discount_minor"] == quote["totals"]["discount"]["amount"] > 0
    assert row["total_minor"] == quote["totals"]["total"]["amount"]
    assert row["subtotal_minor"] - row["discount_minor"] == row["total_minor"]
    assert sum(line["amount_minor"] for line in lines) == row["total_minor"]
    assert row["deposit_minor"] == quote["totals"]["deposit"]["amount"]
    assert row["deposit_minor"] <= row["total_minor"]

    # The discount is the last line, negative, exactly as displayed.
    assert lines[-1]["component_type"] == "DISCOUNT"
    assert lines[-1]["amount_minor"] < 0
    assert lines[-1]["amount_minor"] == -row["discount_minor"]

    # The snapshot survives as jsonb and still names the plan it was priced on.
    assert row["snapshot"]["rate_plan_id"]
    assert row["snapshot"]["computation_version"].startswith("pricing-")
    assert set(row["snapshot"]["nights"]) == {"2026-07-14", "2026-07-15"}
    assert row["promo_code_id"] is not None
    assert row["snapshot"]["promo"]["promo_code_id"] == str(row["promo_code_id"])

    # §4.6: a fresh quote is good for 40 minutes, not forever.
    remaining = row["expires_at"] - datetime.now(timezone.utc)
    assert timedelta(minutes=35) <= remaining <= timedelta(minutes=41)

    print(f"  stored {saved['line_count']} lines · total {row['total_minor'] / 100:,.2f} KES")


def test_a_usd_quote_keeps_the_fx_rate_it_will_be_collected_at():
    quote = _usd_quote()
    with psycopg.connect(DSN) as conn:
        fx_id = conn.execute(
            "SELECT id FROM fx_rate ORDER BY fetched_at DESC LIMIT 1"
        ).fetchone()[0]

    saved = _save(quote, fx_rate_id=str(fx_id))
    row, _ = _rows(saved["id"])

    assert row["currency"] == "USD"
    assert str(row["fx_rate_id"]) == str(fx_id)
    assert row["snapshot"]["fx_rate_id"] == str(fx_id)
    print(f"  USD quote pinned to fx_rate {str(fx_id)[:8]}…")


def test_an_explicit_expiry_is_honoured():
    quote = _resident_quote(with_promo=False)
    when = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    saved = _save(quote, expires_at=when)

    row, _ = _rows(saved["id"])
    assert row["expires_at"] == when
    assert saved["expires_at"] == when.isoformat(timespec="seconds")


def test_money_that_does_not_add_up_is_refused_before_anything_is_written():
    quote = _resident_quote()
    broken = copy.deepcopy(quote)
    broken["lines"][0]["amount"]["amount"] += 500

    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        before = conn.execute("SELECT count(*) AS n FROM quote").fetchone()["n"]

    try:
        _save(broken)
    except quote_store.QuoteStoreError as exc:
        assert "lines sum" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("a quote with mismatched lines was stored")

    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        after = conn.execute("SELECT count(*) AS n FROM quote").fetchone()["n"]
    assert after == before


def test_a_taken_reference_gets_a_fresh_one_instead_of_failing():
    quote = _resident_quote(with_promo=False)
    first = _save(quote)
    second = _save(quote)          # same in-memory quote, same reference

    assert first["reference"] != second["reference"]
    row, _ = _rows(first["id"])
    assert row["reference"] == first["reference"]
    row, _ = _rows(second["id"])
    assert row["reference"] == second["reference"]


if __name__ == "__main__":
    try:
        test_quote_and_lines_are_stored_and_reread_after_a_restart()
        print("  ✓ quote row and lines reload on a new connection")
        test_a_usd_quote_keeps_the_fx_rate_it_will_be_collected_at()
        print("  ✓ a USD quote stores its fx_rate_id in the row and the snapshot")
        test_an_explicit_expiry_is_honoured()
        print("  ✓ an explicit expires_at is stored exactly")
        test_money_that_does_not_add_up_is_refused_before_anything_is_written()
        print("  ✓ a quote whose lines don't sum to the total is refused")
        test_a_taken_reference_gets_a_fresh_one_instead_of_failing()
        print("  ✓ a duplicate reference mints a new one rather than failing")
        print("Checks passed.")
    finally:
        with psycopg.connect(DSN) as conn:
            for quote_id in CREATED:
                conn.execute("DELETE FROM quote WHERE id = %s::uuid", (quote_id,))
