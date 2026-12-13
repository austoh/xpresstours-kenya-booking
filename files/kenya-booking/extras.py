"""Optional extras: the balloon, the village visit, a game drive, a transfer.

Each extra is priced from our own rate book, never from the property's page. A
figure is written here only when the price book holds one, with the day it was
checked; an extra the camps price themselves is listed with no figure and the
bill says plainly that it is confirmed before any money is taken. That way the
guest can ask for the balloon on the same form, and nobody invents a number to
fill the line.

Prices are in shillings. ``per`` says how the figure is charged: ``person``
multiplies by the party (children at the child rate where we hold one), and
``vehicle`` is charged once however many travel.
"""

from __future__ import annotations

# Checked against the price book on this day.
CHECKED = "3 December 2026"

EXTRAS = [
    {
        "slug": "balloon",
        "name": "Sunrise balloon safari",
        "detail": (
            "An hour over the Mara at first light, then a bush breakfast where you "
            "land. The camp holds the seats and the flight is weather dependent."
        ),
        "places": ("maasai-mara",),
        "per": "person",
        "adult": 65_000,
        "child": 65_000,
        # Kenyan guests pay the camp's resident fare, which is much lower.
        "resident": {"adult": 25_000, "child": 25_000},
        "note": "Seats are held by the camp and the flight depends on the weather. We confirm the seat before your deposit.",
    },
    {
        "slug": "village",
        "name": "Maasai village visit",
        "detail": (
            "A host family walks you through a manyatta, about two hours, with time "
            "to talk and to buy beadwork directly from the makers."
        ),
        "places": ("maasai-mara", "amboseli"),
        "per": "person",
        "adult": 3_900,
        "child": 3_900,
        "resident": {"adult": 1_500, "child": 1_500},
        "note": "Paid to the community through us, so the host family is paid once your trip is confirmed.",
    },
    {
        "slug": "nairobi-park",
        "name": "Nairobi National Park, half-day game drive",
        "detail": (
            "Four hours in the park on the edge of the city, with a driver-guide and "
            "park entry for the morning. Rhino are the usual sighting."
        ),
        "places": ("nairobi",),
        "per": "person",
        "adult": 4_000,
        "child": 2_400,
        "note": "",
    },
    {
        "slug": "transfer",
        "name": "Private airport transfer, JKIA to your hotel",
        "detail": (
            "Our own saloon and driver, up to three guests with luggage, waiting at "
            "arrivals with your name on a board."
        ),
        "places": (),
        "per": "vehicle",
        "adult": 4_000,
        "child": 0,
        "note": "",
    },
]

BY_SLUG = {extra["slug"]: extra for extra in EXTRAS}


def for_place(slug: str) -> list[dict]:
    """The extras that make sense at a place, plus the ones good anywhere."""
    out = []
    for extra in EXTRAS:
        if extra["places"] and slug not in extra["places"]:
            continue
        out.append(extra)
    return out


def chosen(slugs, place: str) -> list[dict]:
    """The extras the guest ticked that are offered at this place."""
    offered = {extra["slug"]: extra for extra in for_place(place)}
    picked = []
    for slug in slugs or []:
        extra = offered.get(slug) or BY_SLUG.get(slug)
        if extra and extra not in picked:
            picked.append(extra)
    return picked


def figures(extra: dict, residency: str = "international") -> dict:
    """The adult and child figures for this guest.

    A Kenyan guest pays the resident fare where we hold one. Where we hold no
    resident figure, the visitor figure stands for both, and the bill says so.
    """
    if residency == "resident" and extra.get("resident"):
        return extra["resident"]
    return {"adult": extra.get("adult"), "child": extra.get("child")}


def price(extra: dict, adults: int, children: int, residency: str = "international") -> float | None:
    """What this extra costs the party, or None when we hold no rate for it."""
    adult = figures(extra, residency).get("adult")
    if adult is None:
        return None
    if extra.get("per") == "vehicle":
        return float(adult)
    child = figures(extra, residency).get("child")
    amount = float(adult) * max(int(adults or 0), 0)
    if child:
        amount += float(child) * max(int(children or 0), 0)
    return amount


def label(extra: dict, adults: int, children: int, residency: str = "international") -> str:
    """The line the guest reads under the extra's name."""
    rate = figures(extra, residency)
    adult = rate.get("adult")
    if adult is None:
        return "Price confirmed with the camp before your deposit"
    if extra.get("per") == "vehicle":
        return f"One vehicle, KES {adult:,.0f}"
    child = rate.get("child")
    people = adults + children
    if child and children:
        return (
            f"{adults} adult{'s' if adults != 1 else ''} at KES {adult:,.0f} · "
            f"{children} child{'ren' if children != 1 else ''} at KES {child:,.0f}"
        )
    return f"{people} at KES {adult:,.0f} a person"
