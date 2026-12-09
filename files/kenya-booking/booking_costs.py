"""What we owe an operator for one booking: a flight, a train seat, a transfer.

Hotels have their own ledger — a stay is a room, nights and a nightly rate. A
flight or a seat on the SGR is simpler: one date, a party size, what was charged
and what the operator must receive. This keeps that in the same shape as a stay
so the invoice that goes to a hotel can go to an airline, a booking desk or a
transfer driver too.
"""

from __future__ import annotations

SERVICES = (
    ("flight", "Flight"),
    ("sgr", "SGR seat"),
    ("transport", "Transfer or vehicle"),
    ("activity", "Activity or excursion"),
    ("other", "Other"),
)
SERVICE_LABELS = dict(SERVICES)

FIELDS = (
    "id::text AS id",
    "reference",
    "supplier_id::text AS supplier_id",
    "service",
    "travel_on",
    "description",
    "guests",
    "currency",
    "gross_minor",
    "commission_pct",
    "commission_minor",
    "net_minor",
    "status",
    "void_reason",
    "paid_at",
    "payout_reference",
    "created_at",
)
_SELECT = "SELECT " + ", ".join(FIELDS) + " FROM booking_cost"

_INVOICED = (
    "SELECT c.*, s.name AS supplier_name, s.email AS supplier_email, "
    "i.id::text AS invoice_id, i.number AS invoice_number, "
    "i.emailed_at, i.email_error "
    "FROM booking_cost c "
    "LEFT JOIN supplier s ON s.id = c.supplier_id "
    "LEFT JOIN supplier_invoice i ON i.cost_id = c.id "
)


def money(minor, currency: str = "KES") -> str:
    amount = (minor or 0) / 100
    if abs(amount - round(amount)) < 0.005:
        return f"{currency} {round(amount):,}"
    return f"{currency} {amount:,.2f}"


def _shillings_to_minor(value) -> int:
    text = "".join(ch for ch in str(value or "") if ch.isdigit() or ch == ".")
    if not text:
        return 0
    try:
        return int(round(float(text) * 100))
    except ValueError:
        return 0


def _percent(value) -> float:
    """A typed "12" is stored as 0.12, the way the rest of the site does it."""
    text = "".join(ch for ch in str(value or "") if ch.isdigit() or ch == ".")
    if not text:
        return 0.0
    try:
        return max(0.0, min(float(text), 60.0)) / 100
    except ValueError:
        return 0.0


def create(
    db,
    reference: str,
    supplier_id: str,
    service: str,
    travel_on=None,
    description: str = "",
    guests=None,
    gross=None,
    commission=None,
) -> dict | None:
    """Record what a booking owes one operator. Returns the row, or None."""
    if service not in SERVICE_LABELS or not supplier_id:
        return None
    gross_minor = _shillings_to_minor(gross)
    pct = _percent(commission)
    commission_minor = int(round(gross_minor * pct))
    net_minor = gross_minor - commission_minor
    try:
        guest_count = max(0, int(guests)) if str(guests or "").strip() else None
    except ValueError:
        guest_count = None
    row = db.execute(
        """
        INSERT INTO booking_cost (booking_id, reference, supplier_id, service,
            travel_on, description, guests, gross_minor, commission_pct,
            commission_minor, net_minor)
        VALUES ((SELECT id FROM booking WHERE reference = ?), ?, ?::uuid, ?, ?, ?, ?,
            ?, ?, ?, ?)
        RETURNING id::text AS id
        """,
        (
            reference,
            reference,
            supplier_id,
            service,
            travel_on,
            " ".join((description or "").split()),
            guest_count,
            gross_minor,
            pct,
            commission_minor,
            net_minor,
        ),
    ).fetchone()
    db.commit()
    return get(db, row["id"])


def get(db, cost_id: str):
    return db.execute(_SELECT + " WHERE id = ?::uuid", (cost_id,)).fetchone()


def for_booking(db, reference: str) -> list[dict]:
    """Every operator cost on a booking, with its invoice if one was issued."""
    return (
        db.execute(
            _INVOICED + "WHERE c.reference = ? ORDER BY c.travel_on NULLS LAST, c.created_at",
            (reference,),
        ).fetchall()
        or []
    )


def hotel_stays(db, reference: str) -> list[dict]:
    """The hotel stays on one booking, with the hotel and any invoice.

    A stay is owed to a hotel, not to a flight desk, but the booking owes it all
    the same. Reading it here lets the "what we owe" page show one booking's
    whole cost instead of only the operator lines on it.
    """
    return (
        db.execute(
            """
            SELECT s.id::text AS stay_id, s.hotel_id::text AS hotel_id, s.reference,
                   s.check_in, s.check_out, s.gross_minor, s.currency,
                   s.commission_pct, s.commission_minor, s.net_minor, s.status,
                   h.name AS hotel_name, h.contact_email AS hotel_email,
                   i.id::text AS invoice_id, i.number AS invoice_number,
                   i.emailed_at, i.email_error
              FROM hotel_stay s
              JOIN hotel_partner h ON h.id = s.hotel_id
              LEFT JOIN supplier_invoice i ON i.stay_id = s.id
             WHERE s.reference = ?
             ORDER BY s.check_in NULLS LAST, s.created_at
            """,
            (reference,),
        ).fetchall()
        or []
    )


def stays_total(stays) -> dict:
    """What the unpaid hotel stays add up to, in the same shape as totals()."""
    live = [row for row in stays if row["status"] == "due"]
    return {
        "count": len(live),
        "gross": sum(row["gross_minor"] or 0 for row in live),
        "commission": sum(row["commission_minor"] or 0 for row in live),
        "net": sum(row["net_minor"] or 0 for row in live),
        "currency": (live[0]["currency"] if live else "KES"),
        "nights": sum(
            max((row["check_out"] - row["check_in"]).days, 1)
            for row in live
            if row["check_in"] and row["check_out"]
        ),
    }


def combined_total(cost_totals, stay_totals):
    """Both ledgers in one figure, or None when they are in different money."""
    if not cost_totals["count"] or not stay_totals["count"]:
        return None
    if cost_totals["currency"] != stay_totals["currency"]:
        return None
    return {
        "count": cost_totals["count"] + stay_totals["count"],
        "gross": cost_totals["gross"] + stay_totals["gross"],
        "net": cost_totals["net"] + stay_totals["net"],
        "currency": cost_totals["currency"],
    }


def due(db, limit: int = 50) -> list[dict]:
    return (
        db.execute(
            _INVOICED + "WHERE c.status = 'due' ORDER BY c.travel_on NULLS LAST LIMIT ?",
            (limit,),
        ).fetchall()
        or []
    )


def set_status(db, cost_id: str, status: str, reason: str = "") -> None:
    if status not in ("due", "paid", "void"):
        return
    db.execute(
        "UPDATE booking_cost SET status = ?, void_reason = ?, "
        "paid_at = CASE WHEN ? = 'paid' THEN now() ELSE paid_at END "
        "WHERE id = ?::uuid",
        (status, reason[:200], status, cost_id),
    )
    db.commit()


def void_for_booking(db, reference: str, reason: str = "cancelled") -> int:
    """A cancelled trip is not owed to anyone: its costs drop out of the ledger."""
    rows = db.execute(
        "UPDATE booking_cost SET status = 'void', void_reason = ? "
        "WHERE reference = ? AND status = 'due'",
        (reason[:200], reference),
    )
    db.commit()
    return rows.rowcount or 0


def restore_for_booking(db, reference: str) -> int:
    rows = db.execute(
        "UPDATE booking_cost SET status = 'due', void_reason = '' "
        "WHERE reference = ? AND status = 'void' AND void_reason = 'cancelled'",
        (reference,),
    )
    db.commit()
    return rows.rowcount or 0


def totals(rows) -> dict:
    """What is actually owed across a booking's costs, in the currency shown."""
    live = [row for row in rows if row["status"] == "due"]
    return {
        "count": len(live),
        "gross": sum(row["gross_minor"] or 0 for row in live),
        "commission": sum(row["commission_minor"] or 0 for row in live),
        "net": sum(row["net_minor"] or 0 for row in live),
        "currency": (live[0]["currency"] if live else "KES"),
    }


def label(row) -> str:
    """One line for a list: "Flight · 8 Dec 2026 · 2 guests"."""
    parts = [SERVICE_LABELS.get(row["service"], row["service"].title())]
    if row["travel_on"]:
        parts.append(row["travel_on"].strftime("%-d %b %Y"))
    if row["guests"]:
        parts.append(f"{row['guests']} guest{'s' if row['guests'] != 1 else ''}")
    return " · ".join(parts)
