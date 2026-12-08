"""The invoice we send a supplier for one booking.

What we owe them for a stay: the accommodation charge the guest paid, our
commission on it, and the net that reaches them. The figures come from the stay
the office recorded when the booking was priced, and are frozen into the
invoice the moment it is issued — a later rate change must not rewrite a
document a supplier has already been sent.
"""

from __future__ import annotations

import re
from datetime import date

import agreement_docs
import agreement_pdf

SCHEMA = """
CREATE TABLE IF NOT EXISTS supplier_invoice (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    number           text NOT NULL UNIQUE,
    hotel_id         uuid REFERENCES hotel_partner(id) ON DELETE CASCADE,
    stay_id          uuid UNIQUE REFERENCES hotel_stay(id) ON DELETE SET NULL,
    supplier_name    text NOT NULL DEFAULT '',
    supplier_email   text NOT NULL DEFAULT '',
    supplier_place   text NOT NULL DEFAULT '',
    booking_reference text NOT NULL DEFAULT '',
    issued_on        date NOT NULL DEFAULT current_date,
    check_in         date,
    check_out        date,
    guests           integer,
    description      text NOT NULL DEFAULT '',
    currency         text NOT NULL DEFAULT 'KES',
    gross_minor      bigint NOT NULL DEFAULT 0,
    commission_pct   numeric(6,4) NOT NULL DEFAULT 0,
    commission_minor bigint NOT NULL DEFAULT 0,
    net_minor        bigint NOT NULL DEFAULT 0,
    emailed_at       timestamptz,
    email_error      text NOT NULL DEFAULT '',
    created_at       timestamptz NOT NULL DEFAULT now()
)
"""

FIELDS = (
    "id::text AS id", "number", "stay_id::text AS stay_id",
    "cost_id::text AS cost_id",
    "supplier_name", "supplier_email", "supplier_place",
    "booking_reference", "issued_on", "check_in", "check_out", "guests",
    "description", "currency", "gross_minor", "commission_pct",
    "commission_minor", "net_minor", "emailed_at", "email_error",
)
_SELECT = "SELECT " + ", ".join(FIELDS) + " FROM supplier_invoice"


def ensure_schema(db) -> None:
    db.execute(SCHEMA)
    db.commit()


# ------------------------------------------------------------------- figures


def money(minor, currency: str = "KES") -> str:
    """24 000 000 minor units read as "KES 240,000"."""
    amount = (minor or 0) / 100
    if abs(amount - round(amount)) < 0.005:
        return f"{currency} {round(amount):,}"
    return f"{currency} {amount:,.2f}"


def nights(stay) -> int:
    if not stay["check_in"] or not stay["check_out"]:
        return 0
    return max((stay["check_out"] - stay["check_in"]).days, 0)


def pretty_day(day) -> str:
    return day.strftime("%-d %B %Y") if day else ""


def short_day(day) -> str:
    return day.strftime("%-d %b %Y") if day else ""


def stay_period(stay) -> str:
    """A stay reads as a range; a flight or a transfer is one day."""
    if stay["check_in"] and not stay["check_out"]:
        return short_day(stay["check_in"])
    if not stay["check_in"] or not stay["check_out"]:
        return "Dates to be confirmed"
    return f"{short_day(stay['check_in'])} to {short_day(stay['check_out'])}"


def next_number(db, today: date | None = None) -> str:
    today = today or date.today()
    prefix = f"XP-INV-{today.year}-"
    row = db.execute(
        "SELECT count(*) AS n FROM supplier_invoice WHERE number LIKE ?",
        (prefix + "%",),
    ).fetchone()
    return f"{prefix}{(row['n'] or 0) + 1:04d}"


def for_stay(db, stay_id: str):
    return db.execute(_SELECT + " WHERE stay_id = ?::uuid", (stay_id,)).fetchone()


def by_id(db, invoice_id: str):
    return db.execute(_SELECT + " WHERE id = ?::uuid", (invoice_id,)).fetchone()


def for_hotel(db, hotel_id: str) -> dict:
    """Every invoice this hotel has been sent, keyed by the stay it covers."""
    rows = db.execute(_SELECT + " WHERE hotel_id = ?::uuid", (hotel_id,)).fetchall()
    return {row["stay_id"]: row for row in rows if row["stay_id"]}


def issue(db, stay, hotel) -> dict:
    """Freeze one stay into an invoice, or hand back the one already issued."""
    existing = for_stay(db, str(stay["id"]))
    if existing is not None:
        return existing

    booking = None
    if stay["booking_id"]:
        booking = db.execute(
            "SELECT adults, children FROM booking WHERE id = ?",
            (stay["booking_id"],),
        ).fetchone()

    guests = None
    if booking is not None:
        guests = (booking["adults"] or 0) + (booking["children"] or 0) or None
    label = f"{nights(stay)} night" + ("" if nights(stay) == 1 else "s")
    description = f"Accommodation, {label}"

    row = db.execute(
        """
        INSERT INTO supplier_invoice (
            number, hotel_id, stay_id, supplier_name, supplier_email,
            supplier_place, booking_reference, issued_on, check_in, check_out,
            guests, description, currency, gross_minor, commission_pct,
            commission_minor, net_minor
        ) VALUES (?, ?::uuid, ?::uuid, ?, ?, ?, ?, CURRENT_DATE, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        RETURNING id::text AS id
        """,
        (
            next_number(db),
            str(stay["hotel_id"]),
            str(stay["id"]),
            hotel.get("name") or "",
            str(hotel.get("contact_email") or ""),
            hotel.get("area") or "",
            stay["reference"] or "",
            stay["check_in"],
            stay["check_out"],
            guests,
            description,
            stay["currency"] or "KES",
            stay["gross_minor"] or 0,
            stay["commission_pct"] or 0,
            stay["commission_minor"] or 0,
            stay["net_minor"] or 0,
        ),
    ).fetchone()
    db.commit()
    return by_id(db, row["id"])


def for_cost(db, cost_id: str):
    return db.execute(_SELECT + " WHERE cost_id = ?::uuid", (cost_id,)).fetchone()


def issue_for_cost(db, cost, supplier) -> dict:
    """Freeze one operator cost into an invoice, or hand back the one issued."""
    existing = for_cost(db, str(cost["id"]))
    if existing is not None:
        return existing

    row = db.execute(
        """
        INSERT INTO supplier_invoice (
            number, cost_id, supplier_name, supplier_email, supplier_place,
            booking_reference, issued_on, check_in, check_out, guests,
            description, currency, gross_minor, commission_pct,
            commission_minor, net_minor
        ) VALUES (?, ?::uuid, ?, ?, ?, ?, CURRENT_DATE, ?, NULL, ?, ?, ?, ?, ?, ?, ?)
        RETURNING id::text AS id
        """,
        (
            next_number(db),
            str(cost["id"]),
            (supplier or {}).get("name") or "",
            (supplier or {}).get("email") or "",
            (supplier or {}).get("area_label") or "",
            cost["reference"] or "",
            cost["travel_on"],
            cost["guests"],
            cost["description"] or "",
            cost["currency"] or "KES",
            cost["gross_minor"] or 0,
            cost["commission_pct"] or 0,
            cost["commission_minor"] or 0,
            cost["net_minor"] or 0,
        ),
    ).fetchone()
    db.commit()
    return by_id(db, row["id"])


def mark_sent(db, invoice_id: str, error: str = "") -> None:
    if error:
        db.execute(
            "UPDATE supplier_invoice SET email_error = ? WHERE id = ?::uuid",
            (error[:400], invoice_id),
        )
    else:
        db.execute(
            "UPDATE supplier_invoice SET emailed_at = now(), email_error = '' "
            "WHERE id = ?::uuid",
            (invoice_id,),
        )
    db.commit()


def missing_details(invoice) -> list[str]:
    """What has to be on file before an invoice is worth sending."""
    gaps = []
    if not invoice["supplier_name"]:
        gaps.append("the hotel's name")
    if not invoice["supplier_email"]:
        gaps.append("an email address for the hotel")
    if not invoice["gross_minor"]:
        gaps.append("the room charge")
    return gaps


# ---------------------------------------------------------------- the document


def title(invoice) -> str:
    """Hotels earn us commission; an airline or a driver is paid a net price."""
    if (invoice["commission_minor"] or 0) > 0:
        return f"Commission invoice {invoice['number']}"
    return f"Invoice {invoice['number']}"


def markdown(invoice) -> str:
    """The invoice as the words and figures that print on the page."""
    currency = invoice["currency"] or "KES"
    pct = float(invoice["commission_pct"] or 0) * 100
    pct_text = f"{pct:g}%"
    guests = invoice["guests"]
    guests_text = f"{guests} guest{'s' if guests != 1 else ''}" if guests else ""
    period = (
        f"{stay_period(invoice) if invoice['check_in'] else 'Dates to be confirmed'}"
    )
    lines = [
        f"**To:** {invoice['supplier_name']}"
        + (f", {invoice['supplier_place']}" if invoice["supplier_place"] else "")
        + (f" — {invoice['supplier_email']}" if invoice["supplier_email"] else ""),
        "",
        f"**Invoice no.:** {invoice['number']}",
        "",
        f"**Issued:** {pretty_day(invoice['issued_on'])}",
        "",
        f"**Booking:** {invoice['booking_reference']} · {period}"
        + (f" · {guests_text}" if guests_text else ""),
        "",
        f"**Invoice:** {invoice['description']}",
        "",
        "| What | Amount |",
        "| --- | --- |",
        f"| {'Charged to the guest' if invoice['cost_id'] else 'Accommodation charged to the guest'} | {money(invoice['gross_minor'], currency)} |",
    ]
    if (invoice["commission_minor"] or 0) > 0 or (invoice["commission_pct"] or 0) > 0:
        lines.append(
            f"| XpressTours commission at {pct_text} | "
            f"{money(invoice['commission_minor'], currency)} |"
        )
    covers = (
        "This invoice covers the flight, seat or journey above. We pay in the "
        "next weekly run after the travel date, against this invoice, and "
        "nothing is payable on a booking that is cancelled and refunded."
        if invoice["cost_id"]
        else "This invoice covers the stay above. We pay in the weekly run after "
        "the guest checks out, with the statement that matches it. Commission is "
        "taken after the M-Pesa or card processing fee, as the partner agreement "
        "sets out, and nothing is payable on a booking that is cancelled and "
        "refunded."
    )
    lines += [
        f"| **Net payable to you** | **{money(invoice['net_minor'], currency)}** |",
        "",
        covers,
        "",
        (
            "If anything above does not match your own record of the booking — "
            "the date, the rate, the number of guests — reply to this email "
            "before the payout run and we will correct it."
            if invoice["cost_id"]
            else "If anything above does not match your own record of the stay — "
            "the nights, the rate, the number of guests — reply to this email "
            "before the payout run and we will correct it."
        ),
        "",
        "XpressTours · Langata Carnivore, Nairobi · +254 793 847 917 · "
        "calitoshots@gmail.com",
    ]
    return "\n".join(lines)


def filename(invoice) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (invoice["supplier_name"] or "").lower()).strip("-")
    return f"xpresstours-invoice-{invoice['number'].lower()}-{slug or 'supplier'}.pdf"


def pdf(invoice) -> bytes:
    """One A4 page, branded, without the draft stamp an unissued document carries."""
    doc = {
        "title": title(invoice),
        "kind": "what XpressTours owes you for one booking",
        "markdown": markdown(invoice),
    }
    return agreement_pdf.pack_pdf(
        [{"doc": doc, "body": agreement_docs.body_html(doc)}],
        f"Invoice {invoice['number']}",
        stamp=False,
    )
