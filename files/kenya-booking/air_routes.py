"""Every Kenyan airport and airstrip we book, the routes into them, and the price.

The rest of the ticket desk (``ticket_desk.py``) holds the handful of routes we
started with. This file is the full domestic network: the jet airports, the
up-country fields, and the safari strips the light aircraft use — the Mara's
eight, Amboseli, Samburu, Laikipia, Meru, Tsavo and the coast.

Two different things are stored on each route, and they are never mixed:

* ``fare`` — what the carrier charges us, in shillings, from our price book or
  the carrier's own published figure. ``usd`` is used instead when the carrier
  publishes in dollars only: the dollar figure is converted at the rate the site
  holds for that day (the Central Bank rate), so the guest sees a shilling price
  that follows the currency rather than a number we typed once.
* ``fee`` — what we charge on top for finding, holding and rebooking the seat.
  The shilling total a guest sees is ``fare + fee``, and both are printed.

Where a carrier publishes a timetable but no fare, the route is still listed and
the price says it is confirmed when we ticket. A route is never given a price we
did not read somewhere.
"""

from __future__ import annotations

UPDATED = "December 2026"

# Our fee per ticket, by the kind of seat. These come from the price book
# (Flights group): a domestic seat is KES 800, a safari seat KES 2,200, a
# nonstop international seat KES 1,500, and business or first class KES 2,000.
FEES = {
    "domestic": 800,
    "safari": 2_200,
    "international": 1_500,
    "business": 2_000,
}

# Used only if the site holds no exchange rate at all.
FALLBACK_USD = 130.0

# ---------------------------------------------------------------------------
# The fields. Keys are ours; the display name is the strip's own. Where a strip
# has no public IATA code we do not claim one.
EXTRA_AIRPORTS = {
    # ---- the Mara. Eight strips is what the camps actually use.
    "KEEKOROK": {"name": "Keekorok Airstrip", "short": "Keekorok", "kind": "airstrip",
                 "city": "Maasai Mara", "note": "The reserve's own strip, central and busy."},
    "MUSIARA": {"name": "Musiara Airstrip", "short": "Musiara", "kind": "airstrip",
                "city": "Maasai Mara", "note": "Governor's camps and the Mara River crossings."},
    "OLARE": {"name": "Olare Orok Airstrip", "short": "Olare Orok", "kind": "airstrip",
              "city": "Maasai Mara", "note": "Olare Motorogi Conservancy."},
    "MARA-N": {"name": "Mara North Airstrip", "short": "Mara North", "kind": "airstrip",
               "city": "Maasai Mara", "note": "Mara North Conservancy."},
    "NGRENDE": {"name": "Ngerende Airstrip", "short": "Ngerende", "kind": "airstrip",
                "city": "Maasai Mara", "note": "Ol Choro Oiroua, on the reserve's edge."},
    "KICHWA": {"name": "Kichwa Tembo Airstrip", "short": "Kichwa Tembo", "kind": "airstrip",
               "city": "Maasai Mara", "note": "The western Mara, under the escarpment."},
    "OLSEKI": {"name": "Ol Seki / Siana Airstrip", "short": "Ol Seki", "kind": "airstrip",
               "city": "Maasai Mara", "note": "Siana conservancy and the Ol Seki camps."},
    # ---- Amboseli
    "AMBO-MAIN": {"name": "Amboseli Main Airstrip", "short": "Amboseli Main", "kind": "airstrip",
                  "city": "Amboseli", "note": "Empusel, inside the park."},
    "KIMANA": {"name": "Kimana Airstrip", "short": "Kimana", "kind": "airstrip",
               "city": "Amboseli", "note": "The Kimana side, for the conservancies."},
    # ---- Samburu and the north
    "KALAMA": {"name": "Kalama Airstrip", "short": "Kalama", "kind": "airstrip",
               "city": "Samburu", "note": "Samburu National Reserve."},
    "SHABA": {"name": "Shaba / Sassab Airstrip", "short": "Shaba", "kind": "airstrip",
              "city": "Samburu", "note": "Shaba National Reserve."},
    "MARSABIT": {"name": "Marsabit Airstrip", "short": "Marsabit", "kind": "airstrip",
                 "city": "Marsabit", "note": "Charter and the scheduled northern service."},
    "WAJIR": {"name": "Wajir Airport", "short": "Wajir", "kind": "airport",
              "city": "Wajir", "note": "The north-east's scheduled field."},
    # ---- Laikipia, Meru, Mount Kenya
    "LEWA": {"name": "Lewa Downs Airstrip", "short": "Lewa", "kind": "airstrip",
             "city": "Lewa", "note": "Lewa Wildlife Conservancy."},
    "LOISABA": {"name": "Loisaba Airstrip", "short": "Loisaba", "kind": "airstrip",
                "city": "Laikipia", "note": "Loisaba and the northern Laikipia ranches."},
    "KAMOK": {"name": "Kamok Airstrip", "short": "Kamok", "kind": "airstrip",
              "city": "Nanyuki", "note": "Ol Pejeta Conservancy's own strip."},
    "KINNA": {"name": "Kinna Airstrip", "short": "Kinna", "kind": "airstrip",
              "city": "Meru", "note": "Meru's safari strip, for the eastern parks."},
    "MULIKA": {"name": "Mulika Airstrip", "short": "Mulika", "kind": "airstrip",
               "city": "Meru", "note": "Meru National Park."},
    # ---- Tsavo and the south-east
    "KILAGUNI": {"name": "Kilaguni Airstrip", "short": "Kilaguni", "kind": "airstrip",
                 "city": "Tsavo West", "note": "Tsavo West, next to the Kilaguni lodge."},
    "FINCH": {"name": "Finch Hattons Airstrip", "short": "Finch Hattons", "kind": "airstrip",
              "city": "Tsavo West", "note": "Inside the camp's own grounds."},
    # ---- the coast
    "VIPINGO": {"name": "Vipingo Airstrip", "short": "Vipingo", "kind": "airstrip",
                "city": "Kilifi", "note": "Vipingo Ridge, for the Kilifi side of the coast."},
    "MIGORI": {"name": "Migori Airstrip", "short": "Migori", "kind": "airstrip",
               "city": "Migori", "note": "South-west, near the lake and the Tanzanian border."},
    # ---- the west
    "KAKAMEGA": {"name": "Kakamega Airstrip", "short": "Kakamega", "kind": "airstrip",
                 "city": "Kakamega", "note": "The western forest."},
    "GARISSA": {"name": "Garissa Airport", "short": "Garissa", "kind": "airstrip",
                "city": "Garissa", "note": "The lower north-east."},
    # ---- international, reached from JKIA
    "DAR": {"name": "Julius Nyerere International", "short": "Dar es Salaam", "kind": "airport",
            "city": "Dar es Salaam", "note": "Tanzania's coast."},
    "ZNZ": {"name": "Abeid Amani Karume International", "short": "Zanzibar", "kind": "airport",
            "city": "Zanzibar", "note": "The island."},
    "EBB": {"name": "Entebbe International", "short": "Entebbe", "kind": "airport",
            "city": "Kampala", "note": "Uganda."},
    "KGL": {"name": "Kigali International", "short": "Kigali", "kind": "airport",
            "city": "Kigali", "note": "Rwanda."},
    "ADD": {"name": "Bole International", "short": "Addis Ababa", "kind": "airport",
            "city": "Addis Ababa", "note": "Ethiopia, and the onward hub east and west."},
    "JNB": {"name": "O. R. Tambo International", "short": "Johannesburg", "kind": "airport",
            "city": "Johannesburg", "note": "South Africa."},
    "CPT": {"name": "Cape Town International", "short": "Cape Town", "kind": "airport",
            "city": "Cape Town", "note": "South Africa's coast."},
    "DXB": {"name": "Dubai International", "short": "Dubai", "kind": "airport",
            "city": "Dubai", "note": "The Gulf hub."},
    "DOH": {"name": "Hamad International", "short": "Doha", "kind": "airport",
            "city": "Doha", "note": "The Gulf hub."},
    "LHR": {"name": "Heathrow", "short": "London Heathrow", "kind": "airport",
            "city": "London", "note": "The UK."},
    "IST": {"name": "Istanbul Airport", "short": "Istanbul", "kind": "airport",
            "city": "Istanbul", "note": "Turkey, with onward connections to Europe."},
    "BOM": {"name": "Chhatrapati Shivaji Maharaj International", "short": "Mumbai", "kind": "airport",
            "city": "Mumbai", "note": "India."},
}

# Routes are written one way. The return leg is the same seat flown back, so it
# is added automatically rather than typed twice.
DOMESTIC = [
    # ---------------- jets from JKIA
    {"from": "NBO", "to": "MBA", "airline": "Jambojet", "fare": 8_000, "fee": FEES["domestic"],
     "note": "About an hour. The 06:00 and the 18:00 are the cheap ones."},
    {"from": "NBO", "to": "MBA", "airline": "Kenya Airways", "fare": 8_325, "fee": FEES["domestic"],
     "note": "Bag and meal in the fare. Date-dependent, so the desk reconfirms."},
    {"from": "NBO", "to": "KIS", "airline": "Kenya Airways", "fare": 10_560, "fee": FEES["domestic"],
     "note": "The lake gateway, about 45 minutes."},
    {"from": "NBO", "to": "KIS", "airline": "Jambojet", "fare": None, "fee": FEES["domestic"]},
    {"from": "NBO", "to": "EDL", "airline": "Jambojet", "fare": 8_300, "fee": FEES["domestic"],
     "note": "Highland gateway, about 50 minutes."},
    {"from": "NBO", "to": "EDL", "airline": "Kenya Airways", "fare": None, "fee": FEES["domestic"]},
    {"from": "NBO", "to": "LAU", "airline": "Jambojet", "fare": 9_500, "fee": FEES["domestic"],
     "note": "Lands on Manda; a boat crosses to Lamu town."},
    {"from": "NBO", "to": "MYD", "airline": "Jambojet", "fare": None, "fee": FEES["domestic"]},
    {"from": "NBO", "to": "MYD", "airline": "Fly540", "fare": None, "fee": FEES["domestic"]},
    {"from": "NBO", "to": "UKA", "airline": "Jambojet", "fare": None, "fee": FEES["domestic"],
     "note": "Lands at Ukunda, ten minutes from the Diani hotels."},
    {"from": "NBO", "to": "LKG", "airline": "Fly540", "fare": None, "fee": FEES["domestic"]},
    {"from": "NBO", "to": "WAJIR", "airline": "Skyward Express", "fare": None, "fee": FEES["domestic"]},
    # ---------------- the coast's own fields
    {"from": "MBA", "to": "UKA", "airline": "Mombasa Air Safari", "fare": None, "fee": FEES["domestic"]},
    {"from": "MBA", "to": "LAU", "airline": "Fly540", "fare": None, "fee": FEES["domestic"]},
    {"from": "MBA", "to": "MYD", "airline": "Fly540", "fare": None, "fee": FEES["domestic"]},
    {"from": "MBA", "to": "VIPINGO", "airline": "Safarilink", "fare": None, "fee": FEES["safari"]},
    # ---------------- the Mara, from Wilson
    {"from": "WIL", "to": "OLX", "airline": "AirKenya", "fare": 26_000, "fee": FEES["safari"],
     "note": "15 kg soft bag; the camp meets the flight."},
    {"from": "WIL", "to": "OLX", "airline": "Mombasa Air Safari", "fare": 28_600, "fee": FEES["safari"],
     "note": "Fare plus a fuel surcharge at some times of year."},
    {"from": "WIL", "to": "OLX", "airline": "Safarilink", "fare": 33_800, "fee": FEES["safari"],
     "note": "Most departures, and the strips the camps default to."},
    {"from": "WIL", "to": "MRE", "airline": "Safarilink", "usd": 260, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KEEKOROK", "airline": "Safarilink", "usd": 260, "fee": FEES["safari"]},
    {"from": "WIL", "to": "MUSIARA", "airline": "Safarilink", "usd": 260, "fee": FEES["safari"]},
    {"from": "WIL", "to": "OLARE", "airline": "Safarilink", "usd": 260, "fee": FEES["safari"]},
    {"from": "WIL", "to": "MARA-N", "airline": "Safarilink", "usd": 260, "fee": FEES["safari"]},
    {"from": "WIL", "to": "NGRENDE", "airline": "Safarilink", "usd": 260, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KICHWA", "airline": "Safarilink", "usd": 260, "fee": FEES["safari"]},
    {"from": "WIL", "to": "OLSEKI", "airline": "Safarilink", "usd": 260, "fee": FEES["safari"]},
    {"from": "WIL", "to": "MUSIARA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KICHWA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KEEKOROK", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "OLARE", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "NGRENDE", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "OLSEKI", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "MARA-N", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    # ---------------- Amboseli
    {"from": "WIL", "to": "ASV", "airline": "Safarilink", "usd": 205, "fee": FEES["safari"]},
    {"from": "WIL", "to": "ASV", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "AMBO-MAIN", "airline": "Safarilink", "usd": 205, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KIMANA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "ASV", "airline": "Mombasa Air Safari", "usd": 210, "fee": FEES["safari"],
     "note": "USD 190 fare plus the USD 20 fuel surcharge."},
    # ---------------- Samburu and the north
    {"from": "WIL", "to": "UAS", "airline": "Safarilink", "usd": 289, "fee": FEES["safari"]},
    {"from": "WIL", "to": "UAS", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KALAMA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "SHABA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "MARSABIT", "airline": "Skyward Express", "fare": None, "fee": FEES["domestic"]},
    {"from": "WIL", "to": "WAJIR", "airline": "Skyward Express", "fare": None, "fee": FEES["domestic"]},
    # ---------------- Laikipia, Meru, Mount Kenya
    {"from": "WIL", "to": "NYK", "airline": "Safarilink", "usd": 205, "fee": FEES["safari"]},
    {"from": "WIL", "to": "NYK", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "LEWA", "airline": "Safarilink", "usd": 289, "fee": FEES["safari"]},
    {"from": "WIL", "to": "LEWA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "LOISABA", "airline": "Safarilink", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "LOISABA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KAMOK", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KINNA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "MULIKA", "airline": "AirKenya", "fare": None, "fee": FEES["safari"]},
    # ---------------- Tsavo
    {"from": "WIL", "to": "Voi", "airline": "Safarilink", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KILAGUNI", "airline": "Safarilink", "usd": 250, "fee": FEES["safari"]},
    {"from": "WIL", "to": "FINCH", "airline": "Safarilink", "usd": 250, "fee": FEES["safari"]},
    {"from": "WIL", "to": "Voi", "airline": "Mombasa Air Safari", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "KILAGUNI", "airline": "Mombasa Air Safari", "fare": None, "fee": FEES["safari"]},
    # ---------------- the coast from Wilson
    {"from": "WIL", "to": "UKA", "airline": "Safarilink", "usd": 215, "fee": FEES["safari"]},
    {"from": "WIL", "to": "MYD", "airline": "Safarilink", "usd": 215, "fee": FEES["safari"]},
    {"from": "WIL", "to": "LAU", "airline": "Safarilink", "usd": 230, "fee": FEES["safari"]},
    {"from": "WIL", "to": "LAU", "airline": "Skyward Express", "fare": None, "fee": FEES["domestic"]},
    {"from": "WIL", "to": "VIPINGO", "airline": "Safarilink", "fare": None, "fee": FEES["safari"]},
    {"from": "WIL", "to": "MIGORI", "airline": "Safarilink", "fare": None, "fee": FEES["domestic"]},
]

# International seats, all from JKIA. A fare is shown only where the carrier
# publishes one in shillings or dollars; the rest are confirmed at ticketing,
# with our fee named either way.
INTERNATIONAL = [
    {"from": "NBO", "to": "DAR", "airline": "Kenya Airways", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "ZNZ", "airline": "Kenya Airways", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "EBB", "airline": "Kenya Airways", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "KGL", "airline": "Kenya Airways", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "ADD", "airline": "Ethiopian Airlines", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "JNB", "airline": "Kenya Airways", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "CPT", "airline": "Kenya Airways", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "DXB", "airline": "Emirates", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "DOH", "airline": "Qatar Airways", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "LHR", "airline": "Kenya Airways", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "IST", "airline": "Turkish Airlines", "fare": None, "fee": FEES["international"]},
    {"from": "NBO", "to": "BOM", "airline": "Kenya Airways", "fare": None, "fee": FEES["international"]},
]


def _reverse(rows):
    """The same seats flown the other way, without duplicating a printed row."""
    seen = {(r["from"], r["to"], r["airline"]) for r in rows}
    back = []
    for row in rows:
        key = (row["to"], row["from"], row["airline"])
        if key in seen:
            continue
        seen.add(key)
        back.append({**row, "from": row["to"], "to": row["from"]})
    return back


EXTRA_ROUTES = DOMESTIC + _reverse(DOMESTIC)
INTERNATIONAL_ROUTES = INTERNATIONAL + _reverse(INTERNATIONAL)


def fx_rate() -> tuple[float, str]:
    """The dollar rate the site holds for today, and the day it was taken.

    Falls back to a fixed figure only if the site cannot be read, so a missing
    database slows nothing and hides nothing: the bill says which rate it used.
    """
    try:
        import site_db  # imported here so this file stays usable on its own

        db = site_db.connect()
        row = db.execute(
            "SELECT rate, fetched_at FROM fx_rate "
            "WHERE base_ccy = 'USD' AND quote_ccy = 'KES' "
            "ORDER BY fetched_at DESC LIMIT 1"
        ).fetchone()
        if row and row["rate"]:
            return float(row["rate"]), row["fetched_at"].strftime("%d %B %Y")
    except Exception:  # noqa: BLE001 - a rate we cannot read is a rate we say we
        pass
    return FALLBACK_USD, ""
