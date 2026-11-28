"""Each booking is linked to its customer in app_user, and repeat guests reuse it.

    # once, against a fresh pricing database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_web_pricing.sql

    # then
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_customer_link.py

Bookings are made through the real form. The email is the identity: the same
address in a different case is the same customer, and a shared phone number
never merges two people.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)
os.environ.setdefault("SECRET_KEY", "test-secret")

import psycopg  # noqa: E402

import app as site  # noqa: E402
from data import PICKUP_POINTS, ROOM_TYPES  # noqa: E402

DSN = os.environ["DATABASE_URL"]
DOMAIN = "%@customer-link.test"


def _form(email, phone="+254700000021", **overrides):
    data = {
        "service": "package",
        "package_slug": "maasai-mara",
        "travel_date": "2026-12-22",
        "adults": "2",
        "children": "0",
        "residency": "resident",
        "pickup_point": PICKUP_POINTS[0],
        "room_type": ROOM_TYPES[1],
        "full_name": "Repeat Guest",
        "email": email,
        "phone": phone,
        "country": "Nairobi",
        "notes": "",
        "promo_code": "",
    }
    data.update(overrides)
    return data


def _clear():
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "DELETE FROM reconciliation_item WHERE booking_reference IN "
            "(SELECT reference FROM booking WHERE contact_email::text LIKE %s)",
            (DOMAIN,),
        )
        conn.execute(
            "DELETE FROM booking WHERE contact_email::text LIKE %s", (DOMAIN,)
        )
        conn.execute("DELETE FROM app_user WHERE email::text LIKE %s", (DOMAIN,))


def _book(client, **data):
    response = client.post("/book", data=_form(**data))
    assert response.status_code == 303, response.get_data(as_text=True)[:500]
    return response.headers["Location"].rstrip("/").split("/")[-1]


def _booking(reference):
    with psycopg.connect(DSN) as conn:
        return conn.execute(
            "SELECT customer_id::text AS customer_id, contact_email::text AS email "
            "FROM booking WHERE reference = %s",
            (reference,),
        ).fetchone()


def _customer(email):
    with psycopg.connect(DSN) as conn:
        return conn.execute(
            "SELECT id::text, email::text, phone, full_name, role, password_hash "
            "FROM app_user WHERE email = %s",
            (email,),
        ).fetchone()


def test_a_new_booking_creates_a_customer_and_links_it():
    client = site.app.test_client()
    reference = _book(client, email="first@customer-link.test")

    booking = _booking(reference)
    assert booking[0], "the booking has no customer_id"

    customer = _customer("first@customer-link.test")
    assert customer is not None
    assert customer[0] == booking[0]
    assert customer[2] == "254700000021"          # stored as E.164 digits
    assert customer[3] == "Repeat Guest"
    assert customer[4] == "CUSTOMER"              # an enquiry is not staff
    assert customer[5] is None                    # and has no password yet


def test_a_repeat_guest_reuses_the_same_customer_record():
    client = site.app.test_client()
    first = _book(client, email="repeat@customer-link.test", phone="+254700000022")
    # Same person, same address typed in a different case. A different date,
    # because booking refuses a duplicate (email, date, package) on purpose.
    second = _book(
        client,
        email="REPEAT@customer-link.test",
        phone="+254700000022",
        travel_date="2026-12-24",
    )

    with psycopg.connect(DSN) as conn:
        ids = conn.execute(
            "SELECT customer_id::text FROM booking WHERE reference IN (%s, %s)",
            (first, second),
        ).fetchall()
        count = conn.execute(
            "SELECT count(*) FROM app_user WHERE email = %s",
            ("repeat@customer-link.test",),
        ).fetchone()[0]

    assert ids[0][0] == ids[1][0]                 # one customer, two bookings
    assert count == 1


def test_a_new_phone_on_an_existing_email_does_not_rewrite_the_record():
    client = site.app.test_client()
    first = _book(client, email="moved@customer-link.test", phone="+254700000023")
    second = _book(
        client,
        email="moved@customer-link.test",
        phone="+254711111111",
        travel_date="2026-12-24",
    )

    assert _booking(first)[0] == _booking(second)[0]
    assert _customer("moved@customer-link.test")[2] == "254700000023"


def test_a_shared_phone_number_does_not_merge_two_customers():
    client = site.app.test_client()
    first = _book(client, email="parent@customer-link.test", phone="+254700000024")
    second = _book(client, email="child@customer-link.test", phone="+254700000024")

    parent = _booking(first)[0]
    child = _booking(second)[0]
    assert parent != child                        # different people, same phone
    assert _customer("parent@customer-link.test")[2] == "254700000024"
    assert _customer("child@customer-link.test")[2] is None


if __name__ == "__main__":
    _clear()
    try:
        test_a_new_booking_creates_a_customer_and_links_it()
        print("  ✓ a booking creates its app_user and points customer_id at it")
        test_a_repeat_guest_reuses_the_same_customer_record()
        print("  ✓ a repeat email (any case) links both bookings to one customer")
        test_a_new_phone_on_an_existing_email_does_not_rewrite_the_record()
        print("  ✓ a changed phone number does not rewrite the record")
        test_a_shared_phone_number_does_not_merge_two_customers()
        print("  ✓ a shared phone number never merges two customers")
    finally:
        _clear()
    print("Checks passed.")
