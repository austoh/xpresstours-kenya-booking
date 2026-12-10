"""Reading and writing the site's bookings in PostgreSQL ``booking``.

The website's forms and templates speak the language the SQLite table used:
``full_name``, ``travel_date``, ``total_kes``, ``pipeline status`` and so on.
The spec's ``booking`` table speaks its own: ``contact_name``, ``check_in``,
minor-unit money on one currency, ``status``. This module is the single place
that translation lives, so no route has to know both vocabularies.

Writes keep both sides honest:

* the spec's columns get the contact, the party, the money in minor units on
  the booking's own currency, the package variant and — the point of the move —
  ``quote_id``, pointing at the ``quote`` row the price came from;
* ``booking.status`` follows the team's pipeline (an enquiry is
  ``PENDING_PAYMENT`` until it is ``CONFIRMED`` or ``CANCELLED``), and
  ``paid_minor`` moves when a deposit or the balance is settled.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

try:
    from psycopg.types.json import Jsonb
except ImportError:  # pragma: no cover
    Jsonb = None

# The site's pipeline status -> the spec's booking status.
SPEC_STATUS = {
    "new": "PENDING_PAYMENT",
    "contacted": "PENDING_PAYMENT",
    "quoted": "PENDING_PAYMENT",
    "confirmed": "CONFIRMED",
    "no_response": "PENDING_PAYMENT",
    "cancelled": "CANCELLED",
}

# One SELECT, so a booking row looks the same in every template and helper.
SELECT = """
SELECT b.id::text AS id,
       b.reference,
       to_char(b.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS') AS created_at,
       to_char(b.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') AS created_key,
       b.service,
       b.package_slug,
       b.package_name,
       b.contact_name AS full_name,
       b.contact_email::text AS email,
       b.contact_phone AS phone,
       b.contact_country AS country,
       b.contact_channel,
       b.pickup_point,
       b.room_type,
       b.cabin,
       to_char(b.check_in, 'YYYY-MM-DD') AS travel_date,
       b.adults,
       b.children,
       CASE b.residency_tier WHEN 'RESIDENT' THEN 'resident' ELSE 'international' END
           AS residency,
       (b.total_kes_minor / 100)::int AS total_kes,
       (b.total_usd_minor / 100)::int AS total_usd,
       b.notes_customer AS notes,
       b.notes_internal AS team_notes,
       b.addons_requested,
       b.addons_note,
       b.pipeline_status AS status,
       b.notified,
       b.deposit_status,
       b.deposit_kes,
       b.mpesa_receipt,
       b.balance_status,
       b.balance_receipt,
       b.reminder_sent,
       to_char(b.last_contacted AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS')
           AS last_contacted,
       b.driver_user_id::text AS driver_user_id,
       b.ticketing_user_id::text AS ticketing_user_id,
       b.trip_departure_time,
       b.trip_meet_point,
       b.trip_next_stop,
       b.trip_program,
       b.accommodation_note,
       to_char(b.driver_briefed_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI')
           AS driver_briefed_at,
       to_char(b.ticketing_briefed_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI')
           AS ticketing_briefed_at,
       q.reference AS quote_reference,
       q.currency AS quote_currency,
       b.quote_snapshot::text AS quote_json,
       b.fx_rate_id::text AS fx_rate_id,
       b.fx_rate::text AS fx_rate,
       b.fx_rate_source,
       to_char(b.fx_rate_fetched_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS')
           AS fx_rate_fetched_at
  FROM booking b
  LEFT JOIN quote q ON q.id = b.quote_id
"""

_INSERT = """
INSERT INTO booking (
    reference, status, pipeline_status, quote_id, customer_id,
    package_variant_id, package_slug,
    package_name, service, residency_tier, currency, check_in, check_out,
    adults, children, total_minor, total_kes_minor, total_usd_minor, deposit_minor,
    contact_name, contact_email, contact_phone, contact_country, contact_channel,
    pickup_point, room_type, cabin, notes_customer, quote_snapshot,
    fx_rate_id, fx_rate, fx_rate_source, fx_rate_fetched_at, source, created_at
) VALUES (
    %s, %s::booking_status, %s, %s::uuid, %s::uuid,
    (SELECT id FROM package_variant WHERE code = %s),
    %s, %s, %s, %s::residency_tier, %s, %s, %s,
    %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s,
    %s::uuid, %s, %s, %s, 'WEB', %s
)
RETURNING id::text AS id
"""

_UPDATE_FIELDS = {
    "deposit_kes": "deposit_kes",
    "notified": "notified",
    "reminder_sent": "reminder_sent",
    "deposit_status": "deposit_status",
    "mpesa_receipt": "mpesa_receipt",
    "team_notes": "notes_internal",
    "addons_requested": "addons_requested",
    "addons_note": "addons_note",
    "balance_status": "balance_status",
    "balance_receipt": "balance_receipt",
    "fx_rate_id": "fx_rate_id",
    "fx_rate": "fx_rate",
    "fx_rate_source": "fx_rate_source",
    "fx_rate_fetched_at": "fx_rate_fetched_at",
    "last_contacted": "last_contacted",
}


def create(
    conn,
    values: dict[str, Any],
    *,
    reference: str,
    quote_id: str | None = None,
    customer_id: str | None = None,
    engine_quote: dict[str, Any] | None = None,
    fx_snapshot: dict[str, Any] | None = None,
    variant_code: str | None = None,
    nights: int | None = None,
    deposit_rate: float = 0.30,
    created_at: datetime | None = None,
) -> str:
    """Store one enquiry. Returns the new booking's id."""
    international = values["residency"] == "international"
    currency = (engine_quote or {}).get("currency") or ("USD" if international else "KES")
    published = values["total_usd"] if currency == "USD" else values["total_kes"]
    total_minor = int(round((published or 0) * 100))
    deposit_minor = int(round(total_minor * deposit_rate))

    travel = date.fromisoformat(values["travel_date"]) if values["travel_date"] else None
    check_out = travel + timedelta(days=int(nights)) if travel and nights else None

    snapshot = Jsonb(engine_quote) if engine_quote and Jsonb else None
    fx = fx_snapshot or {}
    moment = created_at or datetime.now(timezone.utc)

    row = conn.execute(
        _INSERT,
        (
            reference,
            SPEC_STATUS["new"],
            "new",
            quote_id,
            customer_id,
            variant_code,
            values["package_slug"] or None,
            values["package_name"],
            values["service"],
            "NON_RESIDENT" if international else "RESIDENT",
            currency,
            travel,
            check_out,
            values["adults"],
            values["children"],
            total_minor,
            int(round((values["total_kes"] or 0) * 100)),
            int(round((values["total_usd"] or 0) * 100)),
            deposit_minor,
            values["full_name"],
            values["email"],
            values["phone"],
            values["country"] or None,
            values.get("contact_channel") or "",
            values["pickup_point"] or None,
            values["room_type"] or None,
            values.get("cabin") or "",
            values["notes"] or None,
            snapshot,
            fx.get("id"),
            str(fx["rate"]) if fx.get("rate") is not None else None,
            fx.get("source"),
            fx.get("fetched_at"),
            moment,
        ),
    ).fetchone()
    return row["id"]


def find(conn, reference: str) -> dict[str, Any] | None:
    return conn.execute(SELECT + " WHERE b.reference = %s", (reference,)).fetchone()


def search(
    conn,
    *,
    status: str = "",
    query: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    clauses, params = [], []
    if status:
        clauses.append("b.pipeline_status = %s")
        params.append(status)
    if query:
        like = f"%{query}%"
        clauses.append(
            "(b.contact_name ILIKE %s OR b.contact_email::text ILIKE %s "
            "OR b.reference ILIKE %s OR b.package_name ILIKE %s)"
        )
        params.extend([like, like, like, like])
    if date_from:
        clauses.append("b.check_in >= %s")
        params.append(date_from)
    if date_to:
        clauses.append("b.check_in <= %s")
        params.append(date_to)

    sql = SELECT
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY b.created_at DESC, b.id DESC LIMIT %s"
    params.append(limit)
    return conn.execute(sql, params).fetchall()


_HISTORY = """
SELECT lower(b.contact_email::text) AS email,
       b.contact_phone,
       b.reference,
       b.package_name,
       to_char(b.check_in, 'YYYY-MM-DD') AS travel_date,
       b.pipeline_status AS status,
       to_char(b.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') AS created_key
  FROM booking b
 WHERE lower(b.contact_email::text) = ANY(%s)
    OR right(regexp_replace(coalesce(b.contact_phone, ''), '\\D', '', 'g'), 9) = ANY(%s)
 ORDER BY b.created_at DESC
"""


def history(conn, emails, phone_tails) -> list[dict[str, Any]]:
    """Bookings that may belong to these customers, newest first.

    A guest is the same person when the email address matches, or when the phone
    number matches after normalising (``customers.normalise_phone``). SQL can
    only narrow by the last nine digits, so it returns a superset; the caller
    applies the one phone rule and groups the rows.
    """
    emails = sorted({email for email in emails if email})
    phone_tails = sorted({tail for tail in phone_tails if tail})
    if not emails and not phone_tails:
        return []
    return conn.execute(_HISTORY, (emails, phone_tails)).fetchall()


def counts(conn) -> dict[str, int]:
    rows = conn.execute(
        "SELECT pipeline_status AS status, count(*) AS total "
        "FROM booking GROUP BY pipeline_status"
    ).fetchall()
    return {row["status"]: int(row["total"]) for row in rows}


def due(
    conn, hours: float, max_age_days: float | None = None
) -> list[tuple[dict[str, Any], float]]:
    """Unpaid, priced bookings that are genuinely waiting on a deposit.

    Waiting means: still unconfirmed, never chased, travel still ahead, and
    recent enough for a nudge to make sense. A trip that has already started
    (or a request from months ago) is the team's job, not the robot's — chasing
    those only embarrasses us, so they are left out.
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=hours)
    rows = conn.execute(
        SELECT
        + """
        WHERE NOT b.reminder_sent
          AND b.deposit_status <> 'paid'
          AND b.total_kes_minor IS NOT NULL
          AND b.pipeline_status NOT IN ('cancelled', 'no_response')
          AND (b.check_in IS NULL OR b.check_in > CURRENT_DATE)
        """
    ).fetchall()

    stale_before = now - timedelta(days=max_age_days) if max_age_days else None
    waiting = []
    for row in rows:
        try:
            created = datetime.fromisoformat(row["created_at"])
        except (TypeError, ValueError):
            continue
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if created > cutoff:
            continue
        if stale_before is not None and created < stale_before:
            continue
        waiting.append((row, (now - created).total_seconds() / 3600))
    waiting.sort(key=lambda item: item[1], reverse=True)
    return waiting


def update(conn, reference: str, **fields: Any) -> None:
    """Update the site's fields on one booking (``status`` follows the pipeline)."""
    assignments, params = ["updated_at = now()"], []
    for name, value in fields.items():
        if name == "status":
            assignments.append("pipeline_status = %s")
            params.append(value)
            assignments.append("status = %s::booking_status")
            params.append(SPEC_STATUS.get(value, "PENDING_PAYMENT"))
            continue
        column = _UPDATE_FIELDS.get(name)
        if column is None:
            raise KeyError(f"Unknown booking field {name!r}")
        assignments.append(f"{column} = %s")
        params.append(value)

    # Keep the spec's paid counter in step with the flags the site sets.
    if fields.get("deposit_status") == "paid":
        assignments.append("paid_minor = GREATEST(paid_minor, deposit_minor)")
    if fields.get("balance_status") == "paid":
        assignments.append("paid_minor = total_minor")

    params.append(reference)
    conn.execute(
        f"UPDATE booking SET {', '.join(assignments)} WHERE reference = %s", params
    )
