"""Every booking belongs to a customer — ``app_user``.

An enquiry carries a name, an email and a phone number. Until now those lived
only on the booking row, so the same person booking twice looked like two
strangers. This module gives each person one record in ``app_user`` and links
their bookings to it through ``booking.customer_id``.

The email address is the identity: it is unique and case-insensitive
(``citext``), and it is what a customer repeats when they come back. The phone
is recorded when it is free, but it is not used to merge two records — a family
can share a number, and merging on it would hand one person another's booking
history.

Records are created with no password and the default ``CUSTOMER`` role: a
website enquiry is not an account yet. A password, verification and a login are
added later against the same row, so nothing has to be merged then.

With the link in place, per-customer rules (``promo_code.max_per_customer``,
repeat-guest pricing, a customer's booking history) have something to count.
"""

from __future__ import annotations

import re

_INSERT = """
INSERT INTO app_user (email, phone, full_name)
VALUES (%s, %s, %s)
ON CONFLICT DO NOTHING
RETURNING id::text AS id
"""

_FIND = "SELECT id::text AS id FROM app_user WHERE email = %s"


def normalise_phone(raw: str) -> str:
    """0712 345 678 / +254712345678 / 254712345678 -> 254712345678.

    The same rule the M-Pesa code uses, so a customer's phone on ``app_user``
    and the number a payment is sent to are always the same shape.
    """
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("0"):
        digits = "254" + digits[1:]
    elif digits.startswith("7") or digits.startswith("1"):
        digits = "254" + digits
    elif digits.startswith("2540"):
        digits = "254" + digits[4:]
    return digits


def link(
    conn,
    *,
    email: str,
    phone: str | None = None,
    full_name: str | None = None,
) -> str:
    """Return the ``app_user`` id for this person, creating the record if new.

    ``phone`` must already be E.164 digits (``254712345678``); the booking form's
    ``normalise_phone`` does that. Runs inside the caller's transaction, which is
    the same one that writes the booking — so a booking never points at a
    customer that was not committed.

    ``ON CONFLICT DO NOTHING`` covers both unique columns: if another record
    already holds this phone number, the insert simply does nothing and the
    person gets a record with the email only.
    """
    email = (email or "").strip()
    if not email:
        raise ValueError("A customer record needs an email address.")
    phone = (phone or "").strip() or None
    full_name = (full_name or "").strip() or None

    row = conn.execute(_FIND, (email,)).fetchone()
    if row is None:
        row = conn.execute(_INSERT, (email, phone, full_name)).fetchone()
    if row is None:
        # Either the insert conflicted (someone else has this phone) or another
        # request created the same email a moment ago.
        row = conn.execute(_FIND, (email,)).fetchone()
    if row is None:
        row = conn.execute(_INSERT, (email, None, full_name)).fetchone()
    if row is None:
        row = conn.execute(_FIND, (email,)).fetchone()
    if row is None:  # pragma: no cover - would mean the row vanished mid-request
        raise RuntimeError(f"Could not link a customer record for {email}")

    _top_up(conn, row["id"], full_name, phone)
    return row["id"]


def _top_up(conn, user_id: str, full_name: str | None, phone: str | None) -> None:
    """Fill blanks on an existing record without overwriting anything filled."""
    conn.execute(
        "UPDATE app_user SET full_name = COALESCE(full_name, %s) WHERE id = %s::uuid",
        (full_name, user_id),
    )
    if not phone:
        return
    taken = conn.execute(
        "SELECT 1 FROM app_user WHERE phone = %s AND id <> %s::uuid",
        (phone, user_id),
    ).fetchone()
    if taken is None:
        conn.execute(
            "UPDATE app_user SET phone = COALESCE(phone, %s) WHERE id = %s::uuid",
            (phone, user_id),
        )


def backfill(conn) -> int:
    """Link bookings that predate the link. Returns how many were updated.

    Safe to re-run: only rows with no ``customer_id`` are touched, and the
    per-email lookup means a repeat customer's older bookings join the same
    record as their newer ones.
    """
    rows = conn.execute(
        """
        SELECT reference, contact_email::text AS email, contact_phone, contact_name
          FROM booking
         WHERE customer_id IS NULL
         ORDER BY created_at
        """
    ).fetchall()

    for row in rows:
        customer_id = link(
            conn,
            email=row["email"],
            phone=normalise_phone(row["contact_phone"]) or None,
            full_name=row["contact_name"],
        )
        conn.execute(
            "UPDATE booking SET customer_id = %s::uuid WHERE reference = %s",
            (customer_id, row["reference"]),
        )
    return len(rows)
