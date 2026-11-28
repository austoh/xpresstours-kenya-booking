"""An M-Pesa callback is accepted within ±2% of the ask, and flagged outside it (§4.7).

    # once, against a fresh pricing database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_fx.sql

    # then
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_amount_tolerance.py

Every case is a USD-priced booking, i.e. one collected over M-Pesa in shillings
at a fixed rate. Money outside the tolerance is never rejected: the deposit is
still recorded, and the difference lands in reconciliation_item.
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
import site_bookings  # noqa: E402
import site_db  # noqa: E402
from data import PICKUP_POINTS, ROOM_TYPES  # noqa: E402

DSN = os.environ["DATABASE_URL"]
PHONE = "0712345678"
TEST_EMAIL = "%@example.com"


def _clear_test_bookings():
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


def _form(email):
    return {
        "service": "package",
        "package_slug": "maasai-mara",
        "travel_date": "2026-12-22",
        "adults": "2",
        "children": "1",
        "residency": "international",
        "pickup_point": PICKUP_POINTS[0],
        "room_type": ROOM_TYPES[1],
        "full_name": "Tolerance Tester",
        "email": email,
        "phone": "+254700000011",
        "country": "United Kingdom",
        "notes": "",
        "promo_code": "",
    }


def _db():
    return site_db.connect()


def _booking(reference):
    db = _db()
    try:
        return site_bookings.find(db, reference)
    finally:
        db.close()


def _payment(payment_id):
    db = _db()
    try:
        return db.execute(
            "SELECT * FROM site_payment WHERE id = ?", (payment_id,)
        ).fetchone()
    finally:
        db.close()


def _start_deposit(client, email):
    """Book, open the pay page (which fixes the shilling deposit), and send the prompt."""
    created = client.post("/book", data=_form(email))
    assert created.status_code == 303, created.get_data(as_text=True)[:500]
    reference = created.headers["Location"].rstrip("/").split("/")[-1]
    assert client.get(f"/pay/{reference}").status_code == 200
    started = client.post(f"/pay/{reference}/mpesa", data={"phone": PHONE})
    assert started.status_code == 303, started.get_data(as_text=True)[:500]

    db = _db()
    try:
        booking = site_bookings.find(db, reference)
        payment = db.execute(
            "SELECT * FROM site_payment WHERE reference = ? ORDER BY id DESC LIMIT 1",
            (reference,),
        ).fetchone()
    finally:
        db.close()
    return reference, booking["deposit_kes"], payment


def _callback(client, checkout_id, amount, receipt):
    items = [
        {"Name": "MpesaReceiptNumber", "Value": receipt},
        {"Name": "PhoneNumber", "Value": 254712345678},
    ]
    if amount is not None:
        items.insert(0, {"Name": "Amount", "Value": amount})
    response = client.post(
        "/mpesa/callback",
        json={
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": "test",
                    "CheckoutRequestID": checkout_id,
                    "ResultCode": 0,
                    "ResultDesc": "The service request is processed successfully.",
                    "CallbackMetadata": {"Item": items},
                }
            }
        },
    )
    assert response.status_code == 200


def _items(reference=None):
    db = _db()
    try:
        if reference:
            return db.execute(
                "SELECT * FROM reconciliation_item WHERE booking_reference = ?",
                (reference,),
            ).fetchall()
        return db.execute("SELECT * FROM reconciliation_item").fetchall()
    finally:
        db.close()


def test_a_small_difference_is_accepted_without_an_item():
    client = site.app.test_client()
    reference, deposit, payment = _start_deposit(client, "tolerance-ok@example.com")

    # 1% over: well inside the ±2% band.
    _callback(client, payment["checkout_request_id"], round(deposit * 1.01, 2), "TOLOK001")

    booking = _booking(reference)
    payment = _payment(payment["id"])
    assert booking["deposit_status"] == "paid"
    assert payment["status"] == "paid"
    assert payment["receipt"] == "TOLOK001"
    assert _items(reference) == []


def test_exactly_two_percent_is_still_accepted():
    client = site.app.test_client()
    reference, deposit, payment = _start_deposit(client, "tolerance-edge@example.com")

    _callback(client, payment["checkout_request_id"], round(deposit * 1.02, 2), "TOLEDGE1")

    assert _items(reference) == []
    assert _booking(reference)["deposit_status"] == "paid"


def test_a_shortfall_outside_the_band_keeps_the_money_and_opens_an_item():
    client = site.app.test_client()
    reference, deposit, payment = _start_deposit(client, "tolerance-short@example.com")
    paid = round(deposit * 0.95, 2)

    _callback(client, payment["checkout_request_id"], paid, "TOLSHORT")

    booking = _booking(reference)
    # The money is recorded, not bounced.
    assert booking["deposit_status"] == "paid"
    assert booking["status"] == "confirmed"
    assert "AMOUNT MISMATCH" in (booking["team_notes"] or "")

    items = _items(reference)
    assert len(items) == 1
    item = items[0]
    assert item["reason"] == "AMOUNT_MISMATCH"
    assert item["status"] == "OPEN"
    assert item["currency"] == "KES"
    assert item["amount_minor"] == int(round(paid * 100))
    assert item["expected_minor"] == deposit * 100
    assert item["provider_txn_id"] == "TOLSHORT"
    assert "Shortfall" in item["notes"]
    # The shilling figure is tied to the rate the booking was quoted at.
    assert str(item["fx_rate_id"]) == str(payment["fx_rate_id"])
    assert item["fx_rate"] == payment["fx_rate"]


def test_an_overpayment_outside_the_band_opens_an_item_too():
    client = site.app.test_client()
    reference, deposit, payment = _start_deposit(client, "tolerance-over@example.com")

    _callback(client, payment["checkout_request_id"], round(deposit * 1.10, 2), "TOLOVER1")

    items = _items(reference)
    assert len(items) == 1
    assert items[0]["amount_minor"] == int(round(deposit * 1.10 * 100))
    assert "Overpayment" in items[0]["notes"]


def test_a_retried_callback_does_not_open_a_second_item():
    client = site.app.test_client()
    reference, deposit, payment = _start_deposit(client, "tolerance-dup@example.com")
    paid = round(deposit * 0.90, 2)

    _callback(client, payment["checkout_request_id"], paid, "TOLDUP01")
    _callback(client, payment["checkout_request_id"], paid, "TOLDUP01")

    assert len(_items(reference)) == 1


def test_a_callback_without_an_amount_is_taken_at_face_value():
    client = site.app.test_client()
    reference, deposit, payment = _start_deposit(client, "tolerance-noamount@example.com")

    _callback(client, payment["checkout_request_id"], None, "TOLNOAMT")

    assert _items(reference) == []
    assert _booking(reference)["deposit_status"] == "paid"


if __name__ == "__main__":
    _clear_test_bookings()
    try:
        test_a_small_difference_is_accepted_without_an_item()
        print("  ✓ a callback 1% over the ask is accepted with no item")
        test_exactly_two_percent_is_still_accepted()
        print("  ✓ exactly ±2% is still inside the band")
        test_a_shortfall_outside_the_band_keeps_the_money_and_opens_an_item()
        print("  ✓ a 5% shortfall still pays the deposit and opens AMOUNT_MISMATCH")
        test_an_overpayment_outside_the_band_opens_an_item_too()
        print("  ✓ a 10% overpayment opens an item of its own")
        test_a_retried_callback_does_not_open_a_second_item()
        print("  ✓ a retried callback leaves exactly one item")
        test_a_callback_without_an_amount_is_taken_at_face_value()
        print("  ✓ a callback with no Amount is taken at face value")
    finally:
        _clear_test_bookings()
    print("Checks passed.")
