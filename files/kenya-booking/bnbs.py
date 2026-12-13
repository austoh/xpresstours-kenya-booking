"""Bed and breakfasts, guest houses and short-stay apartments for the B&B page.

Every entry was read off the operator's own website in December 2026 — not from
Airbnb, Booking.com or a directory. Airbnb hides a host's phone number by
design, so a host who only lists there cannot be phoned from it: the link is
kept, and the direct line is found from the operator's own page or from the
follow-up the desk makes.

Two rules held to:

* **The rate is theirs, not ours.** ``rate`` is the figure published on their
  page, in their words as far as possible, with ``covers`` saying what it is for
  (a room, a person, breakfast or not). It is not a XpressTours price and the
  page says so.
* **A page that looked wrong is not shown.** ``public`` is false where the site
  was stale, vague or serving something other than the property. Those still go
  on the tracking list, with the reason in ``note``, so nobody phones a dead
  number by accident.
"""

from __future__ import annotations

import math

# Checked against each operator's own site on this day.
CHECKED = "9 December 2026"

# Our booking service, as a percentage added to the rate the place publishes.
# A five-star property carries 15; everything else 12. The figure lives on the
# contact (supplier.commission_pct) so it can be changed without a code change.
COMMISSION_DEFAULT = 12.0
COMMISSION_FIVE_STAR = 15.0

# The first figure on each place's own page, as a number and a currency, so our
# price can be worked out from it. The words beside it stay in ``rate``.
PUBLISHED = {
    "Golf View Serviced & Furnished Apartments": (5000, "KES"),
    "Roma Courts Serviced Apartments": (10320, "KES"),
    "Yaya Hotel & Apartments": (110, "USD"),
    "Fina Gardens Resort": (4000, "KES"),
    "Elwai Visitor Centre": (10000, "KES"),
    "Naipanoi Resort": (7500, "KES"),
    "Uncle Bob's": (15000, "KES"),
    "Ukiyo House": (19500, "KES"),
    "Kilima Gardens": (85, "USD"),
    "Mei Place Apartments": (29, "USD"),
    "Damaris Boutique Estate": (170, "EUR"),
    "Tamarind Village": (160, "USD"),
    "Jambo House": (2300, "KES"),
    "Subira House": (40, "USD"),
    "The Kasbah Lamu": (150, "EUR"),
    "Mara Empiris Safari Camp": (14939, "KES"),
    "Maji Moto Maasai Cultural Camp": (140, "USD"),
}

# The order a guest reads them in, and the words on the page.
AREAS = [
    ("nairobi", "Nairobi"),
    ("nakuru-naivasha", "Lake Naivasha"),
    ("mount-kenya-laikipia", "Nanyuki and Mount Kenya"),
    ("diani-mombasa", "Diani and Mombasa"),
    ("lamu", "Lamu"),
    ("maasai-mara", "Maasai Mara"),
]
AREA_LABELS = dict(AREAS)


def _b(area, name, kind, place, blurb, rate, covers, phone, email, website,
       note="", source="", public=True):
    amount, currency = PUBLISHED.get(name, (None, "KES"))
    return {
        "amount": amount,
        "currency": currency,
        "area": area,
        "area_label": AREA_LABELS.get(area, area),
        "name": name,
        "kind": kind,
        "place": place,
        "blurb": blurb,
        "rate": rate,
        "covers": covers,
        "phone": phone,
        "email": email,
        "website": website,
        "note": note,
        "source": source or website,
        "public": public,
        "checked": CHECKED,
    }


LISTINGS = [
    # ------------------------------------------------------------- Nairobi
    _b(
        "nairobi", "Golf View Serviced & Furnished Apartments",
        "Serviced apartments · B&B option", "Nairobi",
        "Studios, one- and two-bedroom apartments, furnished and serviced, with a "
        "bed-and-breakfast option on the larger units.",
        "From KES 5,000 a night, bed only",
        "Per apartment, a night",
        "+254 113 198 506", "info@golfviewapartments.co.ke",
        "https://www.golfviewapartments.co.ke/",
        "Their monthly card is cheaper with breakfast than without on one unit, "
        "so the card looks unmaintained. Ask for the nightly figure in writing.",
    ),
    _b(
        "nairobi", "Roma Courts Serviced Apartments",
        "Serviced apartments", "Kilimani, Nairobi",
        "Studios and one- and two-bedroom apartments in Kilimani, let by the night "
        "to guests who want a kitchen and a desk.",
        "From KES 10,320 a night, bed only",
        "Per apartment, a night",
        "+254 112 376 820", "reservations@romacourts.com",
        "https://romacourts.com/",
    ),
    _b(
        "nairobi", "Yaya Hotel & Apartments",
        "Apart-hotel · B&B", "Argwings Kodhek Road, Nairobi",
        "One- to four-bedroom suites and serviced apartments at Yaya Towers, with "
        "breakfast available and a pool.",
        "From US$110 a night, bed only; US$125 with breakfast",
        "Per apartment, a night, taxes included",
        "+254 709 439 000", "yaya@yaya.co.ke",
        "https://yaya-apartments.com/rates",
        "The rate page is dated 2023. Treat the figure as a guide and confirm by "
        "email before quoting a guest.",
    ),
    # ------------------------------------------------------------ Naivasha
    _b(
        "nakuru-naivasha", "Fina Gardens Resort",
        "B&B, half board or full board", "Moi South Lake Road, Karagita",
        "Garden rooms on the south shore road, sold by the room with breakfast, "
        "half board or full board.",
        "B&B from KES 4,000 a night, single",
        "Per room, a night, breakfast included",
        "+254 727 707 040", "info@finagardensresort.co.ke",
        "https://finagardensresort.co.ke/our-rates",
        "The rate page is dated 2023 and the site still carries an example phone "
        "number in its header. Confirm the figure.",
    ),
    _b(
        "nakuru-naivasha", "Elwai Visitor Centre",
        "Self-catering cottages and cabins", "Kayawe Road, Naivasha",
        "Wooden cabins and a cottage on a quiet site, self-catering, with a "
        "serviced campsite alongside.",
        "From KES 10,000 a night for two guests",
        "Per cabin, a night, self-catering",
        "+254 725 883 954", "info@elwaicentre.co.ke",
        "https://elwaicentre.co.ke/",
        "Their page says the direct booking rate is lower than the one on the "
        "booking sites. Ask for the direct rate.",
    ),
    _b(
        "nakuru-naivasha", "Naipanoi Resort",
        "Rooms on B&B, half or full board", "Moi South Lake Road, Naivasha",
        "Rooms on the south lake road, sold on bed and breakfast, half board or "
        "full board.",
        "B&B from KES 7,500 a night, single",
        "Per room, a night, breakfast included",
        "+254 700 605 605", "reservations@naipanoiresort.co.ke",
        "https://naipanoiresort.co.ke/",
        "Two rate tables are posted, 2022, with no season said for either. Ask "
        "which one applies to your dates.",
        public=False,
    ),
    # ------------------------------------------------------------- Nanyuki
    _b(
        "mount-kenya-laikipia", "Uncle Bob's",
        "Farm-stay rooms · B&B", "Ndathi, Nanyuki",
        "Rooms in a settler cottage on a farm at the foot of Mount Kenya, sold by "
        "the room with breakfast, half board or full board.",
        "B&B KES 15,000 or US$180 a night",
        "Per room, a night, breakfast included",
        "+254 728 704 493", "info@unclebobsny.com",
        "https://www.unclebobsny.com/",
        "The site says all rooms share one board price but does not say whether "
        "that is per room or per person. Ask before you quote.",
    ),
    _b(
        "mount-kenya-laikipia", "Ukiyo House",
        "Boutique villas · B&B, adults only", "Nanyuki",
        "Adults-only boutique villas with breakfast, quiet and small, on the edge "
        "of Nanyuki.",
        "KES 19,500 a night for up to two guests",
        "Per villa, a night, breakfast included",
        "+254 795 342 653", "reservations@ukiyohouse.com",
        "https://ukiyohouse.com/",
        "Peak season, 21 December to 3 January, is KES 25,000 with a two-night "
        "minimum. A second line is +254 737 000 686.",
    ),
    _b(
        "mount-kenya-laikipia", "Kilima Gardens",
        "Self-catering cabins and cottages", "Laikipia, near Nanyuki",
        "Nature cabins and cottages, self-catered, plus a house that takes up to "
        "twelve guests.",
        "Cabins from US$85 a night",
        "Per cabin, a night, self-catering",
        "+254 718 266 632", "bookings@kilimagardens.com",
        "https://www.kilimagardens.com/stay",
        "The cottage and the house are quoted separately on their page.",
    ),
    # ------------------------------------------------------- Diani, Mombasa
    _b(
        "diani-mombasa", "Mei Place Apartments",
        "Serviced apartments and rooms", "Nyali, Mombasa",
        "Rooms and serviced apartments in Nyali, sold bed only or with breakfast, "
        "for between one and four guests.",
        "B&B from US$29 a night, one guest",
        "Per unit, a night, breakfast included",
        "+254 713 984 660", "contact@meiplaceapartments.com",
        "http://www.meiplaceapartments.com/",
        "Their page says the rates run to 16 December 2026 and rise from 17 "
        "December to 3 January.",
    ),
    _b(
        "diani-mombasa", "Damaris Boutique Estate",
        "Self-catering boutique apartments", "Ukunda, Diani Beach",
        "Two boutique apartments and the whole estate, self-catering, opened in "
        "October 2026 near Diani Beach.",
        "From €170 a night",
        "Per apartment, a night, self-catering",
        "+254 708 516 655", "stay@damarisestate.com",
        "https://damarisestate.com/",
        "Seasonal rates are on their page. A German mobile, +49 170 5466076, is "
        "also published for WhatsApp.",
    ),
    _b(
        "diani-mombasa", "Amkia Villas Diani",
        "Serviced one- and two-bedroom villas", "Mvindeni Road, Diani Beach",
        "Serviced villas with one and two bedrooms, a short walk from the beach.",
        "No nightly rate published",
        "Quoted through their booking engine",
        "+254 745 568 939", "reservations@amkia.villas",
        "https://amkiadiani.com/",
        "Their page carries no rate, only a booking engine, so a figure has to be "
        "asked for. A second line is +254 746 422 060.",
        public=False,
    ),
    _b(
        "diani-mombasa", "Tamarind Village",
        "Serviced one- to three-bedroom apartments", "Nyali, Mombasa",
        "Serviced apartments on Tudor Creek in Nyali, one to three bedrooms, with "
        "the Tamarind group's restaurants next door.",
        "From US$160 a night",
        "Per apartment, a night; the rate is not tied to a unit",
        "+254 205 139 300", "reservations.village@tamarind.co.ke",
        "https://www.tamarindvillage.co.ke/",
        "The page gives three different address lines and a \"from\" figure with no "
        "unit. Confirm both before quoting.",
        public=False,
    ),
    # ---------------------------------------------------------------- Lamu
    _b(
        "lamu", "Jambo House",
        "Guest house · B&B", "Lamu Town",
        "Five rooms in Lamu Town, breakfast included, run by the same family for "
        "years.",
        "KES 2,300 to 3,200 a double room, by season",
        "Per room, a night, breakfast included",
        "+254 713 411 714", "info@jambohouse.com",
        "https://www.jambohouse.com/en/zimmer.htm",
        "Their rate table is labelled 2025 and 2026. The site's imprint still says "
        "2014, which is old but not wrong.",
    ),
    _b(
        "lamu", "Subira House",
        "Eco guest house · B&B", "Lamu Old Town",
        "An old Swahili house in the Old Town, breakfast included, dinner on "
        "request, run on eco lines.",
        "From US$40 a night in high season",
        "Per room, a night, breakfast included",
        "+254 726 916 686", "info@subirahouse.com",
        "https://www.subirahouse.com/rates",
        "Their rate page is titled \"Room rates 2026-2027\" and gives low and high "
        "season figures by room.",
    ),
    _b(
        "lamu", "The Kasbah Lamu",
        "Private house with suites", "Shela, Lamu",
        "A waterfront house with suites, let with a chef, housekeeping and an "
        "airport transfer each way.",
        "Junior suite €150, Triangle suite €190 a night",
        "Per suite, a night, chef and transfers included",
        "+254 704 782 130", "enquiries@kasbah-lamu.com",
        "https://www.kasbah-lamu.com/book.html",
        "The rate card carries no year. Confirm it still holds.",
    ),
    # ---------------------------------------------------------- Maasai Mara
    _b(
        "maasai-mara", "Mara Empiris Safari Camp",
        "Safari camp · full board", "Near Sekenani Gate, Maasai Mara",
        "En-suite safari tents near Sekenani Gate, sold full board with hot "
        "showers and internet.",
        "From KES 14,939 a night, single tent",
        "Per tent, a night, full board",
        "+254 716 944 644", "manager@ackmaraempiris.org",
        "https://maraempiris.com/",
        "A double tent is KES 24,032 on their page.",
    ),
    _b(
        "maasai-mara", "Maji Moto Maasai Cultural Camp",
        "Cultural camp · full board", "Narok, at the foot of the Loita Hills",
        "Manyatta cottages, a luxury cottage and furnished tents on a Maasai "
        "community site about 45 minutes from the reserve.",
        "From US$140 a night for a furnished tent",
        "Per person, a night, full board",
        "+254 748 835 320", "majimotoinfo@gmail.com",
        "https://www.majimotomaasaicamp.com/accommodation",
        "Manyatta cottage US$165 and the luxury cottage US$250 per person, full "
        "board. It is outside the reserve, so park fees are separate.",
    ),
]


# ------------------------------------------------------------ the live list
# The list above is the seed. The guest page reads the ``supplier`` rows whose
# area is bed-and-breakfast, because a B&B is added on the team contacts page by
# somebody who is not going to edit Python: the words, the rate and the phone
# number sit on one row, so correcting the number also corrects the page. The
# ``bnb_*`` columns are what the guest page shows; the rest of the row is what
# the desk rings and chases.

# One room or property picture from each place's own page, so a copy of this
# file is enough to put the pictures on the guest cards. A picture the office
# saves on the contact always wins; these only fill a card that has none.
PHOTOS = {
    "AFRALTI Guest House": "/static/uploads/bnb/afralti-guest-house.jpg",
    "Adventist LMS Guest House": "/static/uploads/bnb/adventist-lms-guest-house.jpg",
    "CHAK Guest House": "/static/uploads/bnb/chak-guest-house.jpg",
    "Karen Gables": "/static/uploads/bnb/karen-gables.jpg",
    "Manzili House": "/static/uploads/bnb/manzili-house.jpg",
    "Amkia Villas Diani": "/static/uploads/bnb/amkia-villas-diani.jpg",
    "Damaris Boutique Estate": "/static/uploads/bnb/damaris-boutique-estate.jpg",
    "Mei Place Apartments": "/static/uploads/bnb/mei-place-apartments.jpg",
    "Subira House": "/static/uploads/bnb/subira-house.jpg",
    "The Kasbah Lamu": "/static/uploads/bnb/the-kasbah-lamu.jpg",
    "Maji Moto Maasai Cultural Camp": "/static/uploads/bnb/maji-moto-maasai-cultural-camp.jpg",
    "Kilima Gardens": "/static/uploads/bnb/kilima-gardens.jpg",
    "Ukiyo House": "/static/uploads/bnb/ukiyo-house.jpg",
    "Uncle Bob's": "/static/uploads/bnb/uncle-bob-s.jpg",
    "Bunduz Camp, Champagne Ridge": "/static/uploads/bnb/bunduz-camp-champagne-ridge.jpg",
    "Roma Courts Serviced Apartments": "/static/uploads/bnb/roma-courts-serviced-apartments.jpg",
    "Yaya Hotel & Apartments": "/static/uploads/bnb/yaya-hotel-apartments.jpg",
    "Golf View Serviced & Furnished Apartments": "/static/uploads/bnb/golf-view.webp",
    "Jambo House": "/static/uploads/bnb/jambo-house.jpg",
    "Elwai Visitor Centre": "/static/uploads/bnb/elwai-visitor-centre.jpg",
    # These three come from another page of the same owner, because the site on
    # the contact is broken: Tamarind's group site, Mara Empiris on the domain
    # their own email uses, and Fina Gardens on its other address.
    "Tamarind Village": "/static/uploads/bnb/tamarind-village.jpg",
    "Mara Empiris Safari Camp": "/static/uploads/bnb/mara-empiris-safari-camp.jpg",
    "Fina Gardens Resort": "/static/uploads/bnb/fina-gardens-resort.jpg",
}

TEXT_COLUMNS = ("bnb_area", "bnb_place", "bnb_blurb", "bnb_rate", "bnb_covers")
GUEST_COLUMNS = TEXT_COLUMNS + (
    "bnb_amount", "bnb_currency", "bnb_net_amount", "bnb_listed",
)

_BNB_SELECT = (
    "SELECT id, name, kind, phone, email, website, note, checked_on, sort_order, "
    "photo_url, commission_pct, bnb_area, bnb_place, bnb_blurb, bnb_rate, "
    "bnb_covers, bnb_amount, bnb_currency, bnb_net_amount, bnb_listed "
    # Filed under B&Bs, or ticked onto the guest page while filed under its own
    # trip area: a place added from the Maasai Mara list still has to reach the
    # guest page if somebody ticked the box.
    "FROM supplier WHERE area = 'bed-and-breakfast' OR bnb_listed"
)


def _clean(value) -> str:
    """One line, no stray spaces — a pasted rate often arrives with both."""
    return " ".join(str(value or "").split())


def _checked_label(value) -> str:
    """The day the entry was last corrected, as the page reads it."""
    if hasattr(value, "strftime"):
        return value.strftime("%d %B %Y").lstrip("0")
    return CHECKED if value in (None, "") else str(value)


def _commission(row) -> float:
    """The booking service on this place, as a percentage."""
    value = row.get("commission_pct")
    if value in (None, ""):
        return COMMISSION_DEFAULT
    try:
        return float(value)
    except (TypeError, ValueError):
        return COMMISSION_DEFAULT


def _number(value):
    """A stored figure as a number, or nothing when it is blank or zero."""
    if value in (None, ""):
        return None
    try:
        figure = float(value)
    except (TypeError, ValueError):
        return None
    return figure if figure > 0 else None


def _money(amount, currency: str) -> str:
    """A figure in the currency's own shape, rounded up to a round number.

    The tiny subtraction stops a price that is already round from being pushed
    up a step by the way computers store decimals: 5,000 plus 12% is 5,600, not
    5,700.
    """
    if currency == "KES":
        value = math.ceil(amount / 100.0 - 1e-9) * 100
        return f"KES {value:,.0f}"
    value = math.ceil(amount / 5.0 - 1e-9) * 5
    symbol = {"USD": "US$", "EUR": "€"}.get(currency, currency + " ")
    return f"{symbol}{value:,.0f}"


def _our_price(amount, currency: str, percent: float) -> str:
    """Their rate plus our booking service, or blank when there is no figure."""
    figure = _number(amount)
    if figure is None:
        return ""
    return _money(figure * (1 + percent / 100.0), currency)


def _page_row(row) -> dict:
    """A stored B&B in the shape the guest page renders."""
    area = row["bnb_area"] or "other"
    percent = _commission(row)
    currency = (row["bnb_currency"] or "KES").strip().upper()
    # What the place charges us wins over what it charges a guest: a net rate is
    # the figure our booking service is meant to sit on top of. Until somebody
    # writes one down, the price is worked out from their published rate.
    net = _number(row["bnb_net_amount"])
    base = net if net is not None else _number(row["bnb_amount"])
    # The contacts list writes the place into the kind ("Guest house · Lamu"),
    # so drop it here rather than print the town twice on the card.
    kind = row["kind"] or ""
    place = row["bnb_place"] or ""
    if place and kind.endswith(" · " + place):
        kind = kind[: -(len(place) + 3)]
    return {
        "kind": kind,
        "commission": f"{percent:g}",
        "our_price": _our_price(base, currency, percent),
        "net_priced": net is not None,
        "net_amount": net,
        "amount": row["bnb_amount"],
        "currency": currency,
        "id": str(row["id"]),
        "area": area,
        "area_label": AREA_LABELS.get(area, "Other places"),
        "name": row["name"],
        "photo_url": row["photo_url"] or PHOTOS.get(row["name"], ""),
        "place": place,
        "blurb": row["bnb_blurb"] or "",
        "rate": row["bnb_rate"] or "Ask them for a rate",
        "covers": row["bnb_covers"] or "",
        "phone": row["phone"] or "",
        "email": row["email"] or "",
        "website": row["website"] or "",
        "note": row["note"] or "",
        "source": row["website"] or "",
        "public": bool(row["bnb_listed"]),
        "checked": _checked_label(row["checked_on"]),
        "sort_order": row["sort_order"] or 0,
    }


def _order(rows) -> list[dict]:
    """Area by area, in the order the page reads them, then as the desk listed them."""
    rank = {slug: index for index, (slug, _) in enumerate(AREAS)}
    return sorted(
        rows,
        key=lambda row: (
            rank.get(row["area"], len(rank)),
            row.get("sort_order", 0),
            row["name"],
        ),
    )


def listing(db=None) -> list[dict]:
    """Every entry, area by area. Without a database, the list in code."""
    if db is not None:
        try:
            rows = [_page_row(row) for row in db.execute(_BNB_SELECT).fetchall()]
        except Exception:  # noqa: BLE001 - a guest page beats an error page
            rows = []
        if rows:
            return _order(rows)
    return _order([dict(row) for row in LISTINGS])


def published(db=None) -> list[dict]:
    """Only the entries fit to show a guest."""
    return [row for row in listing(db) if row["public"]]


def grouped(db=None) -> list[tuple[str, list[dict]]]:
    """The published entries in their areas, ready for the page."""
    rows = published(db)
    groups = []
    for slug, label in AREAS:
        matching = [row for row in rows if row["area"] == slug]
        if matching:
            groups.append((label, matching))
    other = [row for row in rows if row["area"] not in AREA_LABELS]
    if other:
        groups.append(("Other places", other))
    return groups


def counts(db=None) -> dict:
    """How many entries sit in each area, for the jump links."""
    out = {}
    for row in published(db):
        out[row["area"]] = out.get(row["area"], 0) + 1
    return out


def _contact_kind(row) -> str:
    """The words the tracking list shows beside the name."""
    return f"{row['kind'].split(' · ')[0]} · {row['place']}"


def details_for(db, supplier_ids) -> dict[str, dict]:
    """The guest-page details of these contacts, to fill in the edit form."""
    wanted = {str(supplier_id) for supplier_id in supplier_ids if supplier_id}
    out: dict[str, dict] = {supplier_id: {} for supplier_id in wanted}
    if not wanted:
        return out
    try:
        rows = db.execute(
            "SELECT id, " + ", ".join(GUEST_COLUMNS) + " FROM supplier"
        ).fetchall()
    except Exception:  # noqa: BLE001 - no details beats no contacts page
        return out
    for row in rows:
        key = str(row["id"])
        if key in out:
            out[key] = {name: row[name] for name in GUEST_COLUMNS}
            out[key]["bnb_listed"] = bool(row["bnb_listed"])
    return out


def _amount(value):
    """The figure as a number, or nothing when the box is empty."""
    text = _clean(value).replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        raise ValueError(
            "Give their rate as a number only, like 5000 — no letters or commas."
        ) from None


def save_details(db, supplier_id, form) -> None:
    """Write the guest-page words, the figure and the commission onto the contact."""
    supplier_id = _clean(supplier_id)
    if not supplier_id:
        return
    values = {name: _clean(form.get(name)) for name in TEXT_COLUMNS}
    amount = _amount(form.get("bnb_amount"))
    net_amount = _amount(form.get("bnb_net_amount"))
    currency = (_clean(form.get("bnb_currency")) or "KES").upper()
    listed = bool(_clean(form.get("bnb_listed")))
    percent = _amount(form.get("commission"))
    db.execute(
        "UPDATE supplier SET bnb_area = ?, bnb_place = ?, bnb_blurb = ?, "
        "bnb_rate = ?, bnb_covers = ?, bnb_amount = ?, bnb_currency = ?, "
        "bnb_net_amount = ?, bnb_listed = ?, "
        "commission_pct = COALESCE(?, commission_pct), "
        "updated_at = now() WHERE id = ?::uuid",
        (
            values["bnb_area"], values["bnb_place"], values["bnb_blurb"],
            values["bnb_rate"], values["bnb_covers"], amount, currency,
            net_amount, listed, percent, supplier_id,
        ),
    )


def sync(db) -> dict:
    """Put this list on the team's contacts page, and fill in the guest details.

    A B&B on the guest page is also a contact the desk rings and chases, so the
    two are one row. Matching is by name: running this twice adds nothing, and a
    row the team has already written details for is left alone rather than
    overwritten with the words in this file.
    """
    rows = db.execute(
        "SELECT id, name, bnb_blurb, bnb_rate, bnb_amount, photo_url FROM supplier"
    ).fetchall()
    by_name = {_clean(row["name"]).lower(): row for row in rows}
    added = filled = 0
    for row in listing():
        stored = by_name.get(_clean(row["name"]).lower())
        if stored is not None:
            if not _clean(stored["bnb_blurb"]) and not _clean(stored["bnb_rate"]):
                db.execute(
                    "UPDATE supplier SET bnb_area = ?, bnb_place = ?, "
                    "bnb_blurb = ?, bnb_rate = ?, bnb_covers = ?, "
                    "bnb_amount = ?, bnb_currency = ?, "
                    "bnb_listed = ?, updated_at = now() WHERE id = ?::uuid",
                    (
                        row["area"], row["place"], row["blurb"], row["rate"],
                        row["covers"], row["amount"], row["currency"],
                        bool(row["public"]), str(stored["id"]),
                    ),
                )
                filled += 1
            elif stored["bnb_amount"] is None and row["amount"] is not None:
                # The words were written by the team; only the figure is missing,
                # so our price can be worked out from it.
                db.execute(
                    "UPDATE supplier SET bnb_amount = ?, bnb_currency = ?, "
                    "updated_at = now() WHERE id = ?::uuid",
                    (row["amount"], row["currency"], str(stored["id"])),
                )
                filled += 1
            continue
        note = row["note"] or ""
        if not row["public"]:
            note = (note + " " if note else "") + "Not shown on the B&B page yet."
        note = (note + " " if note else "") + (
            f"Rate and contacts read from {row['source']} on {CHECKED}."
        )
        db.execute(
            "INSERT INTO supplier (area, name, kind, phone, email, website, note, "
            "sort_order, bnb_area, bnb_place, bnb_blurb, bnb_rate, bnb_covers, "
            "bnb_amount, bnb_currency, bnb_listed) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "bed-and-breakfast", row["name"], _contact_kind(row),
                row["phone"], row["email"], row["website"],
                " ".join(note.split()), 100 + added,
                row["area"], row["place"], row["blurb"], row["rate"],
                row["covers"], row["amount"], row["currency"],
                bool(row["public"]),
            ),
        )
        added += 1
    # The pictures cover places the desk added too, not just the list above, so
    # they are matched by name against every contact and only where none is set.
    for name, picture in PHOTOS.items():
        stored = by_name.get(_clean(name).lower())
        if stored is not None and not _clean(stored["photo_url"]):
            db.execute(
                "UPDATE supplier SET photo_url = ?, updated_at = now() "
                "WHERE id = ?::uuid",
                (picture, str(stored["id"])),
            )
            filled += 1
    return {"added": added, "filled": filled}
