"""Transport: what it costs us, what we charge, and who to recommend it to.

Two audiences read this file.

The booking desk (``/admin/rates``) sees the whole list: the provider, what we
pay, what we charge, what we keep and a line on when to offer it. The order is
deliberate — our own vehicles first, because that is where the company keeps
the fare and controls the day; contracted cars next; ride-hail and buses last,
because they pay us nothing and only make sense when the guest's budget leaves
no choice. Showing the cheap option last is a recommendation to the desk, not
a lie to the guest: the staff note says plainly when to offer it.

The guest (``/transport``) sees only what we actually sell, at the price we
charge, with the reason it suits them. No hidden markup goes into a train or
airline ticket: the face fare is passed through and our fee is stated.

Rates were gathered in November 2026 from the providers' own published prices
and move with season, group size and demand. ``updated`` records that date on
both pages so nobody quotes last year's number as today's.
"""

from __future__ import annotations

UPDATED = "November 2026"
CURRENCY = "KES"

# slug, label, unit line under the heading
AREAS = [
    ("airport", "Airport & city transfers", "per vehicle, one way"),
    ("coast", "Nairobi ↔ Mombasa & the coast", "per person, one way"),
    ("safari-flights", "Safari flights", "per person, one way"),
    ("international", "International flights", "per ticket"),
]
AREA_LABELS = dict((slug, label) for slug, label, _unit in AREAS)
AREA_UNITS = dict((slug, unit) for slug, _label, unit in AREAS)

# push: "first" = recommend this before anything else, "good" = offer when it
# fits, "last" = only when the guest asks for the cheapest possible.
#
# cost/sell are shillings unless the entry says otherwise; None means we do not
# sell it and earn nothing on it.
OPTIONS = [
    # ------------------------------------------------------- airport transfers
    {
        "area": "airport",
        "name": "Our saloon, our driver",
        "provider": "XpressTours fleet",
        "detail": "Up to 3 guests and luggage",
        "cost": 2000,
        "sell": 4000,
        "push": "first",
        "customer": True,
        "best_for": "Couples and solo guests who want a name board at arrivals and a driver who tracks the flight.",
        "note": "Offer this first. We keep half, control the pickup and absorb a delayed flight without charging the guest again.",
    },
    {
        "area": "airport",
        "name": "Our Noah / minivan",
        "provider": "XpressTours fleet",
        "detail": "Up to 6 guests",
        "cost": 3000,
        "sell": 6000,
        "push": "first",
        "customer": True,
        "best_for": "Families and small groups with proper luggage.",
        "note": "First choice for 4–6 guests: better margin than two sedans and nobody is split up.",
    },
    {
        "area": "airport",
        "name": "Our 14-seater Hiace",
        "provider": "XpressTours fleet",
        "detail": "Up to 13 guests",
        "cost": 6500,
        "sell": 10500,
        "push": "first",
        "customer": True,
        "best_for": "Groups arriving on one flight — one vehicle, one price, all the bags in the back.",
        "note": "Quote the whole vehicle, never per person; it is the easiest group upsell we have.",
    },
    {
        "area": "airport",
        "name": "Contracted private sedan",
        "provider": "Barguts Tours and similar",
        "detail": "Up to 4 guests",
        "cost": 2500,
        "sell": 3500,
        "push": "good",
        "customer": False,
        "best_for": "When our own cars are already out on a trip.",
        "note": "Keeps a guest we would otherwise lose; the margin is thin, so do not discount it further.",
    },
    {
        "area": "airport",
        "name": "Contracted executive Prado",
        "provider": "Gravity Vans and similar",
        "detail": "Up to 4 guests, executive",
        "cost": 12000,
        "sell": 14000,
        "push": "good",
        "customer": False,
        "best_for": "Corporate guests and VIP arrivals who ask for the upgrade.",
        "note": "Offer only when the guest raises comfort or status; it is a small margin on a big number.",
    },
    {
        "area": "airport",
        "name": "Ride-hail the guest books",
        "provider": "Bolt, Uber, Little Cab",
        "detail": "Guest pays the app directly",
        "cost": None,
        "sell": None,
        "push": "last",
        "customer": False,
        "best_for": "A confident solo traveller who would rather use an app.",
        "note": "Tell them the app names and the honest fare band (KES 1,200–2,200). We earn nothing — say so, and spend the goodwill on the safari where we do earn.",
    },
    {
        "area": "airport",
        "name": "Airport rank taxi",
        "provider": "Licensed airport taxis",
        "detail": "Guest pays the driver",
        "cost": None,
        "sell": None,
        "push": "last",
        "customer": False,
        "best_for": "A guest who walks out and negotiates on the spot.",
        "note": "No margin and no control. Give a fair band (KES 2,500–4,500) so they are not overcharged at the rank.",
    },
    # ------------------------------------------------------------- the coast
    {
        "area": "coast",
        "name": "SGR economy class",
        "provider": "Kenya Railways",
        "detail": "08:00 inter-county, 15:00 or 22:00 express",
        "cost": 1500,
        "sell": 1800,
        "push": "good",
        "customer": True,
        "best_for": "The best-value way to reach the coast: five to six hours, no road traffic.",
        "note": "Face fare plus a KES 300 seat fee, named on the invoice. Never mark the ticket up silently.",
    },
    {
        "area": "coast",
        "name": "SGR first class",
        "provider": "Kenya Railways",
        "detail": "Wider seats, quieter carriage",
        "cost": 4500,
        "sell": 5200,
        "push": "first",
        "customer": True,
        "best_for": "Guests who want the coast trip to feel like the start of the holiday, not the transport.",
        "note": "Our best upsell on this line: KES 700 more for the guest feels like a different trip, and we keep the same 700.",
    },
    {
        "area": "coast",
        "name": "SGR premium class",
        "provider": "Kenya Railways",
        "detail": "Return fare available at KES 20,000",
        "cost": 12000,
        "sell": 13000,
        "push": "good",
        "customer": True,
        "best_for": "Honeymooners and guests celebrating something.",
        "note": "Only offer with the return, where Kenya Railways discounts it — otherwise first class wins on value.",
    },
    {
        "area": "coast",
        "name": "Mash Poa economy bus",
        "provider": "Mash Poa",
        "detail": "8–10 hours by road",
        "cost": 1500,
        "sell": 1750,
        "push": "last",
        "customer": False,
        "best_for": "The tightest budget, or a night departure when the train is full.",
        "note": "Offer only when asked for the cheapest option. Say honestly that the train costs the same and takes less time.",
    },
    {
        "area": "coast",
        "name": "Mash Poa VIP bus",
        "provider": "Mash Poa",
        "detail": "Reclining seats, 8–10 hours",
        "cost": 2300,
        "sell": 2700,
        "push": "last",
        "customer": False,
        "best_for": "A guest who wants the road but not the budget seat.",
        "note": "Still slower and no more comfortable than SGR first class at nearly twice the price. Recommend the train.",
    },
    {
        "area": "coast",
        "name": "Flight to Mombasa",
        "provider": "Jambojet, Kenya Airways",
        "detail": "About one hour, JKIA–Moi International",
        "cost": 8000,
        "sell": 8800,
        "push": "good",
        "customer": True,
        "best_for": "Short trips and guests whose time is worth more than the fare.",
        "note": "Roughly 10% or a fixed KES 800 a ticket, whichever is clearer to the guest. Book 4–8 weeks out; December doubles.",
    },
    # --------------------------------------------------------- safari flights
    {
        "area": "safari-flights",
        "name": "AirKenya to the Mara",
        "provider": "AirKenya",
        "detail": "Wilson to the Mara, 15 kg soft bag",
        "cost": 26000,
        "sell": 28200,
        "push": "good",
        "customer": True,
        "best_for": "The cheapest published seat into the Mara, and a good record on the main reserve strips.",
        "note": "USD 200 one way at about 130. Quote in USD if the guest is paying by card from abroad.",
    },
    {
        "area": "safari-flights",
        "name": "Mombasa Air Safari to the Mara",
        "provider": "Mombasa Air Safari",
        "detail": "USD 200 + USD 20 fuel surcharge",
        "cost": 28600,
        "sell": 30800,
        "push": "good",
        "customer": True,
        "best_for": "A second seat when AirKenya is full — same airstrips, similar timing.",
        "note": "Remember the fuel surcharge in the quote; it is not in the headline fare.",
    },
    {
        "area": "safari-flights",
        "name": "Safarilink to the Mara",
        "provider": "Safarilink",
        "detail": "USD 260 one way / 425 return",
        "cost": 33800,
        "sell": 36000,
        "push": "good",
        "customer": True,
        "best_for": "The most departures and the conservancy strips the camps default to.",
        "note": "Offer when the camp asks for it or the guest needs a specific strip. Return fare saves the guest about USD 95.",
    },
    # ------------------------------------------------------ international
    {
        "area": "international",
        "name": "Economy via a Gulf or Addis hub",
        "provider": "Emirates, Qatar, Ethiopian",
        "detail": "One connection, usually the lowest fare",
        "cost": None,
        "sell": 1500,
        "push": "good",
        "customer": True,
        "best_for": "The lowest fare on the route, with a connection that is protected on one ticket.",
        "note": "We earn little or nothing on the fare, so charge the named KES 1,500 service fee. Do not invent a markup.",
    },
    {
        "area": "international",
        "name": "Direct flight",
        "provider": "Kenya Airways, British Airways",
        "detail": "Nonstop from Nairobi",
        "cost": None,
        "sell": 1500,
        "push": "good",
        "customer": True,
        "best_for": "Guests who would rather not connect, or are carrying safari kit.",
        "note": "Same service fee. Say plainly how much more the nonstop costs before they choose.",
    },
    {
        "area": "international",
        "name": "Business or first class",
        "provider": "Any carrier on the route",
        "detail": "Seat, baggage and lounge requests handled",
        "cost": None,
        "sell": 2000,
        "push": "good",
        "customer": True,
        "best_for": "Long-haul guests who want to arrive rested for a safari.",
        "note": "The fee is a little higher because the ticketing work is: seat maps, lounge, excess baggage. Never a percentage of a business fare.",
    },
]


def grouped(include_customer_only: bool = False):
    """Options grouped by area, in the order the desk should read them.

    ``first`` sorts above ``good`` above ``last`` so the recommended option is
    the one at the top of each block, not just the cheapest.
    """
    rank = {"first": 0, "good": 1, "last": 2}
    rows = [o for o in OPTIONS if not include_customer_only or o.get("customer")]
    rows.sort(key=lambda o: rank.get(o["push"], 3))
    groups = []
    for slug, label, unit in AREAS:
        area_rows = [o for o in rows if o["area"] == slug]
        if area_rows:
            groups.append({"slug": slug, "label": label, "unit": unit, "rows": area_rows})
    return groups


def keep(option) -> int | None:
    """What the company retains on one sale, or None when we do not sell it."""
    if option.get("cost") is None or option.get("sell") is None:
        return None
    return option["sell"] - option["cost"]


# ------------------------------------------------------------ guest fare pages
# The SGR and international-flight pages show a ticket's price: the provider's
# fare, our named fee and the total. The numbers come from the same rows the
# desk quotes from above, so a rate change can never leave a page behind.

SGR_CLASSES = [
    ("Economy", "SGR economy class", "The 08:00 inter-county, or the 15:00 and 22:00 express"),
    ("First class", "SGR first class", "Wider seats in a quieter carriage"),
    ("Premium", "SGR premium class", "The top carriage; return fares available"),
]

INTERNATIONAL_FEES = [
    ("Economy, one connection", "Economy via a Gulf or Addis hub"),
    ("Nonstop from Nairobi", "Direct flight"),
    ("Business or first class", "Business or first class"),
]


def _option(area: str, name: str) -> dict | None:
    for option in OPTIONS:
        if option["area"] == area and option["name"] == name:
            return option
    return None


def sgr_fares():
    """One row per SGR class: Kenya Railways fare, our fee, what the guest pays."""
    rows = []
    for label, name, note in SGR_CLASSES:
        option = _option("coast", name)
        if option is None or option.get("sell") is None:
            continue
        face = option.get("cost")
        rows.append(
            {
                "label": label,
                "note": note,
                "face": face,
                "fee": option["sell"] - face if face is not None else option["sell"],
                "total": option["sell"] if face is not None else None,
            }
        )
    return rows


def international_fees():
    """Our per-ticket fee on each kind of international ticket."""
    rows = []
    for label, name in INTERNATIONAL_FEES:
        option = _option("international", name)
        if option is None or option.get("sell") is None:
            continue
        rows.append(
            {
                "label": label,
                "detail": option["detail"],
                "fee": option["sell"],
            }
        )
    return rows
