"""The booking form applies a promo code exactly once, and refuses to book when it can't (§6.6).

    # once, against a fresh pricing database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql

    # then
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_booking_flow.py

Each test drives the real Flask app with its test client against the real
PostgreSQL booking table, so what is exercised is the route, not a helper. Test
bookings carry an @example.com address and are deleted before each run.
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)
os.environ.setdefault("SECRET_KEY", "test-secret")

import psycopg  # noqa: E402

import app as site  # noqa: E402
import quote_service  # noqa: E402
import site_bookings  # noqa: E402
import site_db  # noqa: E402
from data import PACKAGE_BY_SLUG, PICKUP_POINTS, ROOM_TYPES  # noqa: E402

DSN = os.environ["DATABASE_URL"]
CODE = "BOOKFLOW10"
TRAVEL = "2026-12-22"           # inside the 2026 calendar, in the future
TRAVEL_DATE = date(2026, 12, 22)
MARA = PACKAGE_BY_SLUG["maasai-mara"]
TEST_EMAIL = "%@example.com"


def _clear_test_bookings():
    """Remove this suite's bookings — theirs may pin quotes and rates."""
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


def _seed_promo(redeemed_count=0, max_redemptions=2, percent_off=0.100):
    _clear_test_bookings()
    with psycopg.connect(DSN) as conn:
        # Quotes pin the code they were priced with, so earlier runs' quotes go
        # first; otherwise the promo row is no longer deletable.
        conn.execute(
            "DELETE FROM quote WHERE promo_code_id IN "
            "(SELECT id FROM promo_code WHERE code = %s)",
            (CODE,),
        )
        conn.execute("DELETE FROM promo_code WHERE code = %s", (CODE,))
        conn.execute(
            """
            INSERT INTO promo_code (
                code, description, discount_type, percent_off, min_spend_minor,
                package_id, valid_from, valid_to, max_redemptions,
                max_per_customer, redeemed_count, is_active
            )
            VALUES (
                %s, 'Booking-flow test promo', 'PERCENT', %s, 0,
                (SELECT id FROM package WHERE slug = 'maasai-mara'),
                TIMESTAMPTZ '2026-01-01 00:00:00+03',
                TIMESTAMPTZ '2026-12-31 23:59:59+03',
                %s, 1, %s, true
            )
            """,
            (CODE, percent_off, max_redemptions, redeemed_count),
        )


def _redeemed_count():
    with psycopg.connect(DSN) as conn:
        return conn.execute(
            "SELECT redeemed_count FROM promo_code WHERE code = %s", (CODE,)
        ).fetchone()[0]


def _booking_count():
    db = site_db.connect()
    try:
        return db.execute("SELECT count(*) AS total FROM booking").fetchone()["total"]
    finally:
        db.close()


def _latest_booking():
    db = site_db.connect()
    try:
        return db.execute(
            site_bookings.SELECT
            + " WHERE b.contact_email::text LIKE %s"
            " ORDER BY b.created_at DESC, b.id DESC LIMIT 1",
            (TEST_EMAIL,),
        ).fetchone()
    finally:
        db.close()


def _form(**overrides):
    data = {
        "service": "package",
        "package_slug": "maasai-mara",
        "travel_date": TRAVEL,
        "adults": "2",
        "children": "1",
        "residency": "resident",
        "pickup_point": PICKUP_POINTS[0],
        "room_type": ROOM_TYPES[1],
        "full_name": "Promo Flow",
        "email": "promo@example.com",
        "phone": "+254700000003",
        "country": "Nairobi",
        "notes": "promo flow test",
        "promo_code": CODE,
    }
    data.update(overrides)
    return data


def test_quote_page_shows_the_discount_line():
    _seed_promo()
    client = site.app.test_client()
    page = client.get(
        "/book",
        query_string={
            "package": "maasai-mara",
            "travel_date": TRAVEL,
            "adults": 2,
            "children": 1,
            "residency": "resident",
            "promo_code": CODE.lower(),   # case-insensitive
        },
    )
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Promo BOOKFLOW10 (−10% off)" in html
    assert "119,394.00" in html        # 132,660 less 10%
    assert "Your itemised quote" in html


def test_booking_redeems_the_code_once():
    _seed_promo(redeemed_count=0)
    before = _booking_count()
    client = site.app.test_client()

    response = client.post("/book", data=_form())
    assert response.status_code == 303, response.status_code

    assert _booking_count() == before + 1
    assert _redeemed_count() == 1

    booking = _latest_booking()
    assert booking["total_kes"] == 119394      # the discounted total
    assert booking["quote_currency"] == "KES"
    assert booking["quote_json"] and CODE in booking["quote_json"]


def test_an_exhausted_code_aborts_the_booking():
    _seed_promo(redeemed_count=0, max_redemptions=1)
    client = site.app.test_client()

    # The quote the customer is looking at, priced while one redemption was left.
    stale = quote_service.build(MARA, TRAVEL_DATE, 2, 1, "resident", CODE)
    assert stale and stale.get("lines") and stale["raw"]["promo"]["code"] == CODE

    # Somebody else takes the last redemption between the quote and the submit.
    _seed_promo(redeemed_count=1, max_redemptions=1)
    before = _booking_count()

    original_build = quote_service.build
    quote_service.build = lambda *a, **k: stale
    try:
        response = client.post("/book", data=_form())
    finally:
        quote_service.build = original_build

    assert response.status_code == 409, response.status_code
    html = response.get_data(as_text=True)
    assert "fully redeemed" in html
    assert _booking_count() == before          # nothing was written
    assert _redeemed_count() == 1              # and nothing was consumed


def test_an_unknown_code_is_reported_not_dropped():
    _seed_promo()
    before = _booking_count()
    client = site.app.test_client()

    response = client.post("/book", data=_form(promo_code="NOSUCHCODE"))
    assert response.status_code == 409, response.status_code
    assert "does not exist" in response.get_data(as_text=True)
    assert _booking_count() == before
    assert _redeemed_count() == 0


def _pg_quote(reference):
    """The stored quote row and how many lines it has, straight from PostgreSQL."""
    with psycopg.connect(DSN) as conn:
        row = conn.execute(
            "SELECT id, reference, status, total_minor, currency, fx_rate_id "
            "FROM quote WHERE reference = %s",
            (reference,),
        ).fetchone()
        lines = conn.execute(
            "SELECT count(*) FROM quote_line WHERE quote_id = %s::uuid", (str(row[0]),)
        ).fetchone()[0]
    return row, lines


def _booking_quote_link(reference):
    """The booking row's quote_id, as text, read from the booking table itself."""
    with psycopg.connect(DSN) as conn:
        row = conn.execute(
            "SELECT quote_id::text, status FROM booking WHERE reference = %s",
            (reference,),
        ).fetchone()
    return row


def test_booking_stores_its_quote_in_postgres():
    _seed_promo()
    client = site.app.test_client()

    response = client.post("/book", data=_form())
    assert response.status_code == 303, response.status_code

    booking = _latest_booking()
    assert booking["quote_reference"].startswith("Q-")
    row, line_count = _pg_quote(booking["quote_reference"])
    assert row is not None, booking["quote_reference"]
    assert row[2] == "CONVERTED"
    assert row[3] == booking["total_kes"] * 100   # KES 119,394 -> 11,939,400 minor
    assert row[4] == "KES"
    assert line_count >= 2                         # the stay plus the discount line
    assert '"quote_id"' in booking["quote_json"]   # booking_json carries the same link

    # The booking lives in PostgreSQL and points at that quote row.
    quote_id, spec_status = _booking_quote_link(booking["reference"])
    assert quote_id == str(row[0])
    assert spec_status == "PENDING_PAYMENT"


def test_usd_booking_quote_pins_the_cbk_rate():
    client = site.app.test_client()

    response = client.post(
        "/book",
        data=_form(
            email="usd-quote@example.com", residency="international", promo_code=""
        ),
    )
    assert response.status_code == 303, response.status_code

    booking = _latest_booking()
    assert booking["quote_currency"] == "USD"
    assert booking["fx_rate_id"]
    row, _ = _pg_quote(booking["quote_reference"])
    assert row[4] == "USD"
    assert str(row[5]) == booking["fx_rate_id"]


def test_booking_without_a_code_redeems_nothing():
    _seed_promo()
    before = _booking_count()
    client = site.app.test_client()

    response = client.post("/book", data=_form(promo_code=""))
    assert response.status_code == 303
    assert _booking_count() == before + 1
    assert _redeemed_count() == 0


if __name__ == "__main__":
    test_quote_page_shows_the_discount_line()
    test_booking_redeems_the_code_once()
    test_an_exhausted_code_aborts_the_booking()
    test_an_unknown_code_is_reported_not_dropped()
    test_booking_without_a_code_redeems_nothing()
    test_booking_stores_its_quote_in_postgres()
    test_usd_booking_quote_pins_the_cbk_rate()
    _clear_test_bookings()

    print("Checks passed:")
    print("  the quote page shows the promo as its own discount line")
    print("  booking with a valid code increments redeemed_count once")
    print("  a code exhausted between quote and submit returns 409")
    print("  the aborted booking writes no row and consumes no redemption")
    print("  an unknown code is reported on the form, not silently dropped")
    print("  a booking without a code touches no redemption")
    print("  the booking row lives in PostgreSQL and links its quote_id")
