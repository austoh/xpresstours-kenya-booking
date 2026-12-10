"""Hotel partners — accounts, invites, and the view a hotel may see.

The money model this implements: the guest pays XpressTours in full, XpressTours
keeps its percentage, and the hotel is remitted the rest after the stay, on a
weekly statement.

Three rules shape the code:

* **A hotel sees only its own stays.** Every read takes a ``hotel_id`` and filters
  by it. The hotel id comes from the server's session, never from the browser.
* **Commission is copied onto the stay when the booking is taken.** Changing a
  hotel's percentage later cannot rewrite what an old stay was worth.
* **The commission is charged on the accommodation line**, not the whole trip:
  the vehicle, the guide and the park gate are XpressTours' own costs and have
  nothing to do with the hotel. A booking whose quote has no accommodation line
  (a flat-priced trip) is skipped rather than guessed at.

Passwords are hashed with Werkzeug, the invite token is stored hashed, and both
the invite and the session cookie are short-lived.
"""

from __future__ import annotations

import hashlib
import math
import os
import secrets
import uuid as uuidlib
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable, Sequence

import photos as photo_store
from werkzeug.security import check_password_hash, generate_password_hash

INVITE_DAYS = 7
MAX_FAILURES = 5
FAILURE_LOCK_MINUTES = 15
MIN_PASSWORD = 8

TIER_PERCENT = {"standard": 12.0, "premium": 15.0}
TIERS = {"standard": "Standard 12%", "premium": "Premium placement 15%"}
STATUSES = {
    "invited": "Invited — no password yet",
    "active": "Active",
    "suspended": "Suspended",
}


# --------------------------------------------------------------------- helpers
def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _money(amount_minor: int | None) -> float:
    return 0.0 if amount_minor is None else int(amount_minor) / 100


def tidy_email(raw: Any) -> str:
    return (str(raw or "")).strip().lower()


def email_problem(email: str) -> str | None:
    if not email or "@" not in email or "." not in email.split("@")[-1] or ".." in email:
        return "That email address does not look right."
    if len(email) > 254:
        return "That email address is too long."
    return None


def password_problem(password: str) -> str | None:
    if len(password or "") < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters."
    return None


def percentage_for(tier: str, typed) -> float:
    """The percentage to store, with the tier and the number kept in step.

    The tier labels are the percentage — "Standard 12%", "Premium placement
    15%" — so choosing Premium while the number is still sitting at Standard's
    12 has to store 15, not 12. Premium is fixed: whatever is in the box, 15 is
    what is stored, so nobody can put a different figure on a premium hotel.
    Standard takes a negotiated figure (13.5, say) as typed.
    """
    tier = (tier or "standard").strip().lower()
    if tier == "premium":
        return TIER_PERCENT["premium"]
    try:
        pct = float(typed)
    except (TypeError, ValueError):
        pct = TIER_PERCENT.get(tier, 12.0)
    if tier not in TIER_PERCENT:
        return pct
    if any(abs(pct - value) < 1e-6 for value in TIER_PERCENT.values()):
        if abs(pct - TIER_PERCENT[tier]) > 1e-6:
            return TIER_PERCENT[tier]
    return pct


def commission_of(gross_minor: int, pct: float) -> tuple[int, int]:
    """(commission, net) in minor units, rounded to the nearest shilling."""
    commission = int(round(int(gross_minor) * float(pct)))
    return commission, int(gross_minor) - commission


# --------------------------------------------------------------------- partners
def create_partner(
    conn,
    *,
    name: str,
    contact_email: str,
    area: str = "",
    contact_name: str = "",
    phone: str = "",
    commission_pct: float = 0.12,
    tier: str = "standard",
    notes: str = "",
) -> dict[str, Any]:
    row = conn.execute(
        """
        INSERT INTO hotel_partner
            (name, area, contact_name, contact_email, phone, commission_pct, tier, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        RETURNING *
        """,
        (
            name.strip(),
            area.strip(),
            contact_name.strip(),
            tidy_email(contact_email),
            phone.strip(),
            float(commission_pct),
            tier if tier in TIERS else "standard",
            notes.strip(),
        ),
    ).fetchone()
    return row


def list_partners(conn) -> list[dict[str, Any]]:
    return (
        conn.execute(
            """
            SELECT h.*,
                   (SELECT count(*) FROM hotel_stay s WHERE s.hotel_id = h.id) AS stays,
                   (SELECT count(*) FROM hotel_stay s
                     WHERE s.hotel_id = h.id AND s.status = 'due') AS due,
                   (SELECT count(*) FROM hotel_variant v WHERE v.hotel_id = h.id) AS trips,
                   (SELECT u.email FROM hotel_user u WHERE u.hotel_id = h.id
                     ORDER BY u.created_at LIMIT 1) AS login_email,
                   (SELECT u.password_hash IS NOT NULL FROM hotel_user u
                     WHERE u.hotel_id = h.id ORDER BY u.created_at LIMIT 1) AS has_password
              FROM hotel_partner h
             ORDER BY h.status = 'active' DESC, h.name
            """
        ).fetchall()
        or []
    )


def get(conn, hotel_id) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM hotel_partner WHERE id = ?", (hotel_id,)).fetchone()


def update_partner(conn, hotel_id, **fields) -> None:
    allowed = {
        "name", "area", "contact_name", "contact_email", "phone",
        "commission_pct", "tier", "status", "notes",
    }
    sets, params = [], []
    for key, value in fields.items():
        if key not in allowed:
            continue
        if key == "commission_pct":
            value = float(value)
        if key == "contact_email":
            value = tidy_email(value)
        sets.append(f"{key} = ?")
        params.append(value)
    if not sets:
        return
    params.append(hotel_id)
    conn.execute(
        f"UPDATE hotel_partner SET {', '.join(sets)}, updated_at = now() WHERE id = ?",
        tuple(params),
    )


def variants(conn, hotel_id) -> list[str]:
    rows = conn.execute(
        "SELECT variant_code FROM hotel_variant WHERE hotel_id = ? ORDER BY variant_code",
        (hotel_id,),
    ).fetchall()
    return [row["variant_code"] for row in rows or []]


def set_variants(conn, hotel_id, codes: Iterable[str]) -> None:
    wanted = sorted({str(code).strip() for code in codes if str(code).strip()})
    conn.execute("DELETE FROM hotel_variant WHERE hotel_id = ?", (hotel_id,))
    for code in wanted:
        conn.execute(
            "INSERT INTO hotel_variant (hotel_id, variant_code) VALUES (?, ?) "
            "ON CONFLICT DO NOTHING",
            (hotel_id, code),
        )


# ------------------------------------------------------ what the hotel offers
# The hotel posts its own rooms, the rate it must receive, the words that go
# with them and its own photographs. It never types the guest price: that is
# the posted rate with our commission added on top, worked out here once, so the
# website and the statement can never disagree about what the guest paid.


def client_price(net_minor: int, pct: float) -> tuple[int, int]:
    """(guest price, commission inside it) in minor units.

    The hotel's posted rate is what it must receive, so the commission sits on
    top of it rather than being carved out of a price set elsewhere.
    """
    net_minor = max(0, int(net_minor))
    pct = min(max(float(pct or 0), 0.0), 0.9)
    if not pct:
        return net_minor, 0
    guest = int(math.ceil(net_minor / (1.0 - pct)))
    return guest, guest - net_minor


def with_client_price(row, pct: float | None = None) -> dict[str, Any]:
    """An offer row plus the guest price and the commission inside it."""
    offer = dict(row)
    rate = float(offer.get("commission_pct") if pct is None else pct) or 0.0
    guest, commission = client_price(int(offer["net_minor"]), rate)
    offer["client_minor"] = guest
    offer["commission_minor"] = commission
    offer["commission_pct"] = rate
    return offer


def offers(conn, hotel_id, only_visible: bool = False) -> list[dict[str, Any]]:
    """This hotel's offers, with the guest price already worked out."""
    clause = " AND o.is_active" if only_visible else ""
    rows = (
        conn.execute(
            f"""
            SELECT o.*, h.commission_pct,
                   (SELECT count(*) FROM hotel_photo p
                     WHERE p.hotel_id = o.hotel_id AND p.deleted_at IS NULL
                       AND (p.offer_id = o.id OR p.offer_id IS NULL)) AS photo_count
              FROM hotel_offer o
              JOIN hotel_partner h ON h.id = o.hotel_id
             WHERE o.hotel_id = ?{clause}
             ORDER BY o.sort_order, o.created_at
            """,
            (hotel_id,),
        ).fetchall()
        or []
    )
    return [with_client_price(row) for row in rows]


def offer(conn, hotel_id, offer_id) -> dict[str, Any] | None:
    """One offer, only if it belongs to this hotel."""
    try:
        key = str(uuidlib.UUID(str(offer_id)))
    except (ValueError, AttributeError, TypeError):
        return None
    row = conn.execute(
        """
        SELECT o.*, h.commission_pct
          FROM hotel_offer o
          JOIN hotel_partner h ON h.id = o.hotel_id
         WHERE o.id = ?::uuid AND o.hotel_id = ?
        """,
        (key, hotel_id),
    ).fetchone()
    return with_client_price(row) if row else None


def save_offer(
    conn,
    hotel_id,
    *,
    offer_id=None,
    title: str,
    room_type: str = "",
    description: str = "",
    includes: str = "",
    sleeps: int = 2,
    net_minor: int,
    currency: str = "KES",
    is_active: bool = True,
) -> dict[str, Any] | None:
    """Create or change one of this hotel's offers. Returns the saved row."""
    title = (title or "").strip()[:140]
    if not title:
        return None
    sleeps = min(max(int(sleeps or 2), 1), 12)
    currency = (currency or "KES").strip().upper()
    if currency not in ("KES", "USD"):
        currency = "KES"
    values = (
        title,
        (room_type or "").strip()[:120],
        (description or "").strip()[:4000],
        (includes or "").strip()[:2000],
        sleeps,
        max(1, int(net_minor)),
        currency,
        bool(is_active),
    )
    if offer_id:
        row = conn.execute(
            """
            UPDATE hotel_offer
               SET title = ?, room_type = ?, description = ?, includes = ?,
                   sleeps = ?, net_minor = ?, currency = ?, is_active = ?,
                   updated_at = now()
             WHERE id = ?::uuid AND hotel_id = ?
            RETURNING *
            """,
            (*values, str(offer_id), hotel_id),
        ).fetchone()
    else:
        row = conn.execute(
            """
            INSERT INTO hotel_offer
                (hotel_id, title, room_type, description, includes, sleeps,
                 net_minor, currency, is_active,
                 sort_order)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?,
                    (SELECT COALESCE(max(sort_order), 0) + 1 FROM hotel_offer
                      WHERE hotel_id = ?))
            RETURNING *
            """,
            (hotel_id, *values, hotel_id),
        ).fetchone()
    return dict(row) if row else None


def set_offer_visible(conn, hotel_id, offer_id, visible: bool) -> bool:
    """Show or hide an offer on the website. Nothing is deleted."""
    try:
        key = str(uuidlib.UUID(str(offer_id)))
    except (ValueError, AttributeError, TypeError):
        return False
    row = conn.execute(
        "UPDATE hotel_offer SET is_active = ?, updated_at = now() "
        " WHERE id = ?::uuid AND hotel_id = ? RETURNING id",
        (bool(visible), key, hotel_id),
    ).fetchone()
    return row is not None


def delete_offer(conn, hotel_id, offer_id) -> bool:
    """Remove an offer for good. Its photos stay as pictures of the hotel."""
    try:
        key = str(uuidlib.UUID(str(offer_id)))
    except (ValueError, AttributeError, TypeError):
        return False
    row = conn.execute(
        "DELETE FROM hotel_offer WHERE id = ?::uuid AND hotel_id = ? RETURNING id",
        (key, hotel_id),
    ).fetchone()
    return row is not None


def add_photo(conn, hotel_id, upload, *, offer_id=None, caption: str = "") -> dict[str, Any]:
    """Store one photo the hotel posted. Raises ``photos.PhotoError``."""
    key = None
    if offer_id:
        chosen = offer(conn, hotel_id, offer_id)
        key = chosen["id"] if chosen else None
    stored = photo_store.store(upload)
    caption = (caption or "").strip()[:200]
    try:
        row = conn.execute(
            """
            INSERT INTO hotel_photo
                (hotel_id, offer_id, storage_key, caption, alt_text, byte_size,
                 sort_order)
            VALUES (?, ?, ?, ?, ?, ?, (SELECT COALESCE(max(sort_order), 0) + 1
                                        FROM hotel_photo WHERE hotel_id = ?))
            RETURNING *
            """,
            (
                hotel_id,
                key,
                stored["storage_key"],
                caption,
                caption or "Photo from the hotel",
                stored["byte_size"],
                hotel_id,
            ),
        ).fetchone()
    except Exception:
        photo_store.discard(stored)
        raise
    return dict(row)


def photos(conn, hotel_id, offer_id=None) -> list[dict[str, Any]]:
    """This hotel's photos, newest first, with the offer each belongs to."""
    rows = (
        conn.execute(
            """
            SELECT p.*, o.title AS offer_title
              FROM hotel_photo p
              LEFT JOIN hotel_offer o ON o.id = p.offer_id
             WHERE p.hotel_id = ? AND p.deleted_at IS NULL
             ORDER BY p.sort_order, p.created_at
            """,
            (hotel_id,),
        ).fetchall()
        or []
    )
    if offer_id:
        rows = [row for row in rows if str(row.get("offer_id")) == str(offer_id)]
    return rows


def delete_photo(conn, hotel_id, photo_id) -> str | None:
    """Take one of this hotel's photos off the site, and its file with it."""
    try:
        key = str(uuidlib.UUID(str(photo_id)))
    except (ValueError, AttributeError, TypeError):
        return None
    row = conn.execute(
        "UPDATE hotel_photo SET deleted_at = now() "
        " WHERE id = ?::uuid AND hotel_id = ? AND deleted_at IS NULL "
        "RETURNING storage_key",
        (key, hotel_id),
    ).fetchone()
    if row is None:
        return None
    photo_store.discard(
        {"path": os.path.join(photo_store.UPLOAD_DIR, os.path.basename(row["storage_key"]))}
    )
    return row["storage_key"]


def public_offers(conn) -> list[dict[str, Any]]:
    """Every offer on the website, priced for the guest.

    Only active offers from hotels that are open for business, each with the
    hotel's first photo. The price returned is what the guest sees: the hotel's
    own rate with our commission already inside it.
    """
    rows = (
        conn.execute(
            """
            SELECT o.*, h.name AS hotel_name, h.area AS hotel_area,
                   h.commission_pct,
                   (SELECT p.storage_key FROM hotel_photo p
                     WHERE p.hotel_id = o.hotel_id AND p.deleted_at IS NULL
                     ORDER BY p.sort_order, p.created_at
                     LIMIT 1) AS cover_key,
                   (SELECT count(*) FROM hotel_photo p
                     WHERE p.hotel_id = o.hotel_id AND p.deleted_at IS NULL
                   ) AS photo_count
              FROM hotel_offer o
              JOIN hotel_partner h ON h.id = o.hotel_id
             WHERE o.is_active AND h.status = 'active'
             ORDER BY h.name, o.sort_order, o.created_at
            """,
        ).fetchall()
        or []
    )
    return [with_client_price(row) for row in rows]


# ---------------------------------------------------------------------- invites
def invite(conn, hotel_id) -> str | None:
    """Create or refresh the hotel's login and return the raw token.

    The token is returned once and never stored: only its hash is. If the hotel
    already has a login, a new invite resets the password — that is the
    "they lost the email" path, and it is why inviting twice is safe.
    """
    hotel = get(conn, hotel_id)
    if hotel is None:
        return None
    raw = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)
    user = conn.execute(
        "SELECT id FROM hotel_user WHERE hotel_id = ? ORDER BY created_at LIMIT 1",
        (hotel_id,),
    ).fetchone()
    if user is None:
        conn.execute(
            """
            INSERT INTO hotel_user
                (hotel_id, email, full_name, invite_hash, invite_expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                hotel_id,
                hotel["contact_email"],
                hotel["contact_name"] or hotel["name"],
                _hash_token(raw),
                expires,
            ),
        )
    else:
        conn.execute(
            """
            UPDATE hotel_user
               SET email = ?, full_name = ?, invite_hash = ?, invite_expires_at = ?,
                   password_hash = NULL, is_active = true
             WHERE id = ?
            """,
            (
                hotel["contact_email"],
                hotel["contact_name"] or hotel["name"],
                _hash_token(raw),
                expires,
                user["id"],
            ),
        )
    conn.execute(
        "UPDATE hotel_partner SET status = 'invited', updated_at = now() "
        "WHERE id = ? AND status <> 'suspended'",
        (hotel_id,),
    )
    return raw


def by_invite(conn, raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    return conn.execute(
        """
        SELECT u.*, h.name AS hotel_name, h.status AS hotel_status
          FROM hotel_user u
          JOIN hotel_partner h ON h.id = u.hotel_id
         WHERE u.invite_hash = ?
           AND u.invite_expires_at > now()
        """,
        (_hash_token(raw),),
    ).fetchone()


def accept_invite(conn, raw: str, full_name: str, password: str) -> dict[str, Any] | None:
    user = by_invite(conn, raw)
    if user is None:
        return None
    conn.execute(
        """
        UPDATE hotel_user
           SET password_hash = ?, full_name = ?, invite_hash = NULL,
               invite_expires_at = NULL, is_active = true
         WHERE id = ?
        """,
        (generate_password_hash(password), (full_name or user["full_name"]).strip(), user["id"]),
    )
    conn.execute(
        "UPDATE hotel_partner SET status = 'active', updated_at = now() "
        "WHERE id = ? AND status = 'invited'",
        (user["hotel_id"],),
    )
    return by_id(conn, user["id"])


def by_id(conn, user_id) -> dict[str, Any] | None:
    return conn.execute(
        """
        SELECT u.*, h.name AS hotel_name, h.status AS hotel_status,
               h.commission_pct, h.tier
          FROM hotel_user u
          JOIN hotel_partner h ON h.id = u.hotel_id
         WHERE u.id = ?
        """,
        (user_id,),
    ).fetchone()


# ----------------------------------------------------------------------- sign-in
def lock_minutes(conn, email: str) -> int:
    row = conn.execute(
        "SELECT failures, last_failed_at FROM hotel_login_attempt WHERE email = ?",
        (tidy_email(email),),
    ).fetchone()
    if not row or int(row["failures"]) < MAX_FAILURES:
        return 0
    elapsed = datetime.now(timezone.utc) - row["last_failed_at"]
    left = FAILURE_LOCK_MINUTES - elapsed.total_seconds() / 60
    return max(0, int(left) + (0 if left == int(left) else 1))


def note_failure(conn, email: str) -> int:
    row = conn.execute(
        """
        INSERT INTO hotel_login_attempt (email, failures, last_failed_at)
        VALUES (?, 1, now())
        ON CONFLICT (email) DO UPDATE
           SET failures = CASE
                    WHEN hotel_login_attempt.last_failed_at < now() - interval '15 minutes'
                    THEN 1 ELSE hotel_login_attempt.failures + 1 END,
               last_failed_at = now()
        RETURNING failures
        """,
        (tidy_email(email),),
    ).fetchone()
    return MAX_FAILURES - int(row["failures"])


def forget_failures(conn, email: str) -> None:
    conn.execute("DELETE FROM hotel_login_attempt WHERE email = ?", (tidy_email(email),))


def authenticate(conn, email: str, password: str) -> dict[str, Any] | None:
    email = tidy_email(email)
    user = conn.execute(
        """
        SELECT u.*, h.name AS hotel_name, h.status AS hotel_status,
               h.commission_pct, h.tier
          FROM hotel_user u
          JOIN hotel_partner h ON h.id = u.hotel_id
         WHERE u.email = ?
        """,
        (email,),
    ).fetchone()
    if user is None or not user["password_hash"]:
        return None
    if not check_password_hash(user["password_hash"], password or ""):
        return None
    if not user["is_active"] or user["hotel_status"] == "suspended":
        return user
    conn.execute("UPDATE hotel_user SET last_login_at = now() WHERE id = ?", (user["id"],))
    return user


# ------------------------------------------------------------------------- stays
def record_booking(
    conn,
    *,
    reference: str,
    variant_code: str | None,
    engine_quote: dict[str, Any] | None,
    check_in: str | date | None = None,
    check_out: str | date | None = None,
    guest_name: str = "",
    guest_phone: str = "",
) -> bool:
    """Write the commission row for a booking, if its trip belongs to a hotel.

    Called once, when the booking is taken. Returns True when a row was written.
    Never raises for a missing hotel: most trips are not hotel trips.
    """
    if not variant_code or not engine_quote:
        return False
    hotel = conn.execute(
        "SELECT h.* FROM hotel_variant v JOIN hotel_partner h ON h.id = v.hotel_id "
        "WHERE v.variant_code = ? AND h.status <> 'suspended' LIMIT 1",
        (variant_code,),
    ).fetchone()
    if hotel is None:
        return False
    # A cancelled booking is not a stay. This matters when an old booking is
    # priced in later: its row may already have been voided, and nothing should
    # bring it back to life just because the trip was linked to a hotel after.
    state = conn.execute(
        "SELECT pipeline_status FROM booking WHERE reference = ?", (reference,)
    ).fetchone()
    if state and state["pipeline_status"] == "cancelled":
        return False

    def line_minor(line) -> int:
        """One line's money in minor units.

        The engine returns ``{"amount": 12345, "currency": "KES"}`` in minor
        units, while the snapshot the site stores is the template view, where
        the amount is already shillings as a float. Both shapes turn up here:
        one when a booking is taken, the other when an old booking is priced in.
        """
        amount = line.get("amount")
        if isinstance(amount, dict):
            return int(amount.get("amount") or 0)
        if amount is None:
            return 0
        return int(round(float(amount) * 100))

    lines = engine_quote.get("lines") or []
    gross = sum(
        line_minor(line)
        for line in lines
        if str(line.get("type", "")).upper() == "ACCOMMODATION"
    )
    if gross <= 0:
        return False
    currency = engine_quote.get("currency") or "KES"

    def as_date(value):
        if value in (None, ""):
            return None
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            return None

    commission, net = commission_of(gross, hotel["commission_pct"])
    conn.execute(
        """
        INSERT INTO hotel_stay
            (hotel_id, booking_id, reference, guest_name, guest_phone,
             check_in, check_out, gross_minor, currency, commission_pct,
             commission_minor, net_minor)
        VALUES (?, (SELECT id FROM booking WHERE reference = ?), ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (hotel_id, reference) DO NOTHING
        """,
        (
            hotel["id"], reference, reference, guest_name, guest_phone,
            as_date(check_in), as_date(check_out), gross, currency,
            hotel["commission_pct"], commission, net,
        ),
    )
    return True


def backfill(conn, hotel_id) -> int:
    """Price stays for bookings taken before the hotel was linked to the trip.

    Reads each booking's stored quote snapshot, so the accommodation line is
    the one the guest was actually quoted. Existing rows are left alone.
    """
    codes = variants(conn, hotel_id)
    if not codes:
        return 0
    written = 0
    for code in codes:
        rows = (
            conn.execute(
                """
                SELECT b.reference, b.quote_snapshot, b.check_in, b.check_out,
                       b.contact_name, b.contact_phone
                  FROM booking b
                  JOIN package_variant pv ON pv.id = b.package_variant_id
                 WHERE pv.code = ?
                   AND b.quote_snapshot IS NOT NULL
                """,
                (code,),
            ).fetchall()
            or []
        )
        for row in rows:
            if record_booking(
                conn,
                reference=row["reference"],
                variant_code=code,
                engine_quote=row["quote_snapshot"],
                check_in=row["check_in"],
                check_out=row["check_out"],
                guest_name=row["contact_name"] or "",
                guest_phone=row["contact_phone"] or "",
            ):
                written += 1
    return written


def stays(conn, hotel_id, limit: int = 100) -> list[dict[str, Any]]:
    return (
        conn.execute(
            """
            SELECT * FROM hotel_stay
             WHERE hotel_id = ?
             ORDER BY check_in DESC NULLS LAST, created_at DESC
             LIMIT ?
            """,
            (hotel_id, limit),
        ).fetchall()
        or []
    )


# --------------------------------------------------------- cancelled bookings
# A stay is money we owe the hotel, so it has to follow the booking. When a
# booking is cancelled or refunded the stay is voided rather than deleted: the
# statement must still be able to show that the booking existed and was not paid.
# A row already marked paid is never voided here — the money has gone out, and
# that is the team's problem to recover, not something a status change should
# pretend away.


def void_for_booking(conn, reference: str, reason: str = "cancelled") -> dict[str, int]:
    """Void every unpaid stay for one booking. Returns counts for the notice."""
    rows = (
        conn.execute(
            """
            UPDATE hotel_stay
               SET status = 'void', voided_at = now(), void_reason = ?
             WHERE reference = ? AND status = 'due'
            RETURNING id
            """,
            ((reason or "cancelled")[:60], (reference or "").strip()),
        ).fetchall()
        or []
    )
    paid = conn.execute(
        "SELECT count(*) AS n FROM hotel_stay WHERE reference = ? AND status = 'paid'",
        ((reference or "").strip(),),
    ).fetchone()
    return {"voided": len(rows), "kept_paid": int(paid["n"]) if paid else 0}


def restore_for_booking(conn, reference: str) -> int:
    """Undo an automatic cancellation void, when the booking is reinstated."""
    rows = (
        conn.execute(
            """
            UPDATE hotel_stay
               SET status = 'due', voided_at = NULL, void_reason = ''
             WHERE reference = ? AND status = 'void'
               AND void_reason IN ('cancelled', 'no-response')
            RETURNING id
            """,
            ((reference or "").strip(),),
        ).fetchall()
        or []
    )
    return len(rows)


def stay(conn, hotel_id, stay_id) -> dict[str, Any] | None:
    """One stay, only if it belongs to this hotel."""
    try:
        key = str(uuidlib.UUID(str(stay_id)))
    except (ValueError, AttributeError, TypeError):
        return None
    return conn.execute(
        "SELECT * FROM hotel_stay WHERE id = ?::uuid AND hotel_id = ?",
        (key, hotel_id),
    ).fetchone()


def set_stay_status(conn, hotel_id, stay_id, status: str, reason: str = "") -> dict[str, Any] | None:
    """Void or reinstate one stay by hand, for a refund agreed outside a booking.

    ``{"changed": False, "blocked": True}`` means the money was already paid out,
    so the row is left exactly as it was.
    """
    row = stay(conn, hotel_id, stay_id)
    if row is None:
        return None
    if status == "void":
        if row["status"] == "paid":
            return {"changed": False, "blocked": True}
        if row["status"] == "void":
            return {"changed": False, "blocked": False}
        conn.execute(
            """
            UPDATE hotel_stay
               SET status = 'void', voided_at = now(), void_reason = ?
             WHERE id = ?::uuid AND hotel_id = ? AND status = 'due'
            """,
            ((reason or "cancelled or refunded")[:60], row["id"], hotel_id),
        )
        return {"changed": True, "blocked": False}
    if status == "due":
        if row["status"] != "void":
            return {"changed": False, "blocked": False}
        conn.execute(
            """
            UPDATE hotel_stay
               SET status = 'due', voided_at = NULL, void_reason = ''
             WHERE id = ?::uuid AND hotel_id = ? AND status = 'void'
            """,
            (row["id"], hotel_id),
        )
        return {"changed": True, "blocked": False}
    return None


def arrivals(conn, hotel_id, days: int = 14) -> list[dict[str, Any]]:
    """Guests checking in from today to ``days`` ahead — what a hotel needs."""
    return (
        conn.execute(
            """
            SELECT * FROM hotel_stay
             WHERE hotel_id = ?
               AND status <> 'void'
               AND check_in BETWEEN current_date AND current_date + ?::int
             ORDER BY check_in, guest_name
            """,
            (hotel_id, days),
        ).fetchall()
        or []
    )


# ------------------------------------------------------------------- statements
def statement_weeks(conn, hotel_id, limit: int = 26) -> list[dict[str, Any]]:
    """Completed stays grouped by the Monday of their check-out week."""
    return (
        conn.execute(
            """
            SELECT date_trunc('week', COALESCE(check_out, check_in, created_at::date))::date
                       AS week_start,
                   count(*) FILTER (WHERE status <> 'void') AS stays,
                   count(*) FILTER (WHERE status = 'due') AS due,
                   sum(gross_minor) FILTER (WHERE status <> 'void') AS gross_minor,
                   sum(commission_minor) FILTER (WHERE status <> 'void') AS commission_minor,
                   sum(net_minor) FILTER (WHERE status <> 'void') AS net_minor,
                   min(currency) AS currency
              FROM hotel_stay
             WHERE hotel_id = ?
             GROUP BY 1
             ORDER BY 1 DESC
             LIMIT ?
            """,
            (hotel_id, limit),
        ).fetchall()
        or []
    )


def statement(conn, hotel_id, week_start) -> list[dict[str, Any]]:
    return (
        conn.execute(
            """
            SELECT * FROM hotel_stay
             WHERE hotel_id = ?
               AND date_trunc('week', COALESCE(check_out, check_in, created_at::date))::date = ?
             ORDER BY check_in NULLS LAST, reference
            """,
            (hotel_id, week_start),
        ).fetchall()
        or []
    )


def mark_paid(conn, hotel_id, week_start, payout_reference: str) -> int:
    """Mark a week's due stays as paid. Returns how many rows changed."""
    rows = conn.execute(
        """
        UPDATE hotel_stay
           SET status = 'paid', paid_at = now(), payout_reference = ?
         WHERE hotel_id = ?
           AND status = 'due'
           AND date_trunc('week', COALESCE(check_out, check_in, created_at::date))::date = ?
        RETURNING id
        """,
        ((payout_reference or "").strip(), hotel_id, week_start),
    ).fetchall()
    return len(rows or [])


def totals_for(conn, hotel_id) -> dict[str, Any]:
    return conn.execute(
        """
        SELECT
          count(*) FILTER (WHERE status = 'due') AS due_stays,
          COALESCE(sum(commission_minor) FILTER (WHERE status <> 'void'), 0) AS commission_minor,
          COALESCE(sum(net_minor) FILTER (WHERE status = 'due'), 0) AS due_net_minor,
          COALESCE(sum(gross_minor) FILTER (WHERE status <> 'void'), 0) AS gross_minor,
          min(currency) AS currency
          FROM hotel_stay WHERE hotel_id = ?
        """,
        (hotel_id,),
    ).fetchone()


def money(value) -> float:
    return _money(value)


def week_label(week_start) -> str:
    if isinstance(week_start, str):
        week_start = date.fromisoformat(week_start[:10])
    end = week_start + timedelta(days=6)
    return f"{week_start.strftime('%d %b')} – {end.strftime('%d %b %Y')}"
