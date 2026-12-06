"""The 10% for a repeat guest, and the 10% for the friend who sent them.

Two rules, both worth 10% off a package booking:

* a returning guest — an email that has booked with us before — is quoted with
  RETURN10 automatically, without typing anything;
* a guest who shares their own code earns one 10% off their next trip
  (FRIEND10) each time a brand-new customer books with that code.

Both are ordinary promo codes in the pricing engine, so the quote, the stored
booking, the receipt and the per-customer limits all behave exactly as they do
for a code somebody typed. Nothing is discounted twice: one booking carries one
code.

The email address is the identity. It is what a guest repeats when they come
back, and it is already what groups their bookings together (customers.py).
"""

from __future__ import annotations

import secrets

# What each reason is called in the engine, and on the booking.
AUTO_CODES = {"returning": "RETURN10", "referral": "FRIEND10"}
AUTO_LABELS = {
    "returning": "Returning guest — 10% off",
    "referral": "Friend discount — 10% off",
}

# No vowels, so a code cannot spell anything unfortunate, and no 0/1 to be
# mistaken for O and I when it is read down a phone.
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def reason_for_code(code) -> str:
    """'RETURN10' -> 'returning', 'FRIEND10' -> 'referral', anything else ''."""
    code = str(code or "").strip().upper()
    for reason, auto_code in AUTO_CODES.items():
        if auto_code == code:
            return reason
    return ""


def pretty_label(label) -> str:
    """Say what the discount is for, in words a guest reads once.

    The engine calls every discount line "Promo CODE (… off)". That is right for
    a code somebody typed, but our two are not a code anyone was given — they
    are why the price dropped — so those lines are named plainly.
    """
    text = str(label or "")
    for reason, code in AUTO_CODES.items():
        if text.startswith(f"Promo {code}"):
            return AUTO_LABELS[reason]
    return text


def tidy_email(email) -> str:
    return str(email or "").strip().lower()


def _new_code() -> str:
    return "XT" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def share_code(conn, email) -> str:
    """This guest's code, making one the first time they are asked for it."""
    email = tidy_email(email)
    if not email:
        return ""
    row = conn.execute(
        "SELECT share_code FROM customer_discount WHERE email = ?", (email,)
    ).fetchone()
    if row:
        return row["share_code"]
    for _ in range(8):
        try:
            conn.execute(
                "INSERT INTO customer_discount (email, share_code) VALUES (?, ?) "
                "ON CONFLICT DO NOTHING",
                (email, _new_code()),
            )
        except Exception:  # noqa: BLE001 - a clash on the code just tries again
            conn.rollback()
            continue
        row = conn.execute(
            "SELECT share_code FROM customer_discount WHERE email = ?", (email,)
        ).fetchone()
        if row:
            return row["share_code"]
    return ""


def owner_of(conn, code) -> str:
    """Whose code this is, or an empty string when it is nobody's."""
    code = str(code or "").strip().upper()
    if not code:
        return ""
    row = conn.execute(
        "SELECT email::text AS email FROM customer_discount WHERE share_code = ?",
        (code,),
    ).fetchone()
    return row["email"] if row else ""


def credits(conn, email) -> int:
    email = tidy_email(email)
    if not email:
        return 0
    row = conn.execute(
        "SELECT credits FROM customer_discount WHERE email = ?", (email,)
    ).fetchone()
    return int(row["credits"]) if row else 0


def has_booked(conn, email) -> bool:
    """Has this address booked with us before? Any booking counts but a
    cancelled one, so a guest who cancelled is not owed loyalty."""
    email = tidy_email(email)
    if not email:
        return False
    row = conn.execute(
        "SELECT 1 AS found FROM booking "
        "WHERE lower(contact_email::text) = ? "
        "AND pipeline_status <> 'cancelled' "
        "AND status <> 'CANCELLED'::booking_status LIMIT 1",
        (email,),
    ).fetchone()
    return row is not None


def reason(conn, email) -> str:
    """Why this guest is due the automatic 10%: 'referral', 'returning' or ''."""
    email = tidy_email(email)
    if not email:
        return ""
    if credits(conn, email) > 0:
        return "referral"
    if has_booked(conn, email):
        return "returning"
    return ""


def award(conn, code, new_email) -> bool:
    """A new customer used somebody's code. Give that somebody a credit.

    Only one award per new customer, so a code cannot be farmed by booking
    twice; and never to the person who booked, so a guest cannot refer
    themselves.
    """
    code = str(code or "").strip().upper()
    new_email = tidy_email(new_email)
    owner = owner_of(conn, code)
    if not owner or not new_email or owner == new_email:
        return False
    cursor = conn.execute(
        "INSERT INTO referral_award (new_email, share_code) VALUES (?, ?) "
        "ON CONFLICT (new_email) DO NOTHING",
        (new_email, code),
    )
    if cursor.rowcount == 0:
        return False
    conn.execute(
        "UPDATE customer_discount SET credits = credits + 1, updated_at = now() "
        "WHERE email = ?",
        (owner,),
    )
    return True


def spend(conn, email) -> bool:
    """Use up one friend discount. False when there was none to use."""
    cursor = conn.execute(
        "UPDATE customer_discount SET credits = credits - 1, updated_at = now() "
        "WHERE email = ? AND credits > 0",
        (tidy_email(email),),
    )
    return cursor.rowcount > 0
