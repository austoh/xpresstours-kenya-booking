"""The team's money-differences queue — ``reconciliation_item`` (§9.3 row 8).

When an M-Pesa callback brings money that does not match the ask by more than
±2%, the payment is still accepted — money a customer really sent is never
bounced — and the difference is recorded as a reconciliation item instead of
being lost in a log line. A shortfall means the trip is underpaid; an
overpayment means somebody is owed a refund.

This module is the read/resolve half that the team's screen uses:

* ``open_items`` lists what still needs a decision, with the booking and
  customer beside it so nobody has to go hunting for the reference.
* ``resolve`` closes one item. The update is guarded by ``status = 'OPEN'``, so
  two people clicking at once (or a double submit) cannot both resolve it — the
  second call finds nothing and the caller can say so, rather than quietly
  overwriting a colleague's decision.

Resolution statuses are the spec's own: ``MATCHED`` (the money is accounted
for), ``REFUNDED`` (sent back to the customer) and ``WRITTEN_OFF`` (the
difference is accepted and dropped).
"""

from __future__ import annotations

# (status, label) in the order the team should think about them.
RESOLUTIONS = [
    ("REFUNDED", "Refunded to the customer"),
    ("MATCHED", "Matched to a booking"),
    ("WRITTEN_OFF", "Written off — difference accepted"),
]
RESOLUTION_LABELS = dict(RESOLUTIONS)

REASON_LABELS = {
    "AMOUNT_MISMATCH": "Amount mismatch",
    "UNKNOWN_REFERENCE": "Unknown reference",
    "CURRENCY_MISMATCH": "Currency mismatch",
    "NO_OPEN_INTENT": "No open payment",
    "ALREADY_PAID": "Already paid",
    "OVERPAYMENT": "Overpayment",
    "SUSPECTED_DUPLICATE": "Possible duplicate",
}

# Money comes back in major units (2 dp) for display; the columns stay minor.
_SELECT = """
SELECT r.id::text AS id,
       r.provider,
       r.provider_txn_id,
       r.account_reference,
       r.booking_reference,
       r.reason,
       r.status,
       r.currency,
       (r.amount_minor / 100.0)::numeric(14,2)  AS amount,
       (r.expected_minor / 100.0)::numeric(14,2) AS expected,
       ((r.amount_minor - COALESCE(r.expected_minor, r.amount_minor)) / 100.0)
           ::numeric(14,2) AS difference,
       r.notes,
       r.fx_rate::text AS fx_rate,
       r.fx_rate_id::text AS fx_rate_id,
       to_char(r.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI') AS created_at,
       to_char(r.resolved_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI') AS resolved_at,
       b.reference AS matched_reference,
       b.contact_name AS customer_name,
       b.contact_email::text AS customer_email,
       b.contact_phone AS customer_phone,
       b.package_name
  FROM reconciliation_item r
  LEFT JOIN booking b ON b.id = r.matched_booking_id
"""


def open_items(conn) -> list[dict]:
    """Everything still waiting on a decision, oldest first."""
    return conn.execute(
        _SELECT + " WHERE r.status = 'OPEN' ORDER BY r.created_at, r.id"
    ).fetchall()


def count_open(conn) -> int:
    """How many items still need a decision — the badge on the bookings page."""
    row = conn.execute(
        "SELECT count(*) AS total FROM reconciliation_item WHERE status = 'OPEN'"
    ).fetchone()
    return int(row["total"])


def totals(items: list[dict]) -> dict:
    """How many items, and the shillings on each side of the ledger."""
    short = sum(-float(item["difference"]) for item in items if item["difference"] < 0)
    over = sum(float(item["difference"]) for item in items if item["difference"] > 0)
    return {
        "count": len(items),
        "shortfall": round(short, 2),
        "overpayment": round(over, 2),
    }


def resolve(conn, item_id: str, status: str, note: str | None = None) -> dict | None:
    """Close one open item. Returns the row, or None if it was already closed.

    Transaction control belongs to the caller: commit after this returns a row.
    Raises ``ValueError`` for a status the table's CHECK would reject anyway.
    """
    if status not in RESOLUTION_LABELS:
        raise ValueError(f"Unknown resolution {status!r}")

    note = (note or "").strip()
    if note:
        sql = """
        UPDATE reconciliation_item
           SET status = %s,
               resolved_at = now(),
               notes = CONCAT(COALESCE(notes || E'\\n', ''), %s::text)
         WHERE id = %s::uuid
           AND status = 'OPEN'
        RETURNING id::text AS id
        """
        params = (status, note, item_id)
    else:
        sql = """
        UPDATE reconciliation_item
           SET status = %s, resolved_at = now()
         WHERE id = %s::uuid
           AND status = 'OPEN'
        RETURNING id::text AS id
        """
        params = (status, item_id)

    row = conn.execute(sql, params).fetchone()
    return row
