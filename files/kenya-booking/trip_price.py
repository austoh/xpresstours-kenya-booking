"""What a trip costs us, what we charge for it, and whether that leaves a profit.

A trip is sold at one figure per person. That figure has to pay for the lodge,
the food, the vehicle and the fuel, and still leave something for the company.
This module adds the parts we already know — the food from the meal plan and the
transport from our own rates — puts our margin on top, and says plainly whether
the price on the trip covers it.

Nothing is invented. A plan with no cost is skipped and named; a trip with no
price is shown as such rather than guessed at. The figure saved here becomes the
price the guest pages show, so the office changes a price in one place and the
whole site follows.

Money is whole shillings.
"""

from __future__ import annotations

import math

import data
import transport

# The margin the company keeps on what a trip costs us. A share of the cost
# rather than a flat fee: a bigger trip carries more of our time and risk.
DEFAULT_MARGIN = 20
MARGIN_RANGE = (0, 60)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS package_price (
    variant     text PRIMARY KEY,
    kes         int  NOT NULL DEFAULT 0,
    usd         int  NOT NULL DEFAULT 0,
    note        text NOT NULL DEFAULT '',
    updated_at  timestamptz NOT NULL DEFAULT now()
);
"""


def ensure_schema(db) -> None:
    db.execute(_SCHEMA)


def _round_100(value: float) -> int:
    """A price the desk can say out loud: whole shillings, rounded up."""
    return int(math.ceil(value / 100.0 - 1e-9) * 100)


def _int(value, fallback: int = 0) -> int:
    try:
        return int(float(str(value).replace(",", "").strip() or fallback))
    except (TypeError, ValueError):
        return fallback


def _margin(value) -> int:
    low, high = MARGIN_RANGE
    number = _int(value, DEFAULT_MARGIN)
    return max(low, min(high, number))


def transport_options() -> list[dict]:
    """The vehicles and tickets we sell, with what each one costs us.

    Only options with a cost are offered: a service we buy at a price we do not
    know cannot be built into a price.
    """
    out = []
    for option in transport.OPTIONS:
        cost = option.get("cost")
        if not cost:
            continue
        unit = transport.AREA_UNITS.get(option["area"], "")
        out.append(
            {
                "name": option["name"],
                "area": transport.AREA_LABELS.get(option["area"], option["area"]),
                "unit": unit,
                # A daily hire is paid for every day the vehicle is out. A
                # transfer or a ticket is paid once, however long the trip.
                "per_day": "day" in unit.lower(),
                "detail": option.get("detail", ""),
                "cost": int(cost),
            }
        )
    return out


def option_named(name: str) -> dict | None:
    for option in transport_options():
        if option["name"] == name:
            return option
    return None


def parts(
    package: dict,
    plan: dict | None,
    adults: int,
    children: int,
    transport_name: str = "",
    margin: int = DEFAULT_MARGIN,
) -> dict:
    """The cost lines for a trip, our margin, and the price that covers them.

    Food is the meal plan's own figure for the party across the days of the
    trip. Transport is the vehicle's cost for the same days: a safari vehicle is
    hired for the days it is away, not for the nights the guest sleeps.
    """
    adults = max(0, int(adults or 0))
    children = max(0, int(children or 0))
    margin = _margin(margin)

    nights = int(package.get("nights") or 0)
    days = nights + 1 if nights else 0
    lines = []
    missing = []

    food = 0
    if plan and (plan.get("adult_day") or plan.get("child_day")):
        days_in_plan = int(plan.get("days") or days or 0)
        adult_food = int(plan.get("adult_day") or 0) * adults * days_in_plan
        child_food = int(plan.get("child_day") or 0) * children * days_in_plan
        food = adult_food + child_food
        lines.append(
            {
                "label": f"Food — {plan.get('name', 'meal plan')}",
                "detail": (
                    f"{days_in_plan} days · {adults} adult(s) at "
                    f"{plan.get('adult_day', 0):,}"
                    + (f" · {children} child(ren) at {plan.get('child_day', 0):,}" if children else "")
                ),
                "amount": food,
            }
        )
    else:
        missing.append("no meal plan costed for this trip")

    ride = option_named(transport_name) if transport_name else None
    ride_cost = 0
    if ride:
        units = max(days, 1) if ride["per_day"] else 1
        ride_cost = ride["cost"] * units
        detail = (
            f"{units} day(s) at {ride['cost']:,}"
            if ride["per_day"]
            else f"once, at {ride['cost']:,}"
        )
        lines.append(
            {
                "label": f"Transport — {ride['name']}",
                "detail": detail,
                "amount": ride_cost,
            }
        )
    elif transport_name:
        missing.append("that vehicle is no longer on the rate list")

    cost = food + ride_cost
    charge = _round_100(cost * (1 + margin / 100.0)) if cost else 0
    per_adult = int(round(charge / adults)) if adults else 0
    return {
        "lines": lines,
        "missing": missing,
        "cost": cost,
        "margin": margin,
        "keep": charge - cost,
        "charge": charge,
        "per_adult": per_adult,
        "days": days,
        "adults": adults,
        "children": children,
        "transport": transport_name,
    }


def check(trip_price_kes, built: dict) -> dict:
    """Does the trip's own price cover what the trip costs us?

    The trip is sold per person sharing, so what the party pays is that figure
    for each adult. Children are charged at 75% on the site, the same share the
    flat prices use.
    """
    adults = built["adults"]
    children = built["children"]
    paid = 0
    if trip_price_kes:
        paid = int(trip_price_kes) * adults + int(trip_price_kes * 0.75) * children
    short = paid < built["charge"] and built["charge"] > 0
    return {
        "paid": paid,
        "short": short,
        "gap": paid - built["charge"],
        "covers": built["charge"] <= paid,
    }


def overrides(db) -> dict[str, dict]:
    """The prices the office has set, keyed by trip variant."""
    ensure_schema(db)
    rows = db.execute(
        "SELECT variant, kes, usd, note FROM package_price"
    ).fetchall()
    return {
        row["variant"]: {
            "kes": row["kes"] or 0,
            "usd": row["usd"] or 0,
            "note": row["note"] or "",
        }
        for row in rows
    }


def apply(db) -> int:
    """Put the saved prices onto the package list the whole site reads.

    The package list is one object shared by every page and by the quote, so
    changing it here changes the price everywhere at once.
    """
    saved = overrides(db)
    changed = 0
    for package in data.PACKAGES:
        found = saved.get(package.get("variant") or "")
        if not found:
            continue
        if found["kes"]:
            package["kes"] = found["kes"]
        if found["usd"]:
            package["usd"] = found["usd"]
        package["priced_by_office"] = True
        changed += 1
    return changed


def save(db, variant: str, kes, usd, note: str = "") -> None:
    """Store a price for a trip and put it on the site at once."""
    variant = (variant or "").strip()
    if not variant:
        return
    ensure_schema(db)
    kes_value = max(0, _int(kes))
    usd_value = max(0, _int(usd))
    db.execute(
        "INSERT INTO package_price (variant, kes, usd, note) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (variant) DO UPDATE SET kes = excluded.kes, "
        "usd = excluded.usd, note = excluded.note, updated_at = now()",
        (variant, kes_value, usd_value, (note or "").strip()[:300]),
    )
    for package in data.PACKAGES:
        if package.get("variant") == variant:
            if kes_value:
                package["kes"] = kes_value
            if usd_value:
                package["usd"] = usd_value
            package["priced_by_office"] = True
