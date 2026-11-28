"""Persisting a built quote — ``quote`` and ``quote_line`` (§4.6, §5.4).

``pricing.build_quote`` is deliberately read-only: it prices a trip and hands
back a plain dict. A quote shown to a customer has to outlive the request and
the process, and the booking step has to be able to trust the price that was
quoted. This module writes that dict into the two tables that hold it:

* ``quote`` — one row with the stay, the party, the money, the promo and FX
  ids, the expiry, and the ``snapshot`` jsonb (rate plan, the season used for
  each night, component list, computation version) that lets the quote be
  re-audited after prices move.
* ``quote_line`` — one row per displayed line, in reading order, with the promo
  discount as its own negative line so ``sum(amount_minor) = total_minor``.

What is deliberately *not* here: consuming a promo redemption. A quote is an
offer, not a sale; ``booking.redeem_promo`` claims the redemption atomically at
booking time (§6.6). A quote that expires costs nobody a discount.

Transaction control belongs to the caller. Leave ``commit`` False when the
caller is already in a transaction — the booking step saves a quote and writes
the booking together, so both land or neither does.
"""

from __future__ import annotations

import secrets
import string
from datetime import date, datetime, timedelta, timezone
from typing import Any

try:
    import psycopg
    from psycopg.types.json import Jsonb
except ImportError:  # pragma: no cover - psycopg is a hard requirement here
    psycopg = None
    Jsonb = None

# §4.6: a quote is good for 40 minutes by default; the API may pass its own.
QUOTE_TTL_MINUTES = 40

STATUSES = ("OPEN", "CONVERTED", "EXPIRED", "ABANDONED")

_QUOTE_SQL = """
INSERT INTO quote (
    reference, package_variant_id, rate_plan_id, residency_tier, currency,
    check_in, check_out, adults, children, infants,
    subtotal_minor, discount_minor, total_minor, deposit_minor,
    fees_mode, promo_code_id, fx_rate_id, snapshot, status, expires_at, created_by
) VALUES (
    %s, %s::uuid, %s::uuid, %s::residency_tier, %s,
    %s, %s, %s, %s, %s,
    %s, %s, %s, %s,
    %s::fees_mode, %s::uuid, %s::uuid, %s, %s, %s, %s::uuid
)
RETURNING id, reference, expires_at
"""

_LINE_SQL = """
INSERT INTO quote_line (
    quote_id, component_type, label, service_date, age_band,
    quantity, unit_minor, amount_minor, sort_order
) VALUES (%s::uuid, %s::component_type, %s, %s, %s::age_band, %s, %s, %s, %s)
"""


class QuoteStoreError(RuntimeError):
    """The quote cannot be stored as given — a bad shape or money that doesn't add up."""


def save_quote(
    conn,
    quote: dict[str, Any],
    *,
    expires_at: datetime | None = None,
    fx_rate_id: str | None = None,
    created_by: str | None = None,
    status: str = "OPEN",
    commit: bool = False,
) -> dict[str, Any]:
    """Insert ``quote`` and its lines. Returns ``{id, reference, …}``.

    ``quote`` is exactly what ``pricing.build_quote`` returns. ``fx_rate_id``
    pins the USD→KES rate a USD-priced quote will be collected at (§4.7); it is
    copied into the snapshot as well, per §4.6. ``expires_at`` defaults to now
    plus ``QUOTE_TTL_MINUTES``.

    Raises ``QuoteStoreError`` before writing anything if the quote is
    malformed or its lines do not sum to the total. The reference on the quote
    is used when it is free; otherwise a fresh one is minted and returned, so
    two quotes built in the same minute cannot collide.
    """
    if psycopg is None:  # pragma: no cover
        raise QuoteStoreError("psycopg is not installed")
    if status not in STATUSES:
        raise QuoteStoreError(f"Unknown quote status {status!r}.")

    _check_money(quote)
    snapshot = dict(quote.get("snapshot") or {})
    if fx_rate_id:
        snapshot["fx_rate_id"] = str(fx_rate_id)

    cursor = conn.cursor()
    variant_id = _id_for(cursor, "package_variant", "code", quote["package"]["variant"])
    rate_plan_id = snapshot.get("rate_plan_id")
    if not rate_plan_id:
        raise QuoteStoreError("The quote snapshot has no rate_plan_id.")
    promo = snapshot.get("promo") or {}

    stay = quote["stay"]
    party = quote["party"]
    totals = quote["totals"]
    reference = _free_reference(cursor, quote.get("reference") or "")

    moment = expires_at or datetime.now(timezone.utc) + timedelta(
        minutes=QUOTE_TTL_MINUTES
    )
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)

    cursor.execute(
        _QUOTE_SQL,
        (
            reference,
            variant_id,
            rate_plan_id,
            quote["residency_tier"],
            quote["currency"],
            date.fromisoformat(stay["check_in"]),
            date.fromisoformat(stay["check_out"]) if stay.get("check_out") else None,
            party["adults"],
            party.get("children", 0),
            party.get("infants", 0),
            _minor(totals["subtotal"]),
            _minor(totals["discount"]),
            _minor(totals["total"]),
            _minor(totals["deposit"]),
            quote["fees_mode"],
            promo.get("promo_code_id"),
            str(fx_rate_id) if fx_rate_id else None,
            Jsonb(snapshot),
            status,
            moment,
            str(created_by) if created_by else None,
        ),
    )
    quote_id, stored_reference, stored_expiry = cursor.fetchone()

    for order, line in enumerate(quote["lines"]):
        cursor.execute(
            _LINE_SQL,
            (
                str(quote_id),
                line["type"],
                line["label"],
                # Lines aggregate whole nights, so there is no single service
                # date to point at; the per-night seasons live in the snapshot.
                None,
                line.get("age_band"),
                line["quantity"],
                _minor(line["unit"]),
                _minor(line["amount"]),
                order,
            ),
        )

    if commit:
        conn.commit()

    return {
        "id": str(quote_id),
        "reference": stored_reference,
        "status": status,
        "expires_at": stored_expiry.isoformat(timespec="seconds"),
        "line_count": len(quote["lines"]),
        "total_minor": _minor(totals["total"]),
    }


def _check_money(quote: dict[str, Any]) -> None:
    """Refuse a quote the tables' own constraints would reject, with a better message."""
    totals = quote.get("totals") or {}
    lines = quote.get("lines") or []
    for key in ("subtotal", "discount", "total", "deposit"):
        if key not in totals:
            raise QuoteStoreError(f"The quote has no {key} total.")
    if not lines:
        raise QuoteStoreError("The quote has no lines.")

    subtotal, discount, total = (
        _minor(totals["subtotal"]),
        _minor(totals["discount"]),
        _minor(totals["total"]),
    )
    if discount < 0:
        raise QuoteStoreError("quote.discount_minor must be a positive magnitude.")
    if subtotal - discount != total:
        raise QuoteStoreError(
            f"subtotal ({subtotal}) - discount ({discount}) does not equal total ({total})."
        )
    if _minor(totals["deposit"]) > total:
        raise QuoteStoreError("The deposit is larger than the total.")

    line_sum = sum(_minor(line["amount"]) for line in lines)
    if line_sum != total:
        raise QuoteStoreError(
            f"The lines sum to {line_sum} but the total is {total}."
        )


def _minor(money: dict[str, Any]) -> int:
    """Minor units out of a ``{"amount": …, "currency": …}`` object."""
    try:
        return int(money["amount"])
    except (KeyError, TypeError, ValueError) as exc:
        raise QuoteStoreError(f"Not a money object: {money!r}") from exc


def _id_for(cursor, table: str, column: str, value: str) -> str:
    cursor.execute(f"SELECT id FROM {table} WHERE {column} = %s", (value,))
    row = cursor.fetchone()
    if row is None:
        raise QuoteStoreError(f"No {table} with {column} {value!r}.")
    return str(row[0])


def _free_reference(cursor, wanted: str) -> str:
    """``wanted`` if no quote holds it, else a new reference in the same shape."""
    candidate = wanted or _mint_reference(date.today())
    for _ in range(8):
        cursor.execute("SELECT 1 FROM quote WHERE reference = %s", (candidate,))
        if cursor.fetchone() is None:
            return candidate
        candidate = _mint_reference(date.today())
    raise QuoteStoreError("Could not find a free quote reference.")


def _mint_reference(day: date) -> str:
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"Q-{day:%y%m%d}-{suffix}"
