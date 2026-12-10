"""The hotels and camps the ticketing desk books with, and how to reach them.

Every number here was taken from the property's own website or its group's site
and checked in November 2026 — not from a directory or a booking portal, because
those go stale and sometimes point at somebody else's page entirely. Contacts do
change: when a booking is refused or a number does not answer, correct the entry
here rather than keeping a private list, so the next person gets the fix.

``note`` carries what the desk needs before dialling: whether the address is a
group reservations inbox rather than the lodge, a property that is closed for
renovation, or a hotel that sits outside the park it is sold under.
"""

from __future__ import annotations

from datetime import date, timedelta

# Checked: October 2026 for the airlines, November 2026 for the properties,
# each against its own or its group's website.
CHECKED = "October and November 2026"

# Area order on the suppliers page, and the words shown for each.
AREAS = [
    ("maasai-mara", "Maasai Mara"),
    ("amboseli", "Amboseli"),
    ("nakuru-naivasha", "Lake Nakuru & Lake Naivasha"),
    ("samburu", "Samburu"),
    ("mount-kenya-laikipia", "Mount Kenya, Laikipia & the Aberdares"),
    ("diani-mombasa", "Diani & Mombasa"),
    ("lamu", "Lamu"),
    ("nairobi", "Nairobi"),
    ("flights", "Flights and airport tickets"),
    ("bed-and-breakfast", "Bed & breakfast and guest houses"),
]
AREA_LABELS = dict(AREAS)


def _s(area, name, kind, phone, email, website, note=""):
    return {
        "area": area,
        "area_label": AREA_LABELS.get(area, area),
        "name": name,
        "kind": kind,
        "phone": phone,
        "email": email,
        "website": website,
        "note": note,
    }


SUPPLIERS = [
    # ---------------------------------------------------------------- Mara
    _s(
        "maasai-mara", "Mara Serena Safari Lodge", "Lodge",
        "+254 736 595 900", "reservation.africa@serenahotels.com",
        "https://www.serenahotels.com/mara",
        "Group reservations inbox; the lodge also lists mara@serenahotels.com.",
    ),
    _s(
        "maasai-mara", "Ashnil Mara Camp", "Camp",
        "+254 730 870 400", "reservations@ashnilhotels.com",
        "https://ashnilhotels.com/destinations/ashnil-mara-camp",
        "Also +254 709 164 400.",
    ),
    _s(
        "maasai-mara", "Sarova Mara Game Camp", "Camp",
        "+254 728 606 583", "centralreservations@sarovahotels.com",
        "https://www.sarovahotels.com/maracamp-masai-mara",
        "Central reservations +254 709 111 000; the camp inbox mara@sarovahotels.com "
        "appears on their fact sheet.",
    ),
    _s(
        "maasai-mara", "Governors' Camp", "Camp",
        "+254 703 097 500", "info@governorscamp.com",
        "https://governorscamp.com",
        "One Nairobi office books all the Governors' camps.",
    ),
    _s(
        "maasai-mara", "Muthu Keekorok Lodge", "Lodge",
        "+254 730 818 000", "reservations@africamuthuhotelsmgm.com",
        "https://www.muthuhotelsmgm.com/muthu-keekorok-lodge-maasai-mara-kenya-hotel.html",
        "Reception +254 730 818 030. The lodge was closed for renovation when "
        "checked — confirm before offering it.",
    ),
    # ------------------------------------------------------------ Amboseli
    _s(
        "amboseli", "Amboseli Serena Safari Lodge", "Lodge",
        "+254 727 622 500", "amboseli@serenahotels.com",
        "https://www.serenahotels.com/amboseli",
        "Group inbox reservation.africa@serenahotels.com replies from Nairobi.",
    ),
    _s(
        "amboseli", "Ol Tukai Lodge", "Lodge",
        "+254 721 363 163", "reservations@oltukailodge.com",
        "https://oltukailodge.com",
        "Lodge desk +254 726 249 697.",
    ),
    _s(
        "amboseli", "Kibo Safari Camp", "Camp",
        "+254 721 380 539", "info@kibosafaricamp.com",
        "https://kibosafaricamp.com",
        "About a kilometre outside Kimana Gate; only an info@ inbox is published.",
    ),
    _s(
        "amboseli", "Elewana Tortilis Camp", "Camp",
        "+254 730 127 000", "reservations@elewana.com",
        "https://www.elewanacollection.com/tortilis-camp-amboseli/at-a-glance",
        "In the Kitirua conservancy bordering the park, not inside it. Group line.",
    ),
    # --------------------------------------------- Lake Nakuru & Naivasha
    _s(
        "nakuru-naivasha", "Sarova Lion Hill Game Lodge", "Lodge",
        "+254 728 606 584", "sarovalionhillreservations@sarovahotels.com",
        "https://www.sarovahotels.com/lionhill-nakuru",
        "Central reservations +254 709 111 000.",
    ),
    _s(
        "nakuru-naivasha", "Lake Nakuru Lodge", "Lodge",
        "+254 720 404 485", "reservations@lakenakurulodge.org",
        "https://lakenakurulodge.com/contact-us",
        "Inside the park. Their /contact-us-2 page is a broken theme demo — do not use it.",
    ),
    _s(
        "nakuru-naivasha", "Enashipai Resort & Spa", "Resort",
        "+254 719 051 000", "sales@enashipai.com",
        "https://www.enashipai.com/contact-us",
        "Naivasha town. No separate reservations inbox — the sales desk books.",
    ),
    _s(
        "nakuru-naivasha", "Lake Naivasha Sopa Resort", "Resort",
        "+254 709 080 080", "reservations@sopalodges.co.ke",
        "https://www.lakenaivasha-soparesort.com/contact",
        "Group reservations; mobile +254 722 206 328.",
    ),
    _s(
        "nakuru-naivasha", "Great Rift Valley Lodge & Golf Resort", "Lodge",
        "+254 735 705 008", "sales@heritagehotels.co.ke",
        "https://www.heritage-eastafrica.com/greatriftvalleylodgeandgolfresort/hotel-contacts.html",
        "Email unconfirmed — their booking inbox is listed as ecommerce@heritagehotels.co.ke.",
    ),
    _s(
        "nakuru-naivasha", "Sawela Lodges", "Lodge",
        "+254 712 215 434", "reservations@sawelalodges.com",
        "https://www.sawelalodges.com/contact-us.html",
        "Booked through their Nairobi sales office.",
    ),
    # ------------------------------------------------------------- Samburu
    _s(
        "samburu", "Samburu Sopa Lodge", "Lodge",
        "+254 20 375 0235", "reservations@sopalodges.co.ke",
        "https://www.sopalodges.com/samburu-sopa-lodge",
        "Also +254 20 361 6000.",
    ),
    _s(
        "samburu", "Elephant Bedroom Camp", "Camp",
        "+254 704 418 651", "reservations@atua-enkop.com",
        "https://www.atua-enkop.com/contact",
        "Also +254 702 692 648.",
    ),
    _s(
        "samburu", "Ashnil Samburu Camp", "Camp",
        "+254 730 870 400", "reservations@ashnilhotels.com",
        "https://ashnilhotels.com/destinations/ashnil-samburu-camp",
        "Across the river in Buffalo Springs reserve, not inside Samburu.",
    ),
    _s(
        "samburu", "Sarova Shaba Game Lodge", "Lodge",
        "+254 709 111 000", "sarovashaba.reservations@sarovahotels.com",
        "https://www.sarovahotels.com/shabalodge-samburu",
        "In Shaba reserve, not Samburu. Open while it refurbishes in phases.",
    ),
    # ------------------------------------------- Mount Kenya & the Aberdares
    _s(
        "mount-kenya-laikipia", "The Ark", "Lodge",
        "+254 20 210 1333", "reservations.kenya@marasa.africa",
        "https://thearkkenya.com/contact",
        "Aberdare National Park. Marasa's Nairobi office books; a legacy "
        "reservations.ke@marasa.net also appears on their pages.",
    ),
    _s(
        "mount-kenya-laikipia", "Aberdare Country Club", "Hotel",
        "+254 20 210 1333", "reservations.kenya@marasa.africa",
        "https://aberdarecountryclub.com/contact",
        "Same Marasa reservations desk as The Ark.",
    ),
    _s(
        "mount-kenya-laikipia", "Fairmont Mount Kenya Safari Club", "Hotel",
        "+254 111 135 666", "mountkenya.reservations@fairmont.com",
        "https://www.fairmont.com/en/hotels/nanyuki/fairmont-mount-kenya-safari-club/location-contact.html",
        "Nanyuki, on the Mount Kenya slopes.",
    ),
    # ------------------------------------------------------ Diani & Mombasa
    _s(
        "diani-mombasa", "Baobab Beach Resort & Spa", "Resort",
        "+254 709 154 000", "reservations@baobabbeachresort.com",
        "https://www.baobabbeachresort.com/contact/",
        "Diani. WhatsApp +254 740 543 247.",
    ),
    _s(
        "diani-mombasa", "Leopard Beach Resort & Spa", "Resort",
        "+254 724 255 280", "reservations@leopardbeachresort.com",
        "https://www.leopardbeachresort.com/contact-us.html",
        "Diani. Nairobi booking office +254 701 772 023.",
    ),
    _s(
        "diani-mombasa", "Diani Reef Beach Resort & Spa", "Resort",
        "+254 709 481 000", "info@dianireef.com",
        "https://dianireef.com/contact-us",
        "Diani. Only a general inbox is published — ask for reservations.",
    ),
    _s(
        "diani-mombasa", "Sarova Whitesands Beach Resort", "Resort",
        "+254 709 111 000", "whitesands@sarovahotels.com",
        "https://www.sarovahotels.com/whitesands-mombasa",
        "Bamburi, Mombasa north coast. Property line +254 719 022 500.",
    ),
    # ---------------------------------------------------------------- Lamu
    _s(
        "lamu", "The Majlis Resort", "Resort",
        "+254 757 327 777", "welcome@themajlisresorts.com",
        "https://themajlisresorts.com/contact/",
        "Manda Island. Hotel line +254 702 690 555; boat transfer from Manda airport.",
    ),
    _s(
        "lamu", "Peponi Hotel", "Hotel",
        "+254 722 203 082", "reservations@peponihotel.com",
        "https://www.peponihotel.com/contact-us",
        "Shela, Lamu Island. WhatsApp +254 742 744 149.",
    ),
    _s(
        "lamu", "Lamu House Hotel", "Hotel",
        "+254 792 469 577", "info@lamuhouse.com",
        "https://lamuhouse.com/reaching-us",
        "Lamu Town. One line for phone and WhatsApp; no separate reservations desk.",
    ),
    # -------------------------------------------------------------- Nairobi
    _s(
        "nairobi", "Sarova Panafric", "Hotel",
        "+254 20 276 7000", "panafric@sarovahotels.com",
        "https://www.sarovahotels.com/panafric-nairobi",
        "Valley Road. Expanding its meeting space through 2026 — check for noise.",
    ),
    _s(
        "nairobi", "Fairmont The Norfolk", "Hotel",
        "+254 20 226 5000", "norfolk.reservations@fairmont.com",
        "https://www.fairmont.com/en/hotels/nairobi/fairmont-the-norfolk/location-contact.html",
        "Harry Thuku Road, city centre.",
    ),
    _s(
        "nairobi", "Hemingways Nairobi", "Hotel",
        "+254 20 500 6200", "central.reservations@hemingways.co",
        "https://www.hemingways-collection.com/nairobi/contact-us",
        "Karen. Their own pages list three different booking addresses — confirm by phone.",
    ),
    _s(
        "nairobi", "Tribe Hotel", "Hotel",
        "+254 20 720 0000", "reservations@tribehotel-kenya.com",
        "https://www.tribe-hotel.com/contact",
        "Gigiri, at The Village Market. Airport transfers: +254 20 720 0304.",
    ),
    # ------------------------------------------- Flights and airport tickets
    # Checked October 2026, on each airline's own contact page.
    _s(
        "flights", "Kenya Airways", "Airline · international and domestic",
        "+254 734 104 747", "",
        "https://www.kenya-airways.com/en-KE/contact/",
        "Customer line is staffed 24 hours; also +254 711 024 747 and WhatsApp "
        "+254 705 474 747. No reservations email is published — book on the site "
        "or by phone.",
    ),
    _s(
        "flights", "Jambojet", "Domestic airline",
        "+254 711 024 545", "customersupport@jambojet.com",
        "https://www.jambojet.com/en-us/support/contact-us",
        "Also +254 734 104 545 and WhatsApp +254 740 555 333. Booking through the "
        "call centre or a sales office adds KES 800 per person each way; a web "
        "booking adds nothing.",
    ),
    _s(
        "flights", "Safarilink", "Domestic airline · Wilson Airport",
        "+254 20 6690 000", "res@flysafarilink.com",
        "https://www.flysafarilink.com/general/contacts",
        "Mobile +254 730 888 000. Station desks: Diani +254 710 772 222, Mombasa "
        "airport +254 769 000 444, Lamu +254 769 600 600, Malindi +254 769 700 700.",
    ),
    _s(
        "flights", "AirKenya Express", "Domestic airline · Wilson Airport",
        "+254 20 391 6000", "resvns@airkenya.com",
        "https://airkenya.com/contact",
        "Also +254 111 643 379. Cancellations have to be in writing to "
        "operations@airkenya.com.",
    ),
    _s(
        "flights", "Skyward Express", "Domestic airline · Wilson Airport",
        "+254 709 786 000", "reservations@skywardairlines.co.ke",
        "https://skywardairlines.com/contact-us",
        "Also +254 740 410 700. The airline rebranded from Skyward Express, so "
        "older papers still show @skywardexpress.co.ke — confirm the inbox before "
        "sending a booking.",
    ),
    # ------------------------------ Bed & breakfast and guest houses, Nairobi
    # Checked November 2026, on each property's own website.
    _s(
        "bed-and-breakfast", "Karen Gables", "Bed & breakfast · Karen",
        "+254 725 443 753", "bookings@karengables.com",
        "https://karengables.com/contact/",
        "Seven rooms on Mbagathi Ridge. That one mobile is the only line they "
        "publish.",
    ),
    _s(
        "bed-and-breakfast", "Venia Place", "Bed & breakfast · Karen",
        "+254 706 745 494", "veniaguest@gmail.com",
        "https://www.veniaplace.com/",
        "Kima Road, next to the Giraffe Centre. Their contact page was under "
        "construction when checked; the number sits on the home page.",
    ),
    _s(
        "bed-and-breakfast", "Manzili House", "Guest house · Karen",
        "+254 718 139 359", "reservations@manzilihouse.com",
        "https://manzilihouse.com/contact-us/",
        "Six bedrooms, owner-run, breakfast included, sold per room or whole "
        "house. A second site lists reservations@manzilicollection.com — confirm "
        "which inbox they read.",
    ),
    _s(
        "bed-and-breakfast", "CHAK Guest House", "Bed & breakfast · New Lavington",
        "+254 733 334 419", "guesthouse@chak.or.ke",
        "https://www.chakguesthouse.org/",
        "Reception also +254 20 815 5978. It is off Waiyaki Way on Musa Gitau "
        "Road, not Lavington proper — do not write \"Lavington\" on guest papers.",
    ),
    _s(
        "bed-and-breakfast", "Adventist LMS Guest House", "Guest house · Kilimani",
        "+254 721 992 288", "info@lmsguesthouse.com",
        "https://lmsguesthouse.com/contact/",
        "Also +254 734 404 297; marketing office +254 722 102 901. Jakaya Kikwete "
        "Road, opposite the Integrity Centre. Mobiles only, no landline.",
    ),
    _s(
        "bed-and-breakfast", "AFRALTI Guest House", "Guest house · Westlands",
        "+254 710 207 061", "info@afralti.org",
        "https://www.afralti.org/hospitality/accomodation",
        "80 rooms on Waiyaki Way with B&B, half-board and full-board rates. "
        "Courses can block the whole house — check dates early.",
    ),
]


def for_package(package_slug, db=None) -> list[dict]:
    """The suppliers that can fill the beds on this trip.

    Given a database handle, the briefing uses the corrected contacts, which is
    the point of the page: a number fixed on a Tuesday has to be the number in
    the email the next morning. Without a handle, or when the table cannot be
    read, it falls back to the list in code so a briefing is never held up.
    """
    slug = (package_slug or "").strip()
    if db is not None:
        try:
            found = [row for row in listing(db) if row["area"] == slug]
        except Exception:  # noqa: BLE001 - a briefing must still go out
            found = []
        if found:
            return found
    return [supplier for supplier in SUPPLIERS if supplier["area"] == slug]


def grouped() -> list[tuple[str, list[dict]]]:
    """Every supplier, area by area, in the order a trip runs."""
    return [
        (label, [s for s in SUPPLIERS if s["area"] == slug])
        for slug, label in AREAS
        if any(s["area"] == slug for s in SUPPLIERS)
    ]


# ------------------------------------------------------------ the live list
# The list above is the seed, not the record. Once the site has a database these
# contacts live in the ``supplier`` table, because a number changes on a Tuesday
# and nobody should have to edit Python and redeploy to fix it. The static list
# still serves two jobs: it fills an empty table the first time the page is
# opened, and the page falls back to it when the database is unreachable.

# The properties the office has named as five-star. They carry the higher
# booking service, so the figure goes on the contact the day the list is seeded
# rather than waiting for somebody to type it on each one.
#
# Only a blank commission is filled in: a figure the desk has since agreed with
# the property is left alone, and a place taken off this list keeps its number.
FIVE_STAR = (
    "Hemingways Nairobi",
    "Fairmont The Norfolk",
    "Tribe Hotel",
    "Fairmont Mount Kenya Safari Club",
    "Mara Serena Safari Lodge",
    "Kibo Safari Camp",
    "Leopard Beach Resort & Spa",
    "Diani Reef Beach Resort & Spa",
    "Sarova Whitesands Beach Resort",
    "The Majlis Resort",
    "Governors' Camp",
)
FIVE_STAR_COMMISSION = 15.0

COLUMNS = ("area", "name", "kind", "phone", "email", "website", "note")

_SELECT = (
    "SELECT id, area, name, kind, phone, email, website, note, checked_on, "
    "sort_order, commission_pct FROM supplier"
)


def _tidy(value) -> str:
    """One line, no stray spaces — a pasted number often arrives with both."""
    return " ".join(str(value or "").split())


def _percent(value) -> str:
    """12.0 reads as "12"; nothing agreed reads as blank."""
    if value in (None, ""):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    return f"{number:g}"


def _as_row(row) -> dict:
    """A stored contact in the shape the page and the briefing render."""
    area = row["area"] or ""
    return {
        "id": str(row["id"]),
        "area": area,
        "area_label": AREA_LABELS.get(area, area.replace("-", " ").title()),
        "name": row["name"],
        "kind": row["kind"] or "",
        "phone": row["phone"] or "",
        "email": row["email"] or "",
        "website": row["website"] or "",
        "note": row["note"] or "",
        "checked_on": row["checked_on"],
        # Rendered on the page, so it is formatted here rather than in the template.
        "checked_label": (
            row["checked_on"].strftime("%d %b %Y")
            if hasattr(row["checked_on"], "strftime")
            else ""
        ),
        "sort_order": row["sort_order"] or 0,
        # The commission agreed with this contact, as a percentage, written
        # down at a visit or on the form. Blank when nobody has agreed one.
        "commission": _percent(row.get("commission_pct")),
    }


def _rank(area: str) -> int:
    slugs = [slug for slug, _ in AREAS]
    return slugs.index(area) if area in slugs else len(slugs)


def _mark_five_star(db) -> None:
    """Put the five-star commission on any of those contacts that has none yet.

    Safe to run on every visit: a blank is filled in, an agreed figure is not
    touched, so the office can still set its own number on a contact.
    """
    marks = ", ".join("?" for _ in FIVE_STAR)
    db.execute(
        f"UPDATE supplier SET commission_pct = ?, updated_at = now() "
        f"WHERE commission_pct IS NULL AND name IN ({marks})",
        (FIVE_STAR_COMMISSION, *FIVE_STAR),
    )


def seed(db) -> int:
    """Fill an empty table with the starting list. Returns how many were added."""
    found = db.execute("SELECT count(*) AS n FROM supplier").fetchone()
    if found and int(found["n"]) > 0:
        _mark_five_star(db)
        return 0
    for order, supplier in enumerate(SUPPLIERS):
        db.execute(
            "INSERT INTO supplier (area, name, kind, phone, email, website, note, "
            "sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                supplier["area"], supplier["name"], supplier["kind"],
                supplier["phone"], supplier["email"], supplier["website"],
                supplier["note"], order,
            ),
        )
    _mark_five_star(db)
    return len(SUPPLIERS)


def listing(db, query: str | None = "") -> list[dict]:
    """Every contact, area by area, narrowed by what the desk typed."""
    rows = [_as_row(row) for row in db.execute(_SELECT).fetchall()]
    rows.sort(key=lambda row: (_rank(row["area"]), row["sort_order"], row["name"]))
    needle = " ".join(str(query or "").split()).lower()
    if not needle:
        return rows
    return [
        row
        for row in rows
        if needle in " ".join(
            [row["name"], row["area_label"], row["kind"], row["phone"],
             row["email"], row["note"]]
        ).lower()
    ]


def grouped_from(rows) -> list[tuple[str, list[dict]]]:
    """Rows grouped into the areas, in the order a trip runs."""
    groups = []
    for slug, label in AREAS:
        matching = [row for row in rows if row["area"] == slug]
        if matching:
            groups.append((label, matching))
    other = [row for row in rows if row["area"] not in AREA_LABELS]
    if other:
        groups.append(("Other places", other))
    return groups


def _values(fields) -> dict:
    values = {name: _tidy(fields.get(name)) for name in COLUMNS}
    if len(values["name"]) < 2:
        raise ValueError("Give the property the name the desk uses.")
    return values


def save(db, supplier_id: str, **fields) -> dict | None:
    """Correct one contact. Returns the saved row, or None if that id has gone."""
    supplier_id = _tidy(supplier_id)
    if not supplier_id:
        raise ValueError("That contact is missing its id — reload the page.")
    values = _values(fields)
    assignments = ", ".join(f"{name} = ?" for name in COLUMNS)
    db.execute(
        f"UPDATE supplier SET {assignments}, checked_on = CURRENT_DATE, "
        "updated_at = now() WHERE id = ?::uuid",
        tuple(values[name] for name in COLUMNS) + (supplier_id,),
    )
    row = db.execute(_SELECT + " WHERE id = ?::uuid", (supplier_id,)).fetchone()
    return _as_row(row) if row else None


def add(db, **fields) -> dict:
    """A property that was missing from the list."""
    values = _values(fields)
    row = db.execute(
        "INSERT INTO supplier (area, name, kind, phone, email, website, note, "
        "sort_order, checked_on) VALUES (?, ?, ?, ?, ?, ?, ?, "
        "COALESCE((SELECT max(sort_order) + 1 FROM supplier), 0), CURRENT_DATE) "
        "RETURNING id",
        tuple(values[name] for name in COLUMNS),
    ).fetchone()
    saved = db.execute(_SELECT + " WHERE id = ?::uuid", (str(row["id"]),)).fetchone()
    return _as_row(saved)


def search(query) -> list[dict]:
    """Everything matching a name, town or email — what the desk types in a hurry."""
    needle = " ".join(str(query or "").split()).lower()
    if not needle:
        return SUPPLIERS
    return [
        supplier
        for supplier in SUPPLIERS
        if needle in " ".join(
            [
                supplier["name"], supplier["area_label"], supplier["kind"],
                supplier["email"], supplier["note"],
            ]
        ).lower()
    ]


# ------------------------------------------------------------- hotel visits
# A visit is a date, what came of it, and the day somebody promised to follow
# up. They hang off the contact, so opening a property shows its history rather
# than a separate diary nobody keeps in step with the phone numbers.

_VISITS = (
    "SELECT id, supplier_id, visited_on, note, follow_up_on, follow_up_note, "
    "created_by FROM supplier_visit ORDER BY visited_on DESC, created_at DESC"
)


def _day(value, what: str) -> date | None:
    """A date the desk typed, or a message they can act on."""
    text = _tidy(value)
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"Give the {what} as a date like 2026-12-04.") from None


def _pretty(day) -> str:
    if day is None:
        return ""
    if not hasattr(day, "strftime"):
        day = _day(day, "date")
        if day is None:
            return ""
    return f"{day:%a %d %b %Y}"


def _week_ends(today: date) -> tuple[date, date]:
    """Monday to Sunday around today — what "this week" means to the desk."""
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6)


def _visit_row(row, today: date) -> dict:
    """One stored visit, with the follow-up already judged against this week."""
    follow = row["follow_up_on"]
    if follow is not None and not hasattr(follow, "strftime"):
        follow = _day(follow, "follow-up date")
    _, week_end = _week_ends(today)
    overdue = follow is not None and follow < today
    this_week = follow is not None and not overdue and follow <= week_end
    when = "overdue" if overdue else ("due this week" if this_week else ("later" if follow else ""))
    return {
        "id": str(row["id"]),
        "visited_on": row["visited_on"].isoformat() if hasattr(row["visited_on"], "isoformat") else "",
        "visited_label": _pretty(row["visited_on"]),
        "note": row["note"] or "",
        "follow_up_on": follow.isoformat() if follow else "",
        "follow_up_label": _pretty(follow),
        "follow_up_note": row["follow_up_note"] or "",
        "when": when,
        "overdue": overdue,
        "due_this_week": this_week,
        "created_by": row["created_by"] or "",
    }


def visits_for(db, supplier_ids, today: date | None = None) -> dict[str, list[dict]]:
    """Every visit logged against these contacts, newest first.

    A contact with no visits still gets an empty list, so the page can say so
    instead of leaving the desk wondering whether it failed to load.
    """
    today = today or date.today()
    wanted = {str(supplier_id) for supplier_id in supplier_ids if supplier_id}
    out: dict[str, list[dict]] = {supplier_id: [] for supplier_id in wanted}
    if not wanted:
        return out
    try:
        rows = db.execute(_VISITS).fetchall()
    except Exception:  # noqa: BLE001 - a page without visits beats no page
        return out
    for row in rows:
        key = str(row["supplier_id"])
        if key in out:
            out[key].append(_visit_row(row, today))
    return out


def log_visit(
    db,
    supplier_id,
    visited_on=None,
    note="",
    follow_up_on=None,
    follow_up_note="",
    by="team",
    commission=None,
) -> dict:
    """Record a visit to a property and the day to chase it again.

    The commission agreed at the visit is kept on the contact rather than on
    the visit alone: it is the figure the agreement is filled in with, and the
    next visit is the only place it would otherwise live.
    """
    supplier_id = _tidy(supplier_id)
    if not supplier_id:
        raise ValueError("That contact is missing its id — reload the page.")
    visited = _day(visited_on, "visit date") or date.today()
    follow = _day(follow_up_on, "follow-up date")
    if follow is not None and follow < visited:
        raise ValueError("A follow-up cannot fall before the visit itself.")
    row = db.execute(
        "INSERT INTO supplier_visit (supplier_id, visited_on, note, follow_up_on, "
        "follow_up_note, created_by) VALUES (?::uuid, ?, ?, ?, ?, ?) RETURNING id",
        (
            supplier_id,
            visited,
            _tidy(note),
            follow,
            _tidy(follow_up_note),
            _tidy(by) or "team",
        ),
    ).fetchone()
    agreed = _percent(commission)
    if agreed:
        db.execute(
            "UPDATE supplier SET commission_pct = ?, updated_at = now() "
            "WHERE id = ?::uuid",
            (float(agreed), supplier_id),
        )
    return {
        "id": str(row["id"]),
        "visited_on": visited.isoformat(),
        "follow_up_on": follow.isoformat() if follow else "",
        "commission": agreed,
    }


def save_commission(db, supplier_id, value) -> None:
    """Write the agreed commission onto a contact.

    Used for a hotel, airline or other contact whose form has no guest-page
    block: the B&B form already carries this field, so the two paths never
    run for the same save.
    """
    supplier_id = _tidy(supplier_id)
    agreed = _percent(value)
    if not supplier_id or not agreed:
        return
    db.execute(
        "UPDATE supplier SET commission_pct = ?, updated_at = now() "
        "WHERE id = ?::uuid",
        (float(agreed), supplier_id),
    )


def follow_ups_due(rows, visits: dict[str, list[dict]]) -> list[dict]:
    """The visits whose follow-up falls this week or has already passed.

    Returned earliest date first, each carrying the contact it belongs to, so
    the page can be read as a list of calls to make rather than a list of files.
    """
    due = []
    for row in rows:
        for visit in visits.get(row.get("id", ""), []):
            if visit["due_this_week"] or visit["overdue"]:
                due.append({**visit, "supplier": row})
    due.sort(key=lambda visit: visit["follow_up_on"] or "")
    return due
