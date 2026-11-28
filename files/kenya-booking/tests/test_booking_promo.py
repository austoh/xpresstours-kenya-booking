"""Proof that a promo cannot be over-redeemed when two bookings race.

    # once, against a fresh database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql

    # then
    pip install "psycopg[binary]"
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_booking_promo.py

The race uses two real connections and two threads, not mocks: booking A holds
the row lock on the last redemption, booking B blocks on it, A commits, and B's
guarded UPDATE must then match zero rows.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import booking  # noqa: E402
import pricing  # noqa: E402

try:
    import psycopg
except ImportError:  # pragma: no cover
    sys.exit('psycopg is required to run this proof:  pip install "psycopg[binary]"')

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)

VARIANT = "MARA-3D2N-ROAD-4X4"
# A fixed clock, inside the fixture's validity window.
AT = datetime(2026, 7, 1, tzinfo=timezone.utc)
CODE = "RACE-LAST"


def _quote(conn, promo_code=CODE):
    return pricing.build_quote(
        conn,
        variant_code=VARIANT,
        check_in=date(2026, 7, 14),
        check_out=date(2026, 7, 16),
        residency_tier="RESIDENT",
        adults=2,
        children_ages=[9],
        promo_code=promo_code,
        at=AT,
    )


def _seed_single_use_promo(conn, redeemed_count=0):
    """One redemption in total, for one booking. Reset for each test."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM promo_code WHERE code = %s", (CODE,))
        cur.execute(
            """
            INSERT INTO promo_code (
                code, description, discount_type, percent_off, min_spend_minor,
                package_id, valid_from, valid_to, max_redemptions,
                max_per_customer, redeemed_count, is_active
            )
            VALUES (
                %s, 'Single-use race fixture', 'PERCENT', 0.050, 0,
                (SELECT id FROM package WHERE slug = 'maasai-mara'),
                TIMESTAMPTZ '2026-01-01 00:00:00+03',
                TIMESTAMPTZ '2026-12-31 23:59:59+03',
                1, 1, %s, true
            )
            """,
            (CODE, redeemed_count),
        )
    conn.commit()


def test_two_bookings_race_for_the_last_redemption():
    with psycopg.connect(DATABASE_URL) as setup:
        _seed_single_use_promo(setup)

    first = psycopg.connect(DATABASE_URL)    # booking A
    second = psycopg.connect(DATABASE_URL)   # booking B
    try:
        quote = _quote(first)
        assert quote["promo"]["code"] == CODE
        discount = quote["totals"]["discount"]["amount"]

        # Booking A claims the last redemption. Not committed yet, so A holds
        # the promo_code row lock and B cannot see the increment.
        assert booking.redeem_promo(first, quote, at=AT) == 1

        started = threading.Event()
        outcome: dict[str, str] = {}

        def booking_b():
            began = time.monotonic()
            try:
                with second:            # commits on success, rolls back on error
                    started.set()
                    booking.redeem_promo(second, quote, at=AT)
                    outcome["elapsed"] = time.monotonic() - began
                outcome["result"] = "redeemed"
            except pricing.PricingError as exc:
                outcome["error"] = exc.code
                outcome["elapsed"] = time.monotonic() - began
            except Exception as exc:    # pragma: no cover - surfaced for debugging
                outcome["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                started.set()

        thread = threading.Thread(target=booking_b, name="booking-b")
        thread.start()
        assert started.wait(5), "booking B never started"

        # Give B time to reach the UPDATE and block on A's row lock, then let A
        # win. If B is slower than this window the outcome is identical: it sees
        # redeemed_count = 1 already.
        time.sleep(0.75)
        first.commit()
        thread.join(10)
        assert not thread.is_alive(), "booking B never finished"

        assert outcome.get("error") == "PROMO_EXHAUSTED", outcome
        assert "result" not in outcome
        # B really was blocked behind A's row lock rather than simply arriving
        # late: it cannot have returned before A committed (~0.75s in).
        assert outcome["elapsed"] >= 0.5, outcome

        # Sold once, not twice.
        with psycopg.connect(DATABASE_URL) as check:
            with check.cursor() as cur:
                cur.execute(
                    "SELECT redeemed_count, max_redemptions FROM promo_code WHERE code = %s",
                    (CODE,),
                )
                assert cur.fetchone() == (1, 1)
                # And exactly one discount was granted, by A.
                assert discount > 0
    finally:
        first.close()
        second.close()


def test_a_code_exhausted_after_quoting_is_rejected_before_booking():
    with psycopg.connect(DATABASE_URL) as conn:
        _seed_single_use_promo(conn)
        quote = _quote(conn)                 # valid when quoted

    with psycopg.connect(DATABASE_URL) as other:
        other.execute(
            "UPDATE promo_code SET redeemed_count = 1 WHERE code = %s", (CODE,)
        )
        other.commit()

    with psycopg.connect(DATABASE_URL) as conn:
        try:
            booking.redeem_promo(conn, quote, at=AT)
        except pricing.PricingError as exc:
            assert exc.code == "PROMO_EXHAUSTED", (exc.code, exc.message)
        else:  # pragma: no cover
            raise AssertionError("an exhausted code must not be redeemed")
        # Nothing was written by the failed attempt.
        with conn.cursor() as cur:
            cur.execute("SELECT redeemed_count FROM promo_code WHERE code = %s", (CODE,))
            assert cur.fetchone() == (1,)


def test_a_quote_without_a_promo_redeems_nothing():
    with psycopg.connect(DATABASE_URL) as conn:
        quote = _quote(conn, promo_code=None)
        assert quote["promo"] is None
        assert booking.redeem_promo(conn, quote, at=AT) == 0


if __name__ == "__main__":
    test_two_bookings_race_for_the_last_redemption()
    test_a_code_exhausted_after_quoting_is_rejected_before_booking()
    test_a_quote_without_a_promo_redeems_nothing()

    print("Checks passed:")
    print("  two concurrent bookings for one redemption: exactly one wins")
    print("  the loser raises PROMO_EXHAUSTED and writes nothing")
    print("  redeemed_count ends at 1 of max_redemptions 1")
    print("  a code exhausted between quote and booking is rejected")
    print("  a quote with no promo is a no-op")
