"""The trip builder: a budget goes in, a plan comes out.

The guest says where they want to go, when, how many people and what they can
spend. This module prices every trip we sell for those dates through the quote
engine, keeps the ones that fit the budget, and turns the best one into a day by
day plan with the 30% deposit on it.

Nothing here invents a number: a plan exists only when the engine returns a
price for that trip on that date. When nothing fits, the guest is told, and is
shown the cheapest trip and how far over the budget it is.
"""

from __future__ import annotations

from datetime import date, timedelta


def _money(value: float, currency: str = "KES") -> str:
    symbol = {"KES": "KES ", "USD": "US$", "EUR": "€"}.get(currency, currency + " ")
    return f"{symbol}{value:,.0f}"


def _nights(package: dict) -> int:
    try:
        return max(int(package.get("nights") or 1), 1)
    except (TypeError, ValueError):
        return 1


def itinerary(package: dict, day: date) -> list[dict]:
    """The trip, day by day, from the highlights the trip already carries.

    The first day is the journey in and the last is the journey home, so the
    middle days are what the guest actually does.
    """
    nights = _nights(package)
    highlights = [h for h in (package.get("highlights") or []) if h]
    place = package.get("name") or "your destination"
    days = [
        {
            "label": "Day 1",
            "date": day,
            "title": f"Arrive — {place}",
            "detail": (
                "We meet you at the airport or airstrip and drive you to your "
                "stay. The rest of the day is yours: settle in, eat, and watch "
                "the light go."
            ),
        }
    ]
    # A three day, two night trip is: the day you arrive, one full day, and the
    # day you fly home. The nights in between are the days on the ground.
    for index in range(nights - 1):
        detail = highlights[index % len(highlights)] if highlights else ""
        title = detail.split("(")[0].strip() if detail else f"Day in {place}"
        days.append(
            {
                "label": f"Day {index + 2}",
                "date": day + timedelta(days=index + 1),
                "title": title or f"Day in {place}",
                "detail": detail or "A full day on the trip, planned around your pace.",
            }
        )
    days.append(
        {
            "label": f"Day {nights + 1}",
            "date": day + timedelta(days=nights),
            "title": "Home",
            "detail": "Breakfast, then the transfer back to the airport or airstrip.",
        }
    )
    return days


def plan(
    packages: list[dict],
    price,
    day: date,
    adults: int,
    budget: float,
    place: str = "",
    children: int = 0,
    deposit_rate: float = 0.30,
) -> dict:
    """Price every trip, keep what fits the budget, and build the best one.

    ``price(package, day, adults, children)`` returns the engine's view for that
    trip, or None when the engine cannot price it.
    """
    wanted = (place or "").strip().lower()
    options = []
    for package in packages:
        if wanted and wanted not in " ".join(
            [package.get("slug", ""), package.get("name", ""), package.get("region", "")]
        ).lower():
            continue
        view = price(package, day, adults, children)
        if not view or not view.get("lines"):
            continue
        totals = view.get("totals") or {}
        try:
            total = float(totals.get("total") or 0)
        except (TypeError, ValueError):
            continue
        if total <= 0:
            continue
        currency = view.get("currency") or "KES"
        deposit = totals.get("deposit")
        deposit = float(deposit) if deposit not in (None, "") else total * deposit_rate
        options.append(
            {
                "package": package,
                "total": total,
                "currency": currency,
                "deposit": deposit,
                "balance": total - deposit,
                "nights": _nights(package),
                "per_person": total / max(adults, 1),
                "within": total <= budget if budget else False,
            }
        )

    fits = [o for o in options if o["within"]]
    fits.sort(key=lambda o: (-o["total"], -o["nights"]))
    cheap = sorted(options, key=lambda o: o["total"])[:3]

    chosen = fits[0] if fits else None
    over = None
    if chosen is None and options:
        nearest = min(options, key=lambda o: o["total"])
        over = nearest["total"] - budget if budget else None

    result = {
        "asked": budget,
        "checked": len(options),
        "fits": fits,
        "cheapest": cheap,
        "chosen": chosen,
        "over_by": over,
        "itinerary": [],
        "deposit_rate": deposit_rate,
        "day": day,
        "adults": adults,
    }
    if chosen:
        result["itinerary"] = itinerary(chosen["package"], day)
        result["highlights"] = [h for h in (chosen["package"].get("highlights") or []) if h]
        result["deposit_share"] = int(round(deposit_rate * 100))
        result["total_label"] = _money(chosen["total"], chosen["currency"])
        result["deposit_label"] = _money(chosen["deposit"], chosen["currency"])
        result["balance_label"] = _money(chosen["balance"], chosen["currency"])
        result["per_person_label"] = _money(chosen["per_person"], chosen["currency"])
        result["left_over_label"] = _money(budget - chosen["total"], chosen["currency"]) if budget else ""
    return result
