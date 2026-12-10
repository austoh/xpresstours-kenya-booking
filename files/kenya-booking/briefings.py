"""Briefing emails for the crew of a booked trip.

A booking is a guest, a trip and a date. Two people need different parts of it:

``driver``
    The day, the departure time, where to meet the guest, the route and the
    programme — so the vehicle is at the right gate at the right hour.

``ticketing``
    The party, the room, the camp and the nights — so the beds, the park fees
    and the transfers can be booked with the hotels and other suppliers.

The booking form cannot know a departure time or the road the driver should
take, so the team fills those in on the booking's "Brief the crew" screen.
Everything else is read off the booking itself. Nothing here sends anything: it
only builds the words, and ``app.py`` delivers them.

A builder returns ``(subject, plain_text, sections)``. A section is
``(heading, [(label, value), ...])``, and a value may contain newlines; app.py
turns the sections into the branded HTML, so the wording lives here and the
styling stays with every other email.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import places
import suppliers
from data import PACKAGE_BY_SLUG


def _clean(value) -> str:
    return str(value or "").strip()


def _pretty_date(text) -> str:
    """'2026-12-10' -> 'Thursday 10 December 2026'; anything else left alone."""
    try:
        day = datetime.strptime(_clean(text), "%Y-%m-%d").date()
    except ValueError:
        return _clean(text)
    return f"{day:%A} {day.day} {day:%B %Y}"


def _short_date(text) -> str:
    try:
        day = datetime.strptime(_clean(text), "%Y-%m-%d").date()
    except ValueError:
        return _clean(text) or "date to confirm"
    return f"{day.day} {day:%b %Y}"


def _nights(booking) -> int:
    package = PACKAGE_BY_SLUG.get(_clean(booking.get("package_slug")))
    if not package:
        return 0
    return int(package.get("nights") or 0)


def _duration(booking) -> str:
    nights = _nights(booking)
    if not nights:
        return "As agreed with the office"
    return f"{nights + 1} days / {nights} nights"


def _party(booking) -> str:
    adults = max(int(booking.get("adults") or 0), 0)
    children = max(int(booking.get("children") or 0), 0)
    parts = [f"{adults} adult" + ("" if adults == 1 else "s")]
    if children:
        parts.append(f"{children} child" + ("" if children == 1 else "ren"))
    return " + ".join(parts)


def _check_out(booking) -> str:
    nights = _nights(booking)
    try:
        start = date.fromisoformat(_clean(booking.get("travel_date")))
    except ValueError:
        return ""
    return (start + timedelta(days=nights)).isoformat() if nights else ""


def _team_notes(booking) -> str:
    """The newest office note, without its date stamp noise."""
    notes = _clean(booking.get("team_notes"))
    if not notes:
        return ""
    return notes.splitlines()[0].strip()


def suggested_accommodation(booking) -> str:
    """The sentence the ticketing desk usually starts from.

    Reads off the booking: the room they asked for, how many people, where and
    for how many nights. The team can edit it before it is sent.
    """
    nights = _nights(booking)
    room = _clean(booking.get("room_type")) or "Rooms"
    party = _party(booking)
    place = _clean(booking.get("package_name")) or "the camp"
    start = _pretty_date(booking.get("travel_date")) or "the travel date"
    if not nights:
        return (
            f"{room} for {party} at {place}, dates to be confirmed with the guest.\n"
            f"Confirm availability and send the written confirmation to the office."
        )
    return (
        f"{room} for {party} at {place}, {nights} night"
        f"{'' if nights == 1 else 's'} from {start}.\n"
        f"Confirm the beds and the park entry fees for {party}, then send the "
        f"confirmation to the office."
    )


def _text(title, sections) -> str:
    lines = [title.upper(), "-" * 56]
    for heading, rows in sections:
        lines.append("")
        lines.append(heading.upper())
        width = max(len(label) for label, _ in rows) + 1
        for label, value in rows:
            text = _clean(value) or "—"
            if "\n" in text:
                lines.append(f"{label}:")
                lines.extend(f"  {part}" for part in text.splitlines() if part.strip())
            else:
                lines.append(f"{(label + ':'):<{width}}  {text}")
    return "\n".join(lines)


def _live_map_row(map_url) -> list:
    """The driver's own live map, when the office has opened one for the trip.

    The link is the driver's alone: it carries the confirm button, so it is not
    the link the guest is given.
    """
    url = _clean(map_url)
    if not url:
        return []
    return [
        ("Your live map", url),
        (
            "How it works",
            "Open it on the day and tap Share my location. You will see the guest "
            "and how far away they are. When they are in the car, tap the confirm "
            "button and the map turns to the next stop.",
        ),
    ]


def _map_rows(booking, sheet) -> list:
    """Where to meet and where the trip goes, each with a tap-to-open link.

    A phone in the cab cannot read a landmark name and guess the gate, so the
    email carries the pin itself: coordinates when the office gave them, the
    place name otherwise, and the driving route between the two.
    """
    maps = places.place_maps(sheet.get("meet_point"), booking)
    rows = [("Meeting point", maps["meet_name"] or "To be confirmed")]
    if maps["meet"]:
        rows.append(("Open the meeting point", maps["meet"]))
    if maps["destination_name"]:
        rows.append(("Trip destination", maps["destination_name"]))
        if maps["destination"]:
            rows.append(("Open the destination", maps["destination"]))
    if maps["route"]:
        rows.append(("Driving route", maps["route"]))
    return rows


def driver_briefing(booking, driver_name, sheet, map_url="") -> tuple[str, str, list]:
    """The driver's day: when, where, who, and the road to take."""
    reference = _clean(booking.get("reference"))
    sections = [
        (
            "The day",
            [
                ("Guest", _clean(booking.get("full_name"))),
                ("Trip day", _pretty_date(booking.get("travel_date")) or "To be confirmed"),
                ("Departure time", _clean(sheet.get("departure_time")) or "To be confirmed"),
                (
                    "Meeting point",
                    _clean(sheet.get("meet_point"))
                    or _clean(booking.get("pickup_point"))
                    or "To be confirmed",
                ),
                ("Trip length", _duration(booking)),
                ("Travellers", _party(booking)),
            ],
        ),
        ("Maps and locations", _map_rows(booking, sheet) + _live_map_row(map_url)),
        (
            # The crew on the road ring the guest; they are never sent the
            # guest's email address. The office line is there if they need more.
            "Contact",
            [
                ("Guest phone", _clean(booking.get("phone"))),
                ("Office", "calitoshots@gmail.com · +254 793 847 917"),
            ],
        ),
        (
            "Route and programme",
            [("Plan", _clean(sheet.get("program")) or "As agreed with the office.")],
        ),
    ]

    # A cabin belongs to a flight; a package or a train briefing has none.
    cabin = _clean(booking.get("cabin"))
    if cabin:
        sections[0][1].append(("Cabin", cabin))

    notes = _team_notes(booking)
    if notes:
        sections.append(("From the office", [("Note", notes)]))
    guest_notes = _clean(booking.get("notes"))
    if guest_notes:
        sections.append(("From the guest", [("Note", guest_notes)]))

    subject = (
        f"Driver briefing — {reference}, {_clean(booking.get('full_name'))}, "
        f"{_short_date(booking.get('travel_date'))}"
    )
    title = f"Driver briefing · {reference}"
    return subject, _text(title, sections), sections


def ticketing_briefing(booking, staff_name, sheet, db=None) -> tuple[str, str, list]:
    """The ticketing desk's list: the beds, the nights, the people to book for.

    ``db`` is optional so the briefing still builds without a database; when it
    is given, the properties come from the contacts table, so a number corrected
    on the supplier page is the number in today's email.
    """
    reference = _clean(booking.get("reference"))
    nights = _nights(booking)
    start = _pretty_date(booking.get("travel_date"))
    end = _pretty_date(_check_out(booking))
    dates = (
        f"{start} to {end}" if start and end else (start or "To be confirmed")
    )
    instructions = _clean(sheet.get("accommodation_note")) or suggested_accommodation(
        booking
    )
    # Read once: the same list decides both the section and whether it appears.
    booking_partners = suppliers.for_package(booking.get("package_slug"), db=db)

    sections = [
        (
            "The booking",
            [
                ("Guest", _clean(booking.get("full_name"))),
                ("Reference", reference),
                ("Trip", _clean(booking.get("package_name"))),
                ("Travel dates", dates),
                ("Nights", str(nights) if nights else "To be confirmed"),
                ("Travellers", _party(booking)),
                ("Room asked for", _clean(booking.get("room_type")) or "No preference"),
                ("Pickup", _clean(booking.get("pickup_point")) or "Not chosen"),
            ],
        ),
        ("What to book", [("Instructions", instructions)]),
        *(
            [
                (
                    "Where to book",
                    [
                        (
                            supplier["name"],
                            f"{supplier['phone']} · {supplier['email']}\n{supplier['website']}",
                        )
                        for supplier in booking_partners
                    ],
                )
            ]
            if booking_partners
            else []
        ),
        (
            "The guest",
            [
                ("Phone", _clean(booking.get("phone"))),
                ("Email", _clean(booking.get("email"))),
            ],
        ),
    ]

    # A cabin belongs to a flight; a package or a train briefing has none.
    cabin = _clean(booking.get("cabin"))
    if cabin:
        sections[0][1].append(("Cabin", cabin))

    notes = _team_notes(booking)
    if notes:
        sections.append(("From the office", [("Note", notes)]))

    subject = (
        f"Ticketing briefing — {reference}, {_clean(booking.get('package_name'))}, "
        f"{_short_date(booking.get('travel_date'))}"
    )
    title = f"Ticketing & accommodation · {reference}"
    return subject, _text(title, sections), sections
