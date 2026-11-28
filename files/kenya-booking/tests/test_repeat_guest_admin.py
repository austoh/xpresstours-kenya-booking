"""The bookings screen tells the team when a guest has been with us before.

    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_repeat_guest_admin.py

Two enquiries from one email address are made through the real /book route, then
the admin page is read as the team sees it: the older booking says "First
booking", the newer one says "Repeat guest" and lists the earlier trip. Email is
the customer identity (customers.py), so that is what the history groups on.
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
os.environ["ADMIN_KEY"] = "repeat-guest-key"

import psycopg  # noqa: E402

import app as site  # noqa: E402

DSN = os.environ["DATABASE_URL"]
KEY = os.environ["ADMIN_KEY"]
TEST_EMAIL = "%@example.com"


def _clear():
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "DELETE FROM reconciliation_item WHERE booking_reference IN "
            "(SELECT reference FROM booking "
            "  WHERE lower(contact_email::text) LIKE %s)",
            (TEST_EMAIL,),
        )
        conn.execute(
            "DELETE FROM booking WHERE lower(contact_email::text) LIKE %s",
            (TEST_EMAIL,)
        )
        conn.execute(
            "DELETE FROM app_user WHERE email::text LIKE %s "
            "AND NOT EXISTS (SELECT 1 FROM booking b WHERE b.customer_id = app_user.id)",
            (TEST_EMAIL,),
        )


def _client():
    client = site.app.test_client()
    client.post("/admin/login", data={"key": KEY})
    return client


def _book(client, *, email, travel, name, phone="+254700000021"):
    """Make a booking through the public form; return its reference."""
    response = client.post(
        "/book",
        data={
            "service": "package",
            "package_slug": "maasai-mara",
            "travel_date": travel,
            "adults": "2",
            "children": "0",
            "residency": "resident",
            "pickup_point": "Nairobi hotel or residence",
            "room_type": "No preference",
            "full_name": name,
            "email": email,
            "phone": phone,
            "country": "Nairobi",
            "notes": "",
            "promo_code": "",
        },
    )
    assert response.status_code == 303, response.get_data(as_text=True)[:400]
    return response.headers["Location"].rstrip("/").split("/")[-1]


def _row(html, reference):
    """The table row for one booking, so assertions stay on the right guest."""
    needle = f"<strong>{reference}</strong>"   # the reference at the top of its own row
    for chunk in html.split("<tr>"):
        if needle in chunk:
            return chunk
    raise AssertionError(f"no row for {reference}")


def test_a_returning_guest_is_marked_and_their_earlier_trip_listed():
    client = _client()
    first = _book(client, email="repeat@example.com", travel="2026-12-22", name="Amina Repeat")
    second = _book(client, email="Repeat@Example.com", travel="2026-12-29", name="Amina Repeat")

    html = client.get("/admin", query_string={"q": "repeat@example.com"}).get_data(as_text=True)
    first_row = _row(html, first)
    second_row = _row(html, second)

    # The older enquiry is the arrival; the newer one is the guest returning.
    assert "First booking" in first_row
    assert "Repeat guest · booking 2" in second_row
    assert "1 earlier booking" in second_row
    assert first in second_row          # their earlier trip, with its reference
    assert "Maasai Mara" in second_row


def test_a_new_email_with_the_same_phone_is_recognised():
    client = _client()
    first = _book(
        client,
        email="phone-old@example.com",
        travel="2026-12-22",
        name="Joseph Phone",
        phone="+254700000041",
    )
    second = _book(
        client,
        email="phone-new@example.com",
        travel="2026-12-29",
        name="Joseph Phone",
        phone="0700 000 041",          # same number, different shape
    )

    html = client.get("/admin", query_string={"q": "phone"}).get_data(as_text=True)
    second_row = _row(html, second)

    assert "Repeat guest · booking 2" in second_row
    assert "Known by phone number only" in second_row
    assert "1 earlier booking" in second_row
    assert first in second_row                      # the earlier trip is listed
    assert "phone-old@example.com" in second_row    # with the address used then


def test_a_new_guest_is_not_labelled_a_repeat():
    client = _client()
    reference = _book(
        client,
        email="newcomer@example.com",
        travel="2026-12-22",
        name="New Guest",
        phone="+254700000051",      # a number nobody else in this run used
    )

    html = client.get("/admin", query_string={"q": "newcomer@example.com"}).get_data(as_text=True)
    row = _row(html, reference)

    assert "First booking" in row
    assert "Repeat guest" not in row
    assert "earlier booking" not in row


if __name__ == "__main__":
    _clear()
    try:
        test_a_returning_guest_is_marked_and_their_earlier_trip_listed()
        print("  ✓ a second booking from the same email is marked, with the earlier trip listed")
        test_a_new_email_with_the_same_phone_is_recognised()
        print("  ✓ a new email with the same phone number is recognised, and says so")
        test_a_new_guest_is_not_labelled_a_repeat()
        print("  ✓ a first-time guest is marked as a first booking")
    finally:
        _clear()
    print("Checks passed.")
