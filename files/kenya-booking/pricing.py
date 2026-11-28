"""Magical Kenya — quote engine.

Reads the PostgreSQL catalog and turns (package variant, dates, party, residency)
into an itemised, expiring quote. This is the implementation of §4 of the backend
spec, against the schema in ``db/schema.sql``.

    import psycopg, pricing
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        q = pricing.build_quote(
            conn,
            variant_code="MARA-3D2N-ROAD-4X4",
            check_in=date(2026, 7, 14),
            check_out=date(2026, 7, 16),
            residency_tier="RESIDENT",
            adults=2,
            children_ages=[9],
        )
        q["totals"]["total"]          # {'amount': 13266000, 'currency': 'KES'}

Design notes that matter:

* **Money is integer minor units.** KES 17,000 is ``1700000`` and USD 210 is
  ``21000``. No floats anywhere; percentages go through ``Decimal`` with
  ROUND_HALF_UP.
* **Currency comes from the rate plan, never from an FX rate.** A residence tier
  is sold in one currency: residents in KES, non-residents in USD, each priced
  from its own grid (§4.5). Asking for the other currency raises
  ``CURRENCY_MISMATCH`` rather than converting.
* **Every night is resolved to one season.** Seasons are non-overlapping inside
  a calendar (DB ``EXCLUDE`` constraint); when calendars overlap the one with
  the higher ``priority`` wins, then the harsher season type. A night with no
  season raises ``PRICING_GAP`` — the engine never invents a fallback rate.
* **Park fees are read at quote time**, never baked into the package price, so
  a KWS tariff change affects new quotes only. The fee ids are recorded in the
  snapshot so the quote can be re-audited later.
* **Lines are aggregated** by (component, age band, unit price) rather than
  emitted per night, which keeps a 3-day trip to 7 readable lines. A trip that
  straddles two seasons produces two lines, because the unit price differs.
* **Promo codes are validated here, on the server, never in the browser.**
  A code must exist, be active, be inside its window, have redemptions left,
  meet the minimum spend, match the package/destination scope and (for a fixed
  discount) the quote currency. It then becomes one negative ``DISCOUNT`` line
  on the pre-discount subtotal, capped at that subtotal so a total can never go
  negative (§4.4).   Redemption is *not* consumed here: a quote is read-only and
  may expire unused. ``validate_promo`` re-checks a quote's code at booking
  time, and ``booking.redeem_promo`` claims the redemption with the guarded
  UPDATE from §6.6.
* The function is read-only: it does not write ``quote``/``quote_line``. Call
  ``persist_quote`` (or the API layer) if you want the row stored; the returned
  ``snapshot`` is exactly what that insert needs.

Works with any DB-API 2 connection that speaks PostgreSQL placeholders
(psycopg 3, psycopg2, pg8000). The test suite uses ``psycopg``.
"""

from __future__ import annotations

import os
import random
import string
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from typing import Any, Sequence

# Age bands are configuration, not magic numbers (spec §4.1).
INFANT_MAX_AGE = int(os.environ.get("PRICING_INFANT_MAX_AGE", "2"))   # 0–2
CHILD_MAX_AGE = int(os.environ.get("PRICING_CHILD_MAX_AGE", "11"))    # 3–11
DEFAULT_OCCUPANCY = 2                                                 # per-person sharing
# Quote-level rounding increment, per currency, in minor units. KES lands on
# whole ten-shilling steps so M-Pesa amounts stay clean; USD lands on whole
# dollars, because a card or bank transfer does not need cents here. A currency
# with no entry rounds to its minor unit (one cent).
ROUNDING_INCREMENT = int(os.environ.get("PRICING_ROUNDING_MINOR", "1000"))
ROUNDING_INCREMENT_BY_CURRENCY = {"KES": ROUNDING_INCREMENT, "USD": 100}

SEASON_RANK = {"LOW": 1, "SHOULDER": 2, "HIGH": 3, "PEAK": 4}
BAND_ORDER = {"ADULT": 0, "CHILD": 1, "INFANT": 2}
BAND_LABEL = {"ADULT": "adult", "CHILD": "child", "INFANT": "infant"}


class PricingError(Exception):
    """A quote could not be built. ``code`` maps to the API's problem codes."""

    def __init__(self, code: str, message: str, detail: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail or {}

    def as_problem(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.message, **self.detail}


# --------------------------------------------------------------------- helpers
def _rows(cursor) -> list[dict[str, Any]]:
    columns = [description[0] for description in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _money(amount: int, currency: str) -> dict[str, Any]:
    return {"amount": int(amount), "currency": currency}


def _round_half_up(value: Decimal) -> int:
    """Decimal HALF_UP -> int. Python's round() is banker's rounding; money is not."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _round_to(value: int, step: int) -> int:
    return _round_half_up(Decimal(value) / Decimal(step)) * step


def _round_up_to(value: int, step: int) -> int:
    return int((Decimal(value) / Decimal(step)).quantize(Decimal("1"), rounding=ROUND_CEILING)) * step


def _rounding_step(currency: str) -> int:
    """The step this currency's quote-level amounts land on."""
    return ROUNDING_INCREMENT_BY_CURRENCY.get(currency, 1)


def _band_for_age(age: int) -> str:
    if age <= INFANT_MAX_AGE:
        return "INFANT"
    if age <= CHILD_MAX_AGE:
        return "CHILD"
    return "ADULT"


def _new_reference(check_in: date) -> str:
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"Q-{check_in.strftime('%y%m%d')}-{suffix}"


def _each_night(check_in: date, check_out: date | None) -> list[date]:
    if check_out is None:
        return []
    nights, night = [], check_in
    while night < check_out:
        nights.append(night)
        night += timedelta(days=1)
    return nights


# ----------------------------------------------------------------- catalog I/O
def _load_plan(cursor, variant_code: str, residency_tier: str, currency: str | None):
    cursor.execute(
        """
        SELECT rp.id                AS rate_plan_id,
               rp.currency,
               rp.fees_mode,
               rp.deposit_pct,
               rp.min_deposit_minor,
               rp.child_multiplier,
               rp.infant_multiplier,
               rp.valid_from,
               rp.valid_to,
               pv.id                AS variant_id,
               pv.code              AS variant_code,
               pv.name              AS variant_name,
               p.id                 AS package_id,
               p.slug               AS package_slug,
               p.name               AS package_name,
               p.destination_id,
               p.duration_nights,
               p.min_pax,
               p.max_pax
          FROM rate_plan rp
          JOIN package_variant pv ON pv.id = rp.package_variant_id
          JOIN package p         ON p.id  = pv.package_id
         WHERE pv.code = %s
           AND rp.residency_tier = %s::residency_tier
           AND rp.is_active
           AND (%s::text IS NULL OR rp.currency::text = %s::text)
         ORDER BY rp.valid_from DESC
         LIMIT 1
        """,
        (variant_code, residency_tier, currency, currency),
    )
    row = cursor.fetchone()
    if row is None:
        # Say which currency the tier is actually sold in. Requesting KES for a
        # non-resident party is a currency error, not a missing product, and the
        # engine never converts at quote time (§4.5).
        cursor.execute(
            """
            SELECT DISTINCT rp.currency::text
              FROM rate_plan rp
              JOIN package_variant pv ON pv.id = rp.package_variant_id
             WHERE pv.code = %s
               AND rp.residency_tier = %s::residency_tier
               AND rp.is_active
             ORDER BY 1
            """,
            (variant_code, residency_tier),
        )
        available = [row[0] for row in cursor.fetchall()]
        if currency and available:
            raise PricingError(
                "CURRENCY_MISMATCH",
                f"{variant_code} at the {residency_tier} tier is priced in "
                f"{'/'.join(available)}, not {currency}. Quotes are never converted "
                "from another currency; convert when the payment is taken.",
                {
                    "variant_code": variant_code,
                    "residency_tier": residency_tier,
                    "requested_currency": currency,
                    "available_currencies": available,
                },
            )
        raise PricingError(
            "NO_RATE_PLAN",
            f"No active rate plan for {variant_code} at the {residency_tier} tier"
            + (f" in {currency}" if currency else "") + ".",
            {"variant_code": variant_code, "residency_tier": residency_tier},
        )
    columns = [d[0] for d in cursor.description]
    return dict(zip(columns, row))


def _load_components(cursor, rate_plan_id) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT id, component_type, price_basis, label, park_id,
               season_calendar_id, is_optional, sort_order
          FROM rate_component
         WHERE rate_plan_id = %s
         ORDER BY sort_order, label
        """,
        (rate_plan_id,),
    )
    return _rows(cursor)


def _load_seasons(cursor, first_night: date, last_night: date) -> list[dict[str, Any]]:
    """Every season touching the stay, with its calendar's priority."""
    cursor.execute(
        """
        SELECT s.id, s.code, s.name, s.season_type, s.starts_on, s.ends_on,
               c.id AS calendar_id, c.code AS calendar_code, c.priority
          FROM season s
          JOIN season_calendar c ON c.id = s.calendar_id
         WHERE s.starts_on <= %s
           AND s.ends_on   >= %s
        """,
        (last_night, first_night),
    )
    return _rows(cursor)


def _season_for(night: date, seasons: list[dict[str, Any]]) -> dict[str, Any]:
    """Highest-priority calendar wins; then the harsher season type."""
    candidates = [s for s in seasons if s["starts_on"] <= night <= s["ends_on"]]
    if not candidates:
        raise PricingError(
            "PRICING_GAP",
            f"No season covers {night.isoformat()}. Load the season calendar before quoting.",
            {"date": night.isoformat()},
        )
    return max(
        candidates,
        key=lambda s: (s["priority"], SEASON_RANK.get(s["season_type"], 0)),
    )


def _find_price(cursor, component_id, season_id, band: str, occupancy: int):
    cursor.execute(
        """
        SELECT amount_minor, percent_rate
          FROM rate_price
         WHERE rate_component_id = %s
           AND age_band = %s::age_band
           AND occupancy = %s
           AND season_id IS NOT DISTINCT FROM %s::uuid
         LIMIT 1
        """,
        (component_id, band, occupancy, season_id),
    )
    row = cursor.fetchone()
    return None if row is None else {"amount_minor": row[0], "percent_rate": row[1]}


def _unit_price(
    cursor, component, season_id, band: str, occupancy: int, plan
) -> int | None:
    """Resolve a unit price with the documented fallback chain.

    1. exact season + band + occupancy
    2. exact season + band + default occupancy (2, per-person sharing)
    3. base rate (season IS NULL) + band + occupancy
    4. base rate + band + default occupancy
    5. child/infant multiplier applied to the adult rate, when no band row exists
    """
    seen = set()
    for candidate_season, candidate_occupancy in (
        (season_id, occupancy),
        (season_id, DEFAULT_OCCUPANCY),
        (None, occupancy),
        (None, DEFAULT_OCCUPANCY),
    ):
        if (candidate_season, candidate_occupancy) in seen:
            continue
        seen.add((candidate_season, candidate_occupancy))
        price = _find_price(cursor, component["id"], candidate_season, band, candidate_occupancy)
        if price and price["amount_minor"] is not None:
            return int(price["amount_minor"])

    if band != "ADULT":
        multiplier = plan["child_multiplier"] if band == "CHILD" else plan["infant_multiplier"]
        if multiplier is not None:
            adult = _unit_price(cursor, component, season_id, "ADULT", occupancy, plan)
            if adult is not None:
                return _round_half_up(Decimal(adult) * Decimal(multiplier))
    return None


def _park_fee(cursor, park_id, residency_tier: str, band: str, currency: str, night: date):
    """The gate fee that applies on one night, in the plan's currency."""
    cursor.execute(
        """
        SELECT id, amount_minor, currency, basis
          FROM park_fee
         WHERE park_id = %s
           AND residency_tier = %s::residency_tier
           AND age_band = %s::age_band
           AND currency::text = %s::text
           AND %s BETWEEN effective_from AND COALESCE(effective_to, DATE '9999-12-31')
         LIMIT 1
        """,
        (park_id, residency_tier, band, currency, night),
    )
    row = cursor.fetchone()
    if row is not None:
        return {"id": row[0], "amount_minor": int(row[1]), "currency": row[2], "basis": row[3]}

    # Distinguish "wrong currency" from "no fee at all": the first is a data bug
    # worth surfacing differently, because it usually means a USD/KES mix-up.
    cursor.execute(
        """
        SELECT currency
          FROM park_fee
         WHERE park_id = %s AND residency_tier = %s::residency_tier AND age_band = %s::age_band
           AND %s BETWEEN effective_from AND COALESCE(effective_to, DATE '9999-12-31')
         LIMIT 1
        """,
        (park_id, residency_tier, band, night),
    )
    other = cursor.fetchone()
    if other is not None:
        raise PricingError(
            "CURRENCY_MISMATCH",
            f"The park fee is priced in {other[0]} but the rate plan is in {currency}.",
            {"park_id": str(park_id), "date": night.isoformat()},
        )
    raise PricingError(
        "PRICING_GAP",
        f"No {band.lower()} park fee for date {night.isoformat()}. "
        "Load the tariff (or its next effective period) before quoting.",
        {"park_id": str(park_id), "date": night.isoformat(), "age_band": band},
    )


def _load_promo(cursor, code: str, plan, subtotal: int, at: datetime) -> dict[str, Any]:
    """Validate a code against the catalog and return its row.

    Every rejection maps to a problem code the API can pass straight through.
    Redemption is not consumed: the booking endpoint re-checks and increments
    ``redeemed_count`` atomically in the same transaction (§6.6), because a
    quote is read-only and may expire without ever being booked.
    """
    normalized = " ".join(code.split()).upper()
    if not normalized:
        raise PricingError("VALIDATION_FAILED", "The promo code field was sent empty.")

    cursor.execute(
        """
        SELECT id, code, description, discount_type, percent_off,
               amount_off_minor, currency, max_discount_minor, min_spend_minor,
               destination_id, package_id, valid_from, valid_to,
               max_redemptions, max_per_customer, redeemed_count, is_active
          FROM promo_code
         WHERE code = %s
        """,
        (normalized,),
    )
    row = cursor.fetchone()
    if row is None:
        raise PricingError(
            "PROMO_NOT_FOUND",
            f"Promo code {normalized} does not exist.",
            {"promo_code": normalized},
        )
    columns = [d[0] for d in cursor.description]
    promo = dict(zip(columns, row))

    if not promo["is_active"]:
        raise PricingError(
            "PROMO_INACTIVE",
            f"Promo code {normalized} is no longer active.",
            {"promo_code": normalized},
        )
    if at < promo["valid_from"]:
        raise PricingError(
            "PROMO_NOT_YET_VALID",
            f"Promo code {normalized} opens on {promo['valid_from'].date().isoformat()}.",
            {"promo_code": normalized, "valid_from": promo["valid_from"].isoformat()},
        )
    if at > promo["valid_to"]:
        raise PricingError(
            "PROMO_EXPIRED",
            f"Promo code {normalized} expired on {promo['valid_to'].date().isoformat()}.",
            {"promo_code": normalized, "valid_to": promo["valid_to"].isoformat()},
        )
    if (
        promo["max_redemptions"] is not None
        and promo["redeemed_count"] >= promo["max_redemptions"]
    ):
        raise PricingError(
            "PROMO_EXHAUSTED",
            f"Promo code {normalized} has been fully redeemed.",
            {"promo_code": normalized, "max_redemptions": promo["max_redemptions"]},
        )
    if subtotal < int(promo["min_spend_minor"]):
        raise PricingError(
            "PROMO_MIN_SPEND",
            f"Promo code {normalized} needs a subtotal of at least "
            f"{int(promo['min_spend_minor']) / 100:,.0f} {plan['currency']}; "
            f"this quote is {subtotal / 100:,.0f} {plan['currency']}.",
            {"promo_code": normalized, "min_spend_minor": int(promo["min_spend_minor"])},
        )
    if promo["destination_id"] is not None and promo["destination_id"] != plan["destination_id"]:
        raise PricingError(
            "PROMO_NOT_APPLICABLE",
            f"Promo code {normalized} is not valid for {plan['package_name']}.",
            {"promo_code": normalized, "reason": "destination"},
        )
    if promo["package_id"] is not None and promo["package_id"] != plan["package_id"]:
        raise PricingError(
            "PROMO_NOT_APPLICABLE",
            f"Promo code {normalized} is not valid for {plan['package_name']}.",
            {"promo_code": normalized, "reason": "package"},
        )
    if (
        promo["discount_type"] == "FIXED"
        and promo["currency"] is not None
        and promo["currency"] != plan["currency"]
    ):
        raise PricingError(
            "PROMO_WRONG_CURRENCY",
            f"Promo code {normalized} is denominated in {promo['currency']}, "
            f"but this quote is in {plan['currency']}.",
            {"promo_code": normalized, "promo_currency": promo["currency"]},
        )
    return promo


def _promo_discount(promo: dict[str, Any], subtotal: int, currency: str) -> tuple[int, str]:
    """Money off (a positive magnitude) and the customer-facing label.

    The cap keeps the total at or above zero, and ``max_discount_minor`` lets a
    generous percentage promo still respect its budget.
    """
    if promo["discount_type"] == "PERCENT":
        percent = Decimal(promo["percent_off"])
        amount = _round_half_up(Decimal(subtotal) * percent)
        label = f"Promo {promo['code']} (−{float(percent) * 100:g}% off)"
    else:
        amount = int(promo["amount_off_minor"])
        label = f"Promo {promo['code']} (−{amount / 100:,.0f} {currency} off)"
    if promo["max_discount_minor"] is not None:
        amount = min(amount, int(promo["max_discount_minor"]))
    return min(amount, subtotal), label


def validate_promo(conn, quote: dict[str, Any], *, at: datetime | None = None) -> dict[str, Any]:
    """Re-validate a built quote's promo code, at booking time (§6.6).

    A quote is a promise about a moment: the code may have expired, been
    switched off or been fully redeemed since. Everything is checked again here,
    against the quote's own subtotal, so a stale quote fails loudly instead of
    being honoured. Returns the promo row; claiming the redemption is
    ``booking.redeem_promo``'s job.
    """
    promo_echo = quote.get("promo")
    if not promo_echo:
        raise PricingError("VALIDATION_FAILED", "This quote has no promo code to re-validate.")

    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT rp.currency,
               p.id           AS package_id,
               p.name         AS package_name,
               p.destination_id
          FROM rate_plan rp
          JOIN package_variant pv ON pv.id = rp.package_variant_id
          JOIN package p         ON p.id  = pv.package_id
         WHERE rp.id = %s::uuid
        """,
        (quote["snapshot"]["rate_plan_id"],),
    )
    row = cursor.fetchone()
    if row is None:
        raise PricingError(
            "NO_RATE_PLAN",
            "The quote's rate plan no longer exists; re-quote before booking.",
            {"rate_plan_id": quote["snapshot"]["rate_plan_id"]},
        )
    columns = [d[0] for d in cursor.description]
    plan = dict(zip(columns, row))

    return _load_promo(
        cursor,
        promo_echo["code"],
        plan,
        quote["totals"]["subtotal"]["amount"],
        at or datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------- engine
def build_quote(
    conn,
    *,
    variant_code: str,
    check_in: date,
    check_out: date | None,
    residency_tier: str,
    adults: int = 2,
    children_ages: Sequence[int] = (),
    infants: int = 0,
    currency: str | None = None,
    occupancy: int = DEFAULT_OCCUPANCY,
    reference: str | None = None,
    promo_code: str | None = None,
    at: datetime | None = None,
) -> dict[str, Any]:
    """Build an itemised quote. Read-only; raises ``PricingError`` on bad input.

    ``promo_code`` is optional. When given it is validated and applied as a
    negative DISCOUNT line (see ``_load_promo``). ``at`` is the moment the code
    is checked against its validity window; it defaults to now and exists so
    tests can pin the clock.
    """
    if not isinstance(check_in, date):
        raise PricingError("VALIDATION_FAILED", "check_in must be a date.")
    if check_out is not None and check_out <= check_in:
        raise PricingError("VALIDATION_FAILED", "check_out must be after check_in.")
    if residency_tier not in ("RESIDENT", "NON_RESIDENT"):
        raise PricingError("VALIDATION_FAILED", "residency_tier must be RESIDENT or NON_RESIDENT.")

    cursor = conn.cursor()
    plan = _load_plan(cursor, variant_code, residency_tier, currency)
    plan_currency = plan["currency"]

    if check_in < plan["valid_from"] or (
        plan["valid_to"] and (check_out or check_in) > plan["valid_to"]
    ):
        raise PricingError(
            "NO_RATE_PLAN",
            f"The rate plan is valid {plan['valid_from']} to {plan['valid_to']}, "
            f"which does not cover this stay.",
            {"valid_from": plan["valid_from"].isoformat(), "valid_to": plan["valid_to"].isoformat()},
        )

    band_counts: dict[str, int] = {"ADULT": max(int(adults), 0), "CHILD": 0, "INFANT": max(int(infants), 0)}
    for age in children_ages:
        age = int(age)
        if age < 0 or age > 17:
            raise PricingError("VALIDATION_FAILED", f"Child age {age} is not plausible.", {"age": age})
        band_counts[_band_for_age(age)] += 1
    if band_counts["ADULT"] < 1:
        raise PricingError("VALIDATION_FAILED", "At least one adult is required.")
    party_size = sum(band_counts.values())
    if party_size > plan["max_pax"]:
        raise PricingError(
            "VALIDATION_FAILED",
            f"This trip takes at most {plan['max_pax']} travellers; {party_size} requested.",
            {"max_pax": plan["max_pax"], "party_size": party_size},
        )

    nights = _each_night(check_in, check_out)
    components = _load_components(cursor, plan["rate_plan_id"])
    if not components:
        raise PricingError("NO_RATE_PLAN", "This rate plan has no price components.")

    per_night_components = [c for c in components if c["price_basis"] == "PER_PERSON_NIGHT"]
    if per_night_components and not nights:
        raise PricingError(
            "VALIDATION_FAILED",
            "This product is priced per night; a check-out date is required.",
            {"variant_code": variant_code},
        )

    # Season per night, resolved once and reused by every component.
    seasons = _load_seasons(cursor, check_in, check_out or check_in)
    season_by_night = {night: _season_for(night, seasons) for night in (nights or [check_in])}

    lines: list[dict[str, Any]] = []
    buckets: dict[tuple, dict[str, Any]] = {}

    def add(component, band: str | None, unit: int, quantity: int, settlement: str | None = None):
        if quantity <= 0 or unit == 0:
            return
        key = (component["id"], band, unit)
        bucket = buckets.get(key)
        if bucket is None:
            label = component["label"]
            if band:
                label = f"{label} — {BAND_LABEL[band]}"
            bucket = {
                "type": component["component_type"],
                "label": label,
                "age_band": band,
                "quantity": 0,
                "unit_minor": unit,
                "settlement": settlement,
                "sort_order": (component["sort_order"], BAND_ORDER.get(band or "ADULT", 9)),
            }
            buckets[key] = bucket
        bucket["quantity"] += quantity

    pending_percent = []

    for component in components:
        if component["is_optional"]:
            continue  # add-ons are quoted separately, never silently included
        basis = component["price_basis"]

        if component["component_type"] == "PARK_FEE":
            if component["park_id"] is None:
                raise PricingError(
                    "NO_RATE_PLAN",
                    f"Park-fee component '{component['label']}' is not linked to a park.",
                    {"component_id": str(component["id"])},
                )
            settlement = {
                "INCLUDED": "INCLUDED",
                "SEPARATE": "PAYABLE_SEPARATELY",
                "PASS_THROUGH": "PASS_THROUGH",
            }[plan["fees_mode"]]
            for night in (nights or [check_in]):
                for band, count in band_counts.items():
                    if count == 0:
                        continue
                    fee = _park_fee(
                        cursor, component["park_id"], residency_tier, band, plan_currency,
                        night if nights else check_in,
                    )
                    if fee["currency"] != plan_currency:
                        raise PricingError(
                            "CURRENCY_MISMATCH",
                            f"Park fee in {fee['currency']} cannot be quoted in {plan_currency}.",
                            {"component_id": str(component["id"])},
                        )
                    add(component, band, fee["amount_minor"], count, settlement)
            continue

        if basis == "PERCENT":
            pending_percent.append(component)
            continue

        if basis == "PER_PERSON_NIGHT":
            for night in nights:
                season = season_by_night[night]
                for band, count in band_counts.items():
                    if count == 0:
                        continue
                    unit = _unit_price(cursor, component, season["id"], band, occupancy, plan)
                    if unit is None:
                        raise PricingError(
                            "PRICING_GAP",
                            f"No {BAND_LABEL[band]} rate for '{component['label']}' in "
                            f"{season['season_type']} season ({night.isoformat()}).",
                            {"component_id": str(component["id"]), "date": night.isoformat()},
                        )
                    add(component, band, unit, count)

        elif basis == "PER_PERSON":
            season = season_by_night.get(check_in)
            for band, count in band_counts.items():
                if count == 0:
                    continue
                unit = _unit_price(cursor, component, season["id"], band, occupancy, plan)
                if unit is None:
                    raise PricingError(
                        "PRICING_GAP",
                        f"No {BAND_LABEL[band]} rate for '{component['label']}'.",
                        {"component_id": str(component["id"])},
                    )
                add(component, band, unit, count)

        elif basis == "PER_VEHICLE_DAY":
            # One vehicle-day per night on the ground (3D/2N road trip = 2 vehicle
            # days). The whole vehicle cost is booked once and allocated across
            # the party for display, so it does not leak a shilling per head.
            days = len(nights) if nights else 1
            season = season_by_night[check_in if not nights else nights[0]]
            unit = _unit_price(cursor, component, season["id"], "ADULT", occupancy, plan)
            if unit is None:
                raise PricingError(
                    "PRICING_GAP",
                    f"No vehicle rate for '{component['label']}' in this season.",
                    {"component_id": str(component["id"])},
                )
            add(component, None, unit, days)

        elif basis == "PER_BOOKING":
            season = season_by_night.get(check_in)
            unit = _unit_price(cursor, component, season["id"] if season else None, "ADULT", occupancy, plan)
            if unit is None:
                raise PricingError(
                    "PRICING_GAP",
                    f"No booking rate for '{component['label']}'.",
                    {"component_id": str(component["id"])},
                )
            add(component, None, unit, 1)

        else:  # pragma: no cover - schema enum makes this unreachable
            raise PricingError("NO_RATE_PLAN", f"Unsupported price basis {basis}.")

    # Percent components apply to the pre-discount subtotal, after everything
    # else is known (spec §4.4). Rounded to the nearest KES 10.
    pre_percent_total = sum(b["quantity"] * b["unit_minor"] for b in buckets.values())
    for component in pending_percent:
        season = season_by_night.get(check_in)
        percent = None
        tried: set = set()
        for candidate_season in (season["id"] if season else None, None):
            if candidate_season in tried:
                continue
            tried.add(candidate_season)
            price = _find_price(
                cursor, component["id"], candidate_season, "ADULT", DEFAULT_OCCUPANCY
            )
            if price and price["percent_rate"] is not None:
                percent = price["percent_rate"]
                break
        if percent is None:
            raise PricingError(
                "PRICING_GAP",
                f"Percent component '{component['label']}' has no rate.",
                {"component_id": str(component["id"])},
            )
        amount = _round_to(
            _round_half_up(Decimal(pre_percent_total) * Decimal(percent)),
            _rounding_step(plan_currency),
        )
        pct_display = f"{float(percent) * 100:g}%"
        bucket = {
            "type": component["component_type"],
            "label": f"{component['label']} ({pct_display})",
            "age_band": None,
            "quantity": 1,
            "unit_minor": amount,
            "settlement": None,
            "sort_order": (component["sort_order"], 9),
        }
        buckets[(component["id"], None, amount)] = bucket

    for bucket in buckets.values():
        amount = bucket["quantity"] * bucket["unit_minor"]
        line = {
            "type": bucket["type"],
            "label": bucket["label"],
            "age_band": bucket["age_band"],
            "quantity": bucket["quantity"],
            "unit": _money(bucket["unit_minor"], plan_currency),
            "amount": _money(amount, plan_currency),
        }
        if bucket["settlement"]:
            line["settlement"] = bucket["settlement"]
        lines.append((bucket["sort_order"], line))

    lines = [line for _, line in sorted(lines, key=lambda pair: pair[0])]
    subtotal = sum(line["amount"]["amount"] for line in lines)

    # Promo discount last, as its own negative line (§4.4). The line carries the
    # minus sign so sum(lines) == total; ``totals.discount`` is the positive
    # magnitude because quote.discount_minor >= 0 and quote_total_ok enforces
    # total_minor = subtotal_minor - discount_minor.
    discount, promo, promo_label = 0, None, None
    if promo_code:
        promo = _load_promo(cursor, promo_code, plan, subtotal, at or datetime.now(timezone.utc))
        discount, promo_label = _promo_discount(promo, subtotal, plan_currency)
        if discount:
            lines.append(
                {
                    "type": "DISCOUNT",
                    "label": promo_label,
                    "age_band": None,
                    "quantity": 1,
                    "unit": _money(-discount, plan_currency),
                    "amount": _money(-discount, plan_currency),
                }
            )
    total = subtotal - discount

    deposit_pct = Decimal(plan["deposit_pct"])
    deposit = _round_up_to(
        _round_half_up(Decimal(total) * deposit_pct), _rounding_step(plan_currency)
    )
    deposit = max(deposit, int(plan["min_deposit_minor"]))
    deposit = min(deposit, total)
    balance = total - deposit
    balance_due_at = check_in - timedelta(days=30)
    days_to_travel = (check_in - date.today()).days

    return {
        "reference": reference or _new_reference(check_in),
        "status": "OPEN",
        "currency": plan_currency,
        "residency_tier": residency_tier,
        "package": {
            "slug": plan["package_slug"],
            "name": plan["package_name"],
            "variant": plan["variant_code"],
            "variant_name": plan["variant_name"],
        },
        "stay": {
            "check_in": check_in.isoformat(),
            "check_out": check_out.isoformat() if check_out else None,
            "nights": len(nights),
        },
        "party": {
            "adults": band_counts["ADULT"],
            "children": band_counts["CHILD"],
            "infants": band_counts["INFANT"],
        },
        "seasons": [
            {
                "night": night.isoformat(),
                "type": season["season_type"],
                "name": season["name"],
                "calendar": season["calendar_code"],
            }
            for night, season in season_by_night.items()
        ],
        "fees_mode": plan["fees_mode"],
        "promo": None if promo is None else {
            "code": promo["code"],
            "description": promo["description"],
            "discount_type": promo["discount_type"],
            "discount": _money(discount, plan_currency),
        },
        "lines": lines,
        "totals": {
            "subtotal": _money(subtotal, plan_currency),
            "discount": _money(discount, plan_currency),
            "total": _money(total, plan_currency),
            "deposit": _money(deposit, plan_currency),
            "balance": _money(balance, plan_currency),
            "balance_due_at": balance_due_at.isoformat(),
        },
        "payment": {
            "deposit_pct": float(deposit_pct),
            "requires_full_payment": 0 <= days_to_travel < 30,
        },
        # Everything the quote row needs to stay auditable after prices change.
        "snapshot": {
            "rate_plan_id": str(plan["rate_plan_id"]),
            "variant_code": plan["variant_code"],
            "fees_mode": plan["fees_mode"],
            "nights": {night.isoformat(): season["code"] for night, season in season_by_night.items()},
            "calendar_priorities": sorted({s["priority"] for s in seasons}, reverse=True),
            "promo": None if promo is None else {
                "promo_code_id": str(promo["id"]),
                "code": promo["code"],
                "discount_minor": discount,
                "requires_revalidation": True,   # §6.6, at booking time
            },
            "computation_version": "pricing-2026.4",
        },
    }


# ------------------------------------------------------------------ formatting
def format_quote(quote: dict[str, Any]) -> str:
    """Human-readable itemisation, for CLI use and the test's proof output."""
    currency = quote["currency"]
    width = max(len(line["label"]) for line in quote["lines"]) + 2

    def amount(value: int) -> str:
        return f"{value / 100:,.2f}"

    out = [
        f"{quote['package']['name']} — {quote['package']['variant_name']}",
        f"{quote['stay']['check_in']} → {quote['stay']['check_out'] or 'day trip'} "
        f"({quote['stay']['nights']} night{'s' if quote['stay']['nights'] != 1 else ''}) · "
        f"{quote['party']['adults']} adult(s), {quote['party']['children']} child(ren), "
        f"{quote['party']['infants']} infant(s) · {quote['residency_tier']}",
        "",
        f"{'LINE':<{width}}{'QTY':>5}{'UNIT':>14}{'AMOUNT':>14}",
        "-" * (width + 33),
    ]
    for line in quote["lines"]:
        out.append(
            f"{line['label']:<{width}}{line['quantity']:>5}"
            f"{amount(line['unit']['amount']):>14}{amount(line['amount']['amount']):>14}"
        )
    out.append("-" * (width + 33))
    if quote["totals"]["discount"]["amount"]:
        out.append(
            f"{'Subtotal':<{width + 19}}"
            f"{amount(quote['totals']['subtotal']['amount']):>14}"
        )
        out.append(
            f"{'Promo discount':<{width + 19}}"
            f"{'-' + amount(quote['totals']['discount']['amount']):>14}"
        )
    out += [
        f"{'Total (' + currency + ')':<{width + 19}}{amount(quote['totals']['total']['amount']):>14}",
        f"{'Deposit due now (30%)':<{width + 19}}{amount(quote['totals']['deposit']['amount']):>14}",
        f"{'Balance by ' + quote['totals']['balance_due_at']:<{width + 19}}"
        f"{amount(quote['totals']['balance']['amount']):>14}",
    ]
    return "\n".join(out)
