"""Map links for the places on a trip.

Nothing here needs an API key or a script: every link is a plain Google Maps
URL, so a driver in the cab and a guest on the beach both tap it and their own
maps app opens the exact pin.

A place is written the way the office already writes it — a landmark
("Wilson Airport, Nairobi"), a pair of coordinates ("-1.3217, 36.8148") or a
Google Maps link copied from a phone. ``resolve`` pulls the coordinates out of
any of those when it can, so the pin is exact instead of an approximate search
for the name.
"""

from __future__ import annotations

import re
from urllib.parse import quote_plus

from data import PICKUP_COORDS

SEARCH_URL = "https://www.google.com/maps/search/?api=1&query="
DIRECTIONS_URL = "https://www.google.com/maps/dir/?api=1"

# The three places a Maps link hides coordinates: a dropped pin (!3d…!4d…), a
# search for a point (?q=…, ?ll=…), and the map centre (@lat,lng,15z).
_PIN = re.compile(r"!3d(-?\d{1,3}\.\d+)!4d(-?\d{1,3}\.\d+)")
_QUERY = re.compile(
    r"[?&](?:q|query|ll|sll|center)=(-?\d{1,3}\.\d+)(?:,|%2C)+(-?\d{1,3}\.\d+)",
    re.I,
)
_CENTRE = re.compile(r"@(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)")
_PAIR = re.compile(r"(-?\d{1,3}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})")


def clean(text) -> str:
    return " ".join(str(text or "").split())


def coordinates(text) -> str:
    """The 'lat,lng' in a place, or '' when there is no pair to be sure of."""
    raw = clean(text)
    if not raw:
        return ""
    for pattern in (_PIN, _QUERY, _CENTRE, _PAIR):
        found = pattern.search(raw)
        if found:
            return f"{float(found.group(1)):.6f},{float(found.group(2)):.6f}"
    return ""


def resolve(place) -> str:
    """The pin to search: exact coordinates when given, else the name itself."""
    raw = clean(place)
    return coordinates(raw) or raw


def search_url(place) -> str:
    """A Maps link that opens this place, or '' when there is nothing to pin."""
    pin = resolve(place)
    return SEARCH_URL + quote_plus(pin) if pin else ""


def directions_url(origin, destination) -> str:
    """A driving route from the meeting point to the trip's destination."""
    end = resolve(destination)
    if not end:
        return ""
    url = f"{DIRECTIONS_URL}&destination={quote_plus(end)}"
    start = resolve(origin)
    if start:
        url += f"&origin={quote_plus(start)}"
    return url + "&travelmode=driving"


def destination_name(booking) -> str:
    """The trip's headline place, which Google Maps can pin by name."""
    name = clean(booking.get("package_name"))
    head = name.split(" & ")[0].strip()
    return f"{head}, Kenya" if head else ""


def place_maps(meet_point, booking) -> dict:
    """The pins for one booking's meeting point, falling back to its pickup.

    The office's own words win: a meeting point typed on the briefing screen
    beats the pickup point the guest chose, and either may carry coordinates.
    """
    meet = clean(meet_point)
    pickup = clean(booking.get("pickup_point"))
    pin = meet or PICKUP_COORDS.get(pickup) or pickup
    destination = destination_name(booking)
    return {
        "meet_name": meet or pickup,
        "meet": search_url(pin),
        "destination_name": destination,
        "destination": search_url(destination),
        "route": directions_url(pin, destination),
    }


def trip_maps(booking) -> dict:
    """Every pin a guest needs: where they are collected, and where they go."""
    pickup = clean(booking.get("pickup_point"))
    pin = PICKUP_COORDS.get(pickup) or pickup
    destination = destination_name(booking)
    return {
        "pickup_name": pickup,
        "pickup": search_url(pin),
        "destination_name": destination,
        "destination": search_url(destination),
        "route": directions_url(pin, destination),
    }
