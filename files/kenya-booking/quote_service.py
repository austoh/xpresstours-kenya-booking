"""Bridge between the Flask booking site and the PostgreSQL quote engine.

``pricing.build_quote`` does the arithmetic; this module adapts it to the site:

* it maps a ``data.PACKAGES`` entry to its rate-plan variant and turns the
  form's date, party and residency into engine arguments;
* it converts the engine's minor-unit money into major units and a shape Jinja
  can render;
* it never raises at the site. If PostgreSQL is unreachable, ``DATABASE_URL`` is
  unset, or the trip has no rate plan, it returns ``None`` and the booking form
  falls back to the flat "from" price it showed before. A pricing problem the
  engine *can* name comes back as ``{"error": {...}}`` so the page can say why.

Configuration: ``DATABASE_URL`` (read at call time, so ``.env`` is honoured).
The database is the one built from ``db/schema.sql`` plus the seed files.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from typing import Any

try:  # the engine is pure Python; keep the site importable without it
    import pricing
except ImportError:  # pragma: no cover
    pricing = None

try:
    import psycopg
except ImportError:  # pragma: no cover
    psycopg = None

# The booking form asks how many children, not their ages. Everyone under 12 is
# quoted at the child rate, which is how the site's "from" prices were built.
CHILD_AGE_YEARS = 8

CONNECT_TIMEOUT_SECONDS = 3


class EngineUnavailable(RuntimeError):
    """The quote engine could not be reached (down, wrong DSN, no psycopg)."""


def dsn() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def enabled() -> bool:
    return bool(dsn()) and pricing is not None and psycopg is not None


def engine_status() -> str:
    """One line for the admin/team page explaining why quotes are off."""
    if not dsn():
        return "not configured (set DATABASE_URL)"
    if pricing is None:
        return "pricing.py not importable"
    if psycopg is None:
        return "psycopg not installed"
    return "on"


def build(
    package: dict[str, Any] | None,
    travel_date: date | None,
    adults: int,
    children: int,
    residency: str,
    promo_code: str | None = None,
) -> dict[str, Any] | None:
    """Itemised quote for a package, or None when the engine cannot help."""
    if not enabled() or package is None or travel_date is None:
        return None

    variant = package.get("variant")
    if not variant:
        return None

    nights = int(package.get("nights") or 0)
    check_out = travel_date + timedelta(days=nights) if nights else None
    tier = "NON_RESIDENT" if residency == "international" else "RESIDENT"

    try:
        with psycopg.connect(dsn(), connect_timeout=CONNECT_TIMEOUT_SECONDS) as conn:
            quote = pricing.build_quote(
                conn,
                variant_code=variant,
                check_in=travel_date,
                check_out=check_out,
                residency_tier=tier,
                adults=max(int(adults), 1),
                children_ages=[CHILD_AGE_YEARS] * max(int(children), 0),
                promo_code=promo_code,
            )
        result = view(quote)
        # The raw engine quote travels with the view so the booking step can
        # claim the promo redemption (§6.6) without re-pricing the trip.
        result["raw"] = quote
        return result
    except pricing.PricingError as exc:
        # A named problem (date outside the calendar, no rate plan, …): let the
        # page say so instead of pretending it has a price.
        return {"error": exc.as_problem()}
    except Exception as exc:  # unset/broken database, network, permissions
        return {"error": {"code": "ENGINE_UNAVAILABLE", "detail": str(exc)[:200]}}


def view(quote: dict[str, Any]) -> dict[str, Any]:
    """Template-friendly quote: money in major units, in reading order."""

    def major(amount: int | None) -> float:
        return 0.0 if amount is None else amount / 100

    totals = quote["totals"]
    lines = [
        {
            "type": line["type"],
            "label": line["label"],
            "quantity": line["quantity"],
            "unit": major(line["unit"]["amount"]),
            "amount": major(line["amount"]["amount"]),
            "settlement": line.get("settlement"),
        }
        for line in quote["lines"]
    ]
    return {
        "reference": quote["reference"],
        "currency": quote["currency"],
        "residency_tier": quote["residency_tier"],
        "package": quote["package"],
        "stay": quote["stay"],
        "party": quote["party"],
        "seasons": quote["seasons"],
        "fees_mode": quote["fees_mode"],
        "promo": quote.get("promo"),
        "lines": lines,
        "totals": {
            "subtotal": major(totals["subtotal"]["amount"]),
            "discount": major(totals["discount"]["amount"]),
            "total": major(totals["total"]["amount"]),
            "deposit": major(totals["deposit"]["amount"]),
            "balance": major(totals["balance"]["amount"]),
            "balance_due_at": totals["balance_due_at"],
        },
        "payment": quote["payment"],
    }


def parse_date(text: str | None) -> date | None:
    """'2026-07-14' -> date, or None when the form value is missing/invalid."""
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None
