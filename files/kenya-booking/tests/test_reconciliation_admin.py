"""The team's money-differences screen lists open items and closes them safely.

    # once, against a fresh pricing database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql

    # then
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_reconciliation_admin.py

The test seeds its own reconciliation items (shortfall, overpayment, and one
already settled) and drives the real routes with the app's test client.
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
os.environ["ADMIN_KEY"] = "recon-test-key"

import psycopg  # noqa: E402

import app as site  # noqa: E402

DSN = os.environ["DATABASE_URL"]
KEY = os.environ["ADMIN_KEY"]
SHORT = "RECONTEST-SHORT"
OVER = "RECONTEST-OVER"
DONE = "RECONTEST-DONE"


def _seed():
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "DELETE FROM reconciliation_item WHERE provider_txn_id LIKE 'RECONTEST-%'"
        )
        for txn, amount, expected, status in (
            (SHORT, 95000, 100000, "OPEN"),      # KES 950 against KES 1,000
            (OVER, 110000, 100000, "OPEN"),      # KES 1,100 against KES 1,000
            (DONE, 90000, 100000, "MATCHED"),    # already settled
        ):
            conn.execute(
                """
                INSERT INTO reconciliation_item (
                    provider, provider_txn_id, account_reference, booking_reference,
                    amount_minor, expected_minor, currency, reason, status, notes
                ) VALUES ('MPESA_STK', %s, 'SSK-261126-CTSY', 'SSK-261126-CTSY',
                          %s, %s, 'KES', 'AMOUNT_MISMATCH', %s, 'from a test')
                """,
                (txn, amount, expected, status),
            )


def _item(txn):
    with psycopg.connect(DSN) as conn:
        return conn.execute(
            "SELECT status, notes, resolved_at FROM reconciliation_item "
            "WHERE provider_txn_id = %s",
            (txn,),
        ).fetchone()


def _clean():
    with psycopg.connect(DSN) as conn:
        conn.execute(
            "DELETE FROM reconciliation_item WHERE provider_txn_id LIKE 'RECONTEST-%'"
        )


def test_the_screen_lists_only_open_items():
    client = site.app.test_client()
    page = client.get(f"/admin/reconciliation?key={KEY}")
    html = page.get_data(as_text=True)

    assert page.status_code == 200
    assert SHORT in html and OVER in html
    assert DONE not in html                    # already resolved: not on the queue
    assert "Short 50.00" in html               # the shortfall, in shillings
    assert "Over 100.00" in html               # the overpayment
    assert "open item" in html


def test_the_bookings_page_shows_how_many_are_open():
    client = site.app.test_client()
    with psycopg.connect(DSN) as conn:
        expected = conn.execute(
            "SELECT count(*) FROM reconciliation_item WHERE status = 'OPEN'"
        ).fetchone()[0]

    page = client.get(f"/admin?key={KEY}")
    html = page.get_data(as_text=True)

    assert page.status_code == 200
    assert expected >= 2                       # the two seeded items are open
    assert (
        f'Money differences <span class="pill pill-cancelled">{expected}</span>'
        in html
    )
    assert f"{expected} payments came in over or short" in html


def test_the_screen_needs_the_team_key():
    client = site.app.test_client()
    for path in ("/admin/reconciliation?key=wrong", "/admin/reconciliation"):
        page = client.get(path)
        assert page.status_code == 303, path
        assert "/admin/login" in page.headers["Location"]
    # And the sign-in form is what a signed-out visitor sees.
    assert "Access key" in client.get("/admin/login").get_data(as_text=True)


def test_resolving_an_item_records_the_decision_and_note():
    _seed()
    client = site.app.test_client()
    with psycopg.connect(DSN) as conn:
        item_id = conn.execute(
            "SELECT id::text FROM reconciliation_item WHERE provider_txn_id = %s",
            (SHORT,),
        ).fetchone()[0]

    response = client.post(
        "/admin/reconciliation/resolve",
        data={
            "key": KEY,
            "item_id": item_id,
            "resolution": "REFUNDED",
            "note": "Refunded the KES 50 by M-Pesa",
        },
    )
    assert response.status_code == 303, response.status_code

    status, notes, resolved_at = _item(SHORT)
    assert status == "REFUNDED"
    assert resolved_at is not None
    assert "from a test" in notes               # the original note survives
    assert "Refunded the KES 50 by M-Pesa" in notes

    # And it is off the queue now.
    page = client.get(f"/admin/reconciliation?key={KEY}")
    assert SHORT not in page.get_data(as_text=True)


def test_a_second_resolve_cannot_overwrite_the_first():
    client = site.app.test_client()
    with psycopg.connect(DSN) as conn:
        item_id = conn.execute(
            "SELECT id::text FROM reconciliation_item WHERE provider_txn_id = %s",
            (SHORT,),
        ).fetchone()[0]

    response = client.post(
        "/admin/reconciliation/resolve",
        data={"key": KEY, "item_id": item_id, "resolution": "WRITTEN_OFF"},
    )
    assert response.status_code == 404
    assert _item(SHORT)[0] == "REFUNDED"        # unchanged


def test_an_unknown_resolution_is_refused():
    _seed()
    client = site.app.test_client()
    with psycopg.connect(DSN) as conn:
        item_id = conn.execute(
            "SELECT id::text FROM reconciliation_item WHERE provider_txn_id = %s",
            (OVER,),
        ).fetchone()[0]

    response = client.post(
        "/admin/reconciliation/resolve",
        data={"key": KEY, "item_id": item_id, "resolution": "SHRUG"},
    )
    assert response.status_code == 400
    assert _item(OVER)[0] == "OPEN"


if __name__ == "__main__":
    try:
        _seed()
        test_the_screen_lists_only_open_items()
        print("  ✓ the queue shows open shortfalls and overpayments, not settled items")
        test_the_bookings_page_shows_how_many_are_open()
        print("  ✓ the bookings page carries the open count as a badge")
        test_the_screen_needs_the_team_key()
        print("  ✓ the screen needs the team key")
        test_resolving_an_item_records_the_decision_and_note()
        print("  ✓ resolving records the decision, keeps the old note, leaves the queue")
        test_a_second_resolve_cannot_overwrite_the_first()
        print("  ✓ a second resolve of the same item is refused")
        test_an_unknown_resolution_is_refused()
        print("  ✓ an unknown resolution is refused and changes nothing")
    finally:
        _clean()
    print("Checks passed.")
