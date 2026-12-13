"""Domestic flights and SGR seats: where the guest is, which airport, the fare, our fee.

Three questions decide a ticket price, and the guest rarely knows any of them:
which airport is actually nearest, which carriers fly from it, and what the seat
costs today. This module answers the first two from a table we maintain, and the
third from the fares we last checked with each carrier.

Fares here were read off the carrier's own published price in November 2026 and
carry that date. Airline fares move with demand and the booking classes they
release, so nothing here is a quote: the desk reconfirms the exact fare on the
carrier's system before a ticket is issued, and the guest approves it before any
money is taken. Where we hold no current fare the row says "fare confirmed on
request" rather than inventing a number.

Our fee is separate and named on every line, the same way the rest of the site
handles tickets: the face fare is passed through at cost, and the fee is what we
charge for finding the seat, holding it and rebooking it if plans move.
"""

from __future__ import annotations

import math

import air_routes

UPDATED = "November 2026"

# What we charge per ticket, on top of the carrier's fare. Kept as one figure per
# service so the guest can see it, and the desk can change it in one place. The
# full list, by kind of seat, lives in ``air_routes.FEES``; this is the domestic
# default the older rows fall back to.
FLIGHT_FEE = air_routes.FEES["domestic"]
SGR_FEES = {"Economy": 300, "First class": 700, "Premium": 1_000}

# ---------------------------------------------------------------------------
# The airports and airstrips we book into. "kind" matters to the guest: a jet
# needs a runway, a safari camp needs a strip, and 15 kg soft bags are the rule
# on the light aircraft.
AIRPORTS = {
    "NBO": {"name": "Jomo Kenyatta International", "short": "JKIA", "kind": "airport",
            "city": "Nairobi", "note": "Jets to Mombasa, Kisumu, Eldoret, Malindi and Lamu."},
    "WIL": {"name": "Wilson Airport", "short": "Wilson", "kind": "airport",
            "city": "Nairobi", "note": "Light aircraft to the Mara, Amboseli, Samburu, Lamu and Diani."},
    "MBA": {"name": "Moi International", "short": "Moi Intl", "kind": "airport",
            "city": "Mombasa", "note": "The coast's jet airport, 20 minutes from the island."},
    "UKA": {"name": "Ukunda Airstrip", "short": "Ukunda", "kind": "airstrip",
            "city": "Diani", "note": "Ten minutes from the Diani hotels."},
    "MYD": {"name": "Malindi Airport", "short": "Malindi", "kind": "airport",
            "city": "Malindi", "note": "Also serves Watamu, about 30 minutes away."},
    "LAU": {"name": "Manda Airport", "short": "Manda", "kind": "airstrip",
            "city": "Lamu", "note": "On Manda island; a boat crosses to Lamu town."},
    "KIS": {"name": "Kisumu International", "short": "Kisumu", "kind": "airport",
            "city": "Kisumu", "note": "The lake gateway."},
    "EDL": {"name": "Eldoret International", "short": "Eldoret", "kind": "airport",
            "city": "Eldoret", "note": "The highland gateway."},
    "NUU": {"name": "Nakuru Airport", "short": "Nakuru", "kind": "airstrip",
            "city": "Nakuru", "note": "Charter and private aircraft only."},
    "NYK": {"name": "Nanyuki Airstrip", "short": "Nanyuki", "kind": "airstrip",
            "city": "Nanyuki", "note": "For Laikipia and Mount Kenya camps."},
    "UAS": {"name": "Samburu Airstrip", "short": "Samburu", "kind": "airstrip",
            "city": "Samburu", "note": "Buffalo Springs, for the Samburu reserves."},
    "ASV": {"name": "Amboseli Airstrip", "short": "Amboseli", "kind": "airstrip",
            "city": "Amboseli", "note": "Empusel, inside the park."},
    "OLX": {"name": "Ol Kiombo Airstrip", "short": "Ol Kiombo", "kind": "airstrip",
            "city": "Maasai Mara", "note": "The central Mara strips; camps meet the flight."},
    "MRE": {"name": "Mara Serena Airstrip", "short": "Mara Serena", "kind": "airstrip",
            "city": "Maasai Mara", "note": "The western Mara, closest to the Serena and the escarpment."},
    "Voi": {"name": "Voi Airstrip", "short": "Voi", "kind": "airstrip",
            "city": "Voi", "note": "For Tsavo East and the Voi hotels."},
    "LKG": {"name": "Lodwar Airport", "short": "Lodwar", "kind": "airstrip",
            "city": "Lodwar", "note": "Turkana."},
    "KTL": {"name": "Kitale Airport", "short": "Kitale", "kind": "airstrip",
            "city": "Kitale", "note": "Trans Nzoia and the Cherangani hills."},
    "IRS": {"name": "Isiolo Airport", "short": "Isiolo", "kind": "airstrip",
            "city": "Isiolo", "note": "The northern gateway."},
}

# ---------------------------------------------------------------------------
# Where the guest is. "nearest" is the strip physically closest — often
# charter-only. "gateway" is the airport with scheduled seats they will actually
# fly from, which is the one a booking desk should be recommending. Both are
# shown, with the distance, so nobody drives past Wilson to sit at JKIA.
PLACES = [
    {"slug": "nairobi-cbd", "label": "Nairobi — city centre, Westlands, Kilimani", "county": "Nairobi",
     "nearest": "WIL", "gateway": "NBO", "km": 18, "minutes": 35,
     "note": "Wilson is closer for safari flights; JKIA has the jets."},
    {"slug": "nairobi-south", "label": "Nairobi — Karen, Langata, Rongai", "county": "Nairobi",
     "nearest": "WIL", "gateway": "WIL", "km": 14, "minutes": 25,
     "note": "Wilson is the closest airport; JKIA is another 25 minutes for jets."},
    {"slug": "nairobi-east", "label": "Nairobi — Eastlands, Embakasi, Thika road", "county": "Nairobi",
     "nearest": "NBO", "gateway": "NBO", "km": 12, "minutes": 25,
     "note": "JKIA is on your doorstep; Wilson is 20 minutes across town."},
    {"slug": "mombasa", "label": "Mombasa — island, Nyali, Bamburi", "county": "Mombasa",
     "nearest": "MBA", "gateway": "MBA", "km": 14, "minutes": 30, "note": ""},
    {"slug": "diani", "label": "Diani, Ukunda, Msambweni", "county": "Kwale",
     "nearest": "UKA", "gateway": "UKA", "km": 4, "minutes": 10, "note": ""},
    {"slug": "malindi", "label": "Malindi, Watamu, Kilifi", "county": "Kilifi",
     "nearest": "MYD", "gateway": "MYD", "km": 6, "minutes": 15,
     "note": "Watamu guests are about 35 minutes from the airport."},
    {"slug": "lamu", "label": "Lamu, Shela, Manda", "county": "Lamu",
     "nearest": "LAU", "gateway": "LAU", "km": 2, "minutes": 10,
     "note": "The flight lands on Manda; a boat meets it for the town."},
    {"slug": "naivasha", "label": "Naivasha, Gilgil, Kinangop", "county": "Nakuru",
     "nearest": "NUU", "gateway": "WIL", "km": 90, "minutes": 100,
     "note": "The local strip takes charters only, so scheduled seats leave from Wilson."},
    {"slug": "nakuru", "label": "Nakuru, Njoro, Elementaita", "county": "Nakuru",
     "nearest": "NUU", "gateway": "NUU", "km": 8, "minutes": 20,
     "note": "Nakuru takes charter aircraft; scheduled seats go from Wilson or JKIA."},
    {"slug": "nanyuki", "label": "Nanyuki, Naro Moru, Timau", "county": "Laikipia",
     "nearest": "NYK", "gateway": "NYK", "km": 6, "minutes": 15, "note": ""},
    {"slug": "samburu", "label": "Samburu, Buffalo Springs, Shaba", "county": "Samburu",
     "nearest": "UAS", "gateway": "UAS", "km": 6, "minutes": 15, "note": ""},
    {"slug": "amboseli", "label": "Amboseli, Kimana, Loitokitok", "county": "Kajiado",
     "nearest": "ASV", "gateway": "ASV", "km": 10, "minutes": 25, "note": ""},
    {"slug": "mara", "label": "Maasai Mara — Talek, Sekenani, Olare", "county": "Narok",
     "nearest": "OLX", "gateway": "OLX", "km": 12, "minutes": 30,
     "note": "Your camp's strip decides the flight; we match it before booking."},
    {"slug": "tsavo", "label": "Tsavo, Voi, Manyani", "county": "Taita Taveta",
     "nearest": "Voi", "gateway": "Voi", "km": 5, "minutes": 15, "note": ""},
    {"slug": "kisumu", "label": "Kisumu, Siaya, Bondo", "county": "Kisumu",
     "nearest": "KIS", "gateway": "KIS", "km": 8, "minutes": 20, "note": ""},
    {"slug": "eldoret", "label": "Eldoret, Iten, Kapsabet", "county": "Uasin Gishu",
     "nearest": "EDL", "gateway": "EDL", "km": 12, "minutes": 25, "note": ""},
    {"slug": "kitale", "label": "Kitale, Trans Nzoia", "county": "Trans Nzoia",
     "nearest": "KTL", "gateway": "EDL", "km": 70, "minutes": 85,
     "note": "Kitale's strip is charter-only; scheduled seats are from Eldoret."},
    {"slug": "lodwar", "label": "Lodwar, Turkana", "county": "Turkana",
     "nearest": "LKG", "gateway": "LKG", "km": 5, "minutes": 15, "note": ""},
    {"slug": "isiolo", "label": "Isiolo, Meru, Lewa", "county": "Isiolo",
     "nearest": "IRS", "gateway": "IRS", "km": 6, "minutes": 15,
     "note": "Lewa and Meru camps often use their own strips; tell us which."},
]
PLACE_BY_SLUG = {p["slug"]: p for p in PLACES}


def _area(place: dict) -> str:
    """The neighbourhoods inside a place, without its county repeated."""
    label = place["label"]
    tail = label.split(" — ", 1)[1] if " — " in label else label
    return tail[:1].upper() + tail[1:]


def county_groups() -> list[tuple[str, list[dict]]]:
    """The places grouped by county, for the \"starting from\" picker.

    A flat list of nineteen towns makes a guest hunt for their own; grouped by
    county it reads like the map they know, and each option names the
    neighbourhoods inside it ("Langata, Karen, Rongai") because "Nairobi" on
    its own does not say which side of the city they are driving from.
    """
    order: list[str] = []
    buckets: dict[str, list[dict]] = {}
    for place in PLACES:
        county = place.get("county") or "Kenya"
        if county not in buckets:
            order.append(county)
            buckets[county] = []
        buckets[county].append({**place, "area": _area(place)})
    return [(county, buckets[county]) for county in order]

# ---------------------------------------------------------------------------
# The carriers, with a line on what each one is actually good at. Jambojet is
# the low-cost arm of Kenya Airways and the one most guests mean by "the local
# airline"; the rest cover hills, coast and safari strips.
AIRLINES = {
    "Jambojet": "Kenya Airways' low-cost carrier — the cheapest jets to Mombasa, Kisumu, Eldoret and Lamu. Bags are extra on the lowest fares.",
    "Kenya Airways": "Full service on the same jets, with a bag and a meal in the fare. Worth it when the Jambojet add-ons close the gap.",
    "Fly540": "Small turboprops to the coast, Kisumu, Eldoret and Lodwar. Fewer departures, sometimes the only seat on a Sunday.",
    "Skyward Express": "Turboprops from Wilson to Lamu, Malindi and the coast; reliable on the routes the jets skip.",
    "Safarilink": "The busiest safari operator: daily Wilson departures to the Mara, Amboseli, Samburu, Lamu and Diani.",
    "AirKenya": "The oldest safari operator, with the deepest Mara and Amboseli strip network.",
    "Mombasa Air Safari": "A second seat into the Mara and Amboseli when the others are full. Watch the fuel surcharge.",
}

# ---------------------------------------------------------------------------
# Seats we sell. "fare" is the carrier's published one-way fare per person, in
# shillings, as last checked; None means we hold no current figure and the guest
# is told the fare is confirmed when we ticket. Never guess a number here.
ROUTES = [
    # Nairobi JKIA
    {"from": "NBO", "to": "MBA", "airline": "Jambojet", "fare": 8_000, "note": "About an hour; the 06:00 and 18:00 are the cheap ones."},
    {"from": "NBO", "to": "MBA", "airline": "Kenya Airways", "fare": None, "note": "Bag and meal included."},
    {"from": "NBO", "to": "MBA", "airline": "Fly540", "fare": None, "note": "Turboprop, usually the quietest cabin."},
    {"from": "NBO", "to": "KIS", "airline": "Jambojet", "fare": None},
    {"from": "NBO", "to": "KIS", "airline": "Kenya Airways", "fare": None},
    {"from": "NBO", "to": "KIS", "airline": "Fly540", "fare": None},
    {"from": "NBO", "to": "EDL", "airline": "Jambojet", "fare": None},
    {"from": "NBO", "to": "EDL", "airline": "Kenya Airways", "fare": None},
    {"from": "NBO", "to": "MYD", "airline": "Jambojet", "fare": None},
    {"from": "NBO", "to": "MYD", "airline": "Fly540", "fare": None},
    {"from": "NBO", "to": "LAU", "airline": "Jambojet", "fare": None, "note": "Seasonal — not every day of the week."},
    {"from": "NBO", "to": "UKA", "airline": "Jambojet", "fare": None, "note": "Lands at Ukunda, ten minutes from Diani."},
    {"from": "NBO", "to": "LKG", "airline": "Fly540", "fare": None},
    # Nairobi Wilson — the safari side
    {"from": "WIL", "to": "OLX", "airline": "AirKenya", "fare": 26_000, "note": "15 kg soft bag; the camp meets the flight."},
    {"from": "WIL", "to": "OLX", "airline": "Safarilink", "fare": 33_800, "note": "Most departures, and the strips the camps default to."},
    {"from": "WIL", "to": "OLX", "airline": "Mombasa Air Safari", "fare": 28_600, "note": "Fare plus a fuel surcharge at some times of year."},
    {"from": "WIL", "to": "MRE", "airline": "Safarilink", "fare": None},
    {"from": "WIL", "to": "ASV", "airline": "AirKenya", "fare": None},
    {"from": "WIL", "to": "ASV", "airline": "Safarilink", "fare": None},
    {"from": "WIL", "to": "UAS", "airline": "Safarilink", "fare": None},
    {"from": "WIL", "to": "NYK", "airline": "Safarilink", "fare": None},
    {"from": "WIL", "to": "LAU", "airline": "Skyward Express", "fare": None},
    {"from": "WIL", "to": "LAU", "airline": "Safarilink", "fare": None},
    {"from": "WIL", "to": "UKA", "airline": "Safarilink", "fare": None},
    {"from": "WIL", "to": "MYD", "airline": "Safarilink", "fare": None},
    {"from": "WIL", "to": "Voi", "airline": "Safarilink", "fare": None},
    # The coast back to Nairobi, and the coast's own strips
    {"from": "MBA", "to": "NBO", "airline": "Jambojet", "fare": 8_000},
    {"from": "MBA", "to": "NBO", "airline": "Kenya Airways", "fare": None},
    {"from": "MBA", "to": "LAU", "airline": "Fly540", "fare": None},
    {"from": "MBA", "to": "MYD", "airline": "Fly540", "fare": None},
    {"from": "UKA", "to": "WIL", "airline": "Safarilink", "fare": None},
    {"from": "UKA", "to": "NBO", "airline": "Jambojet", "fare": None},
    {"from": "MYD", "to": "NBO", "airline": "Jambojet", "fare": None},
    {"from": "MYD", "to": "NBO", "airline": "Fly540", "fare": None},
    {"from": "LAU", "to": "NBO", "airline": "Jambojet", "fare": None},
    {"from": "LAU", "to": "WIL", "airline": "Skyward Express", "fare": None},
    {"from": "LAU", "to": "WIL", "airline": "Safarilink", "fare": None},
    # Up country
    {"from": "KIS", "to": "NBO", "airline": "Jambojet", "fare": None},
    {"from": "KIS", "to": "NBO", "airline": "Kenya Airways", "fare": None},
    {"from": "EDL", "to": "NBO", "airline": "Jambojet", "fare": None},
    {"from": "EDL", "to": "NBO", "airline": "Kenya Airways", "fare": None},
    {"from": "LKG", "to": "NBO", "airline": "Fly540", "fare": None},
]

# The full domestic network — every jet airport, up-country field and safari
# strip, with the return legs, plus the international seats from JKIA. Kept in
# ``air_routes.py`` so the data can grow without touching this logic.
AIRPORTS.update(air_routes.EXTRA_AIRPORTS)
# A route written in both places keeps the newer row: it carries the fee that
# belongs to that kind of seat, which the older rows do not.
_NEW = {(r["from"], r["to"], r["airline"]) for r in air_routes.EXTRA_ROUTES}
ROUTES[:] = [r for r in ROUTES if (r["from"], r["to"], r["airline"]) not in _NEW]
ROUTES.extend(air_routes.EXTRA_ROUTES)


def flights_to(slug: str):
    """Seats from Nairobi to the airports that serve ``slug``, priced.

    Used by the step-by-step builder: the guest has already said where they are
    going, so this is the short list of flights that land there, cheapest first.
    """
    spot = place(slug)
    if spot is None:
        return []
    codes = {spot["gateway"], spot["nearest"]}
    rows, seen = [], set()
    for row in ROUTES:
        if row["from"] not in ("NBO", "WIL") or row["to"] not in codes:
            continue
        key = (row["from"], row["to"], row["airline"])
        if key in seen:
            continue
        seen.add(key)
        rows.append(_priced(row))
    rows.sort(key=lambda r: (r["total"] is None, r["total"] or 0))
    return rows


def international_rows():
    """Every international seat we sell, priced where we hold a fare."""
    rows = [_priced(row) for row in air_routes.INTERNATIONAL_ROUTES]
    rows.sort(key=lambda r: (r["total"] is None, r["to_name"]))
    return rows


def route_ticket(code: str):
    """One seat by its form value ``from:to:airline``, priced with our fee."""
    return flight_ticket(code)


# ---------------------------------------------------------------------------
# The train. Kenya Railways runs the Madaraka Express; the three classes below
# are the seats we sell, priced as face fare plus our named seat fee.
SGR_CLASSES = [
    {"name": "Economy", "face": 1_500,
     "note": "Air-conditioned, reserved seat, 5–6 hours. The best value on the line."},
    {"name": "First class", "face": 4_500,
     "note": "Wider seat, quieter carriage, more luggage room. The one most guests upgrade to."},
    {"name": "Premium", "face": 12_000,
     "note": "The lounge class, with a return fare that Kenya Railways discounts."},
]


# The trip pages and the map name places slightly differently; both have to
# reach the same airports, or a Mara booking offers no Mara flight.
PLACE_ALIASES = {
    "maasai-mara": "mara",
    "diani-mombasa": "diani",
    "mount-kenya-laikipia": "nanyuki",
    "nakuru-naivasha": "naivasha",
    "nairobi": "nairobi-cbd",
    "tsavo": "tsavo",
    "samburu": "samburu",
    "amboseli": "amboseli",
    "mombasa": "mombasa",
    "lamu": "lamu",
    "kisumu": "kisumu",
    "eldoret": "eldoret",
}


def place(slug: str):
    return PLACE_BY_SLUG.get(PLACE_ALIASES.get(slug or "", slug or ""))


def airport(code: str):
    return AIRPORTS.get(code or "")


def _route_rows(code: str):
    """Every published leg touching ``code``, pointed away from where the guest is.

    A guest standing in the Mara wants the flight *out* to Wilson, which is the
    same one-way seat sold in the other direction. The leg is reversed for
    display; the carrier's fare is the published fare for that leg.
    """
    rows = []
    for row in ROUTES:
        if row["from"] == code:
            rows.append(row)
        elif row["to"] == code:
            rows.append({**row, "from": row["to"], "to": row["from"]})
    return rows


def _priced(row):
    """One route with its shilling fare, our fee, and the total a guest pays.

    A carrier that publishes in dollars is converted at the rate the site holds
    for the day, rounded up to the next hundred shillings, so the number follows
    the currency instead of being typed once and left to drift.
    """
    fare = row.get("fare")
    fee = int(row.get("fee") or FLIGHT_FEE)
    rate, day = (None, "")
    if not fare and row.get("usd"):
        rate, day = air_routes.fx_rate()
        fare = int(math.ceil(float(row["usd"]) * rate / 100.0 - 1e-9) * 100)
    return {
        **row,
        "fare": fare,
        "to_name": AIRPORTS[row["to"]]["city"],
        "to_stop": AIRPORTS[row["to"]]["name"],
        "from_name": AIRPORTS[row["from"]]["city"],
        "from_stop": AIRPORTS[row["from"]]["name"],
        "fee": fee,
        "total": (fare + fee) if fare else None,
        "checked": (day or UPDATED) if fare else None,
        "rate": rate,
        "usd": row.get("usd"),
    }


def destinations_for(*codes):
    """Places a guest starting at these airports can fly to, once each.

    Used to offer a destination picker: a live fare search needs one route, and
    the guest is the one who knows where they are going.
    """
    found = {}
    for code in codes:
        for row in _route_rows(code):
            found.setdefault(
                row["to"],
                {
                    "code": row["to"],
                    "name": AIRPORTS[row["to"]]["city"],
                    "airport": AIRPORTS[row["to"]]["short"],
                },
            )
    return sorted(found.values(), key=lambda d: d["name"])


def live_code(offer: dict, origin: str, destination: str) -> str:
    """The form value for one live offer, so the desk can see exactly what was held."""
    return "|".join(
        [
            "LIVE",
            origin,
            destination,
            str(offer.get("id") or ""),
            str(offer.get("airline") or ""),
            str(offer.get("flight") or ""),
            str(offer.get("dep") or ""),
            f"{float(offer.get('total') or 0):.2f}",
            str(offer.get("currency") or "KES"),
            str(offer.get("seats") if offer.get("seats") is not None else ""),
            str(offer.get("expires") or ""),
        ]
    )


def live_ticket(code: str):
    """Parse a live-offer form value back into its parts, priced with our fee."""
    if not (code or "").startswith("LIVE|"):
        return None
    parts = code.split("|", 10)
    if len(parts) != 11:
        return None
    try:
        fare = float(parts[7])
    except ValueError:
        return None
    currency = parts[8] or "KES"
    # Our fee is a shilling amount, so it is only added where the airline quotes
    # in shillings; a foreign-currency fare is passed through untouched and the
    # shilling total is confirmed at ticketing.
    fee = FLIGHT_FEE if currency == "KES" else 0
    return {
        "origin": parts[1],
        "destination": parts[2],
        "id": parts[3],
        "airline": parts[4],
        "flight": parts[5],
        "dep": parts[6],
        "fare": fare,
        "currency": currency,
        "seats": parts[9],
        "expires": parts[10],
        "fee": fee,
        "total": round(fare + fee),
    }


def flights_for(origin_slug: str):
    """Everything a guest standing in ``origin_slug`` can actually book.

    Returns the nearest strip, the airport with scheduled seats, and the priced
    rows from the gateway (plus the nearest strip when it is a different, charter
    airport). Unknown places return an empty view rather than an error.
    """
    spot = place(origin_slug)
    if spot is None:
        return None
    codes = [spot["gateway"]]
    if spot["nearest"] != spot["gateway"]:
        codes.append(spot["nearest"])
    rows, seen = [], set()
    for code in codes:
        for row in _route_rows(code):
            key = (row["from"], row["to"], row["airline"])
            if key in seen:
                continue
            seen.add(key)
            rows.append(_priced(row))
    rows.sort(key=lambda r: (r["fare"] is None, r["total"] or 0))
    return {
        "place": spot,
        "nearest": airport(spot["nearest"]),
        "nearest_code": spot["nearest"],
        "gateway": airport(spot["gateway"]),
        "gateway_code": spot["gateway"],
        "rows": rows,
    }


def flight_ticket(code: str):
    """One flight row by its stable code (``from:to:airline``), priced.

    The code carries the direction the guest actually sees, so a reversed leg
    (Mara to Wilson) resolves to the same published seat flown that way.
    """
    try:
        origin, dest, airline = code.split(":", 2)
    except (AttributeError, ValueError):
        return None
    for row in ROUTES:
        if (row["from"], row["to"], row["airline"]) == (origin, dest, airline):
            return _priced(row)
        if (row["to"], row["from"], row["airline"]) == (origin, dest, airline):
            return _priced({**row, "from": row["to"], "to": row["from"]})
    for row in air_routes.INTERNATIONAL_ROUTES:
        if (row["from"], row["to"], row["airline"]) == (origin, dest, airline):
            return _priced(row)
        if (row["to"], row["from"], row["airline"]) == (origin, dest, airline):
            return _priced({**row, "from": row["to"], "to": row["from"]})
    return None


def sgr_for(origin_slug: str):
    """The train options for someone leaving ``origin_slug``'s side of the line."""
    spot = place(origin_slug)
    coast = {"mombasa", "diani", "malindi", "lamu"}
    if spot and spot["slug"] in coast:
        direction = "Mombasa → Nairobi"
        terminal = "Mombasa Terminus, Miritini"
        other = "Nairobi Terminus, Syokimau"
    else:
        direction = "Nairobi → Mombasa"
        terminal = "Nairobi Terminus, Syokimau"
        other = "Mombasa Terminus, Miritini"
    rows = [
        {**row, "fee": SGR_FEES[row["name"]], "total": row["face"] + SGR_FEES[row["name"]]}
        for row in SGR_CLASSES
    ]
    return {
        "place": spot,
        "direction": direction,
        "from_terminal": terminal,
        "to_terminal": other,
        "rows": rows,
        "checked": UPDATED,
    }


def sgr_ticket(name: str):
    for row in SGR_CLASSES:
        if row["name"] == name:
            fee = SGR_FEES[name]
            return {"name": name, "face": row["face"], "fee": fee, "total": row["face"] + fee}
    return None
