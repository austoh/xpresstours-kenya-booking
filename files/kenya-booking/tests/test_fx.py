"""A USD-priced quote is collected by M-Pesa in KES at a pinned CBK rate (§4.7).

    # once, against a fresh pricing database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_web_pricing.sql

    # then
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_fx.py

The test inserts its own USD/KES rows with source 'TEST' so it does not depend
on the demo rates, and deletes them again afterwards.
"""

from __future__ import annotations

import math
import os
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)
os.environ.setdefault("SECRET_KEY", "test-secret")

import psycopg  # noqa: E402

import app as site  # noqa: E402
import site_bookings  # noqa: E402
import site_db  # noqa: E402
from data import PICKUP_POINTS, ROOM_TYPES  # noqa: E402

DSN = os.environ["DATABASE_URL"]
TRAVEL = "2026-12-22"
TEST_EMAIL = "%@example.com"


def _clear_test_bookings():
    """Bookings pin the quotes (and so the rates) they were priced with."""
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "DELETE FROM reconciliation_item WHERE booking_reference IN "
            "(SELECT reference FROM booking WHERE contact_email::text LIKE %s)",
            (TEST_EMAIL,),
        )
        conn.execute(
            "DELETE FROM booking WHERE contact_email::text LIKE %s", (TEST_EMAIL,)
        )
        conn.execute(
            "DELETE FROM app_user WHERE email::text LIKE %s "
            "AND NOT EXISTS (SELECT 1 FROM booking b WHERE b.customer_id = app_user.id)",
            (TEST_EMAIL,),
        )


def _clear_test_rates():
    _clear_test_bookings()
    with psycopg.connect(DSN) as conn:
        # A stored quote pins the rate it was collected at, so the quotes from
        # earlier runs have to go before their rates are deletable.
        conn.execute(
            "DELETE FROM quote WHERE fx_rate_id IN "
            "(SELECT id FROM fx_rate WHERE source = 'TEST')"
        )
        conn.execute("DELETE FROM fx_rate WHERE source = 'TEST'")


def _add_rate(rate, fetched_at):
    with psycopg.connect(DSN) as conn:
        row = conn.execute(
            """
            INSERT INTO fx_rate (base_ccy, quote_ccy, rate, source, fetched_at)
            VALUES ('USD', 'KES', %s, 'TEST', %s)
            RETURNING id
            """,
            (rate, fetched_at),
        ).fetchone()
    return str(row[0])


def _booking(reference=None):
    db = site_db.connect()
    try:
        if reference:
            return site_bookings.find(db, reference)
        return db.execute(
            site_bookings.SELECT
            + " WHERE b.contact_email::text LIKE %s"
            " ORDER BY b.created_at DESC, b.id DESC LIMIT 1",
            (TEST_EMAIL,),
        ).fetchone()
    finally:
        db.close()


def _latest_payment():
    db = site_db.connect()
    try:
        return db.execute(
            "SELECT * FROM site_payment ORDER BY id DESC LIMIT 1"
        ).fetchone()
    finally:
        db.close()


def _form(email="fx@example.com", **overrides):
    data = {
        "service": "package",
        "package_slug": "maasai-mara",
        "travel_date": TRAVEL,
        "adults": "2",
        "children": "1",
        "residency": "international",
        "pickup_point": PICKUP_POINTS[0],
        "room_type": ROOM_TYPES[1],
        "full_name": "Fx Tester",
        "email": email,
        "phone": "+254700000009",
        "country": "United Kingdom",
        "notes": "fx test",
        "promo_code": "",
    }
    data.update(overrides)
    return data


def _expected_deposit(total_usd, rate):
    """30% of the USD total, converted to 10-KES steps (half-up)."""
    usd_deposit = round(total_usd * site.DEPOSIT_RATE)
    return math.floor(usd_deposit * rate / 10 + 0.5) * 10


def test_usd_quote_pays_in_shillings_at_the_rate_it_booked():
    _clear_test_rates()
    _add_rate("130.000000", "2026-11-27 09:00:00+03")
    newest = _add_rate("131.250000", "2026-11-28 09:00:00+03")

    client = site.app.test_client()
    response = client.post("/book", data=_form())
    assert response.status_code == 303, response.get_data(as_text=True)[:600]

    booking = _booking()
    assert booking["quote_currency"] == "USD"
    assert booking["total_usd"] and booking["total_usd"] > 0
    # The quote pinned the newest CBK row, not the older one and not an env value.
    assert booking["fx_rate_id"] == newest
    assert Decimal(booking["fx_rate"]) == Decimal("131.25")
    assert booking["fx_rate_source"] == "TEST"

    expected = _expected_deposit(booking["total_usd"], 131.25)
    page = client.get(f"/pay/{booking['reference']}")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "131.25" in html
    assert f"KES {expected:,}" in html
    assert _booking(booking["reference"])["deposit_kes"] == expected

    # A rate published after booking must not re-price what was quoted.
    _add_rate("140.000000", "2026-11-29 09:00:00+03")
    again = client.get(f"/pay/{booking['reference']}")
    assert f"KES {expected:,}" in again.get_data(as_text=True)
    assert _booking(booking["reference"])["deposit_kes"] == expected
    assert Decimal(_booking(booking["reference"])["fx_rate"]) == Decimal("131.25")

    # The charge itself carries the same rate, so KES can be tied to USD later.
    started = client.post(
        f"/pay/{booking['reference']}/mpesa", data={"phone": "0712345678"}
    )
    assert started.status_code == 303, started.get_data(as_text=True)[:600]
    payment = _latest_payment()
    assert payment["amount"] == expected
    assert str(payment["fx_rate_id"]) == newest
    assert Decimal(str(payment["fx_rate"])) == Decimal("131.25")


def test_the_balance_is_the_usd_total_minus_what_was_paid():
    booking = _booking()
    assert booking is not None and booking["quote_currency"] == "USD"
    total = site.fx.shillings(
        Decimal(booking["total_usd"]), Decimal(booking["fx_rate"]), round_to=10
    )
    with site.app.app_context():
        assert site.payable_total_kes(booking) == total
        paid = booking["deposit_kes"] or 0
        assert site.balance_due_kes(booking) == max(total - paid, 0)
    # The resident price shown beside the USD quote is not the collection total.
    assert total != booking["total_kes"]


def test_a_kes_quote_snapshots_no_rate():
    _clear_test_rates()
    client = site.app.test_client()
    response = client.post(
        "/book", data=_form(email="fx-kes@example.com", residency="resident")
    )
    assert response.status_code == 303, response.get_data(as_text=True)[:600]
    booking = _booking()
    assert booking["quote_currency"] == "KES"
    assert booking["fx_rate"] is None
    assert booking["fx_rate_id"] is None


if __name__ == "__main__":
    _clear_test_bookings()
    try:
        test_usd_quote_pays_in_shillings_at_the_rate_it_booked()
        print("  ✓ USD quote paid in KES at the rate pinned at booking")
        print("  ✓ a later CBK rate does not re-price an existing booking")
        print("  ✓ the payment row records the fx_rate_id and rate used")
        test_the_balance_is_the_usd_total_minus_what_was_paid()
        print("  ✓ balance follows the converted USD total, not the resident price")
        test_a_kes_quote_snapshots_no_rate()
        print("  ✓ a KES quote stores no FX snapshot")
    finally:
        _clear_test_rates()
        _clear_test_bookings()
    print("Checks passed.")
