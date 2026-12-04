"""Live domestic fares and seat availability, straight from an airline feed.

The stored table in ``ticket_desk`` is what we quote until a guest asks for a
specific route and date. Once they do, this module asks the airline system for
real, bookable offers and the panel shows those instead — with how many seats are
left and when the fare stops being held.

Two providers, chosen with ``FLIGHT_FEED`` (or whichever one has keys):

``amadeus``
    Amadeus for Developers, Flight Offers Search v2. It is the only one of the
    two that returns ``numberOfBookableSeats``, so it answers "how many seats are
    left" exactly. Its self-service catalogue excludes low-cost carriers, so
    Jambojet and Fly540 will not appear there even when they fly the route.

``duffel``
    Duffel's Flights API. Broadest content (300+ airlines, Kenya Airways is a
    direct connection), and the offer itself is the availability: an offer only
    exists while the airline will sell it, and it expires, typically in 30
    minutes. Duffel does not publish a seat count, so the panel shows the expiry
    instead of a number.

Nothing here is called unless keys are present. No keys, no network call, and the
panel keeps quoting the stored table with its checked date — which is the honest
fallback, not a pretend live price.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import urllib.error
import urllib.parse
import urllib.request

# How long a search stays warm. Airline prices move, but hammering the provider
# on every keystroke would burn the quota and change nothing.
CACHE_SECONDS = 300

FEED = (os.environ.get("FLIGHT_FEED") or "").strip().lower()

_cache: dict[tuple, tuple[float, dict]] = {}
_amadeus_token: dict = {"token": None, "expires_at": 0.0}


# Amadeus returns a carrier code, not a name, in a search. These are the domestic
# carriers whose codes we are sure of; anything else is shown by its code.
AIRLINE_NAMES = {"KQ": "Kenya Airways", "JM": "Jambojet", "5H": "Fly540"}


class FeedUnavailable(Exception):
    """The feed could not answer — not configured, refused, or down."""


def provider() -> str | None:
    """Which feed will answer, or None when none is configured."""
    if FEED in ("amadeus", "duffel"):
        return FEED
    if _duffel_token() and FEED != "amadeus":
        return "duffel"
    if _amadeus_id() and _amadeus_secret():
        return "amadeus"
    return None


def configured() -> bool:
    return provider() is not None


def _duffel_token() -> str:
    return (os.environ.get("DUFFEL_ACCESS_TOKEN") or "").strip()


def _amadeus_id() -> str:
    return (os.environ.get("AMADEUS_CLIENT_ID") or "").strip()


def _amadeus_secret() -> str:
    return (os.environ.get("AMADEUS_CLIENT_SECRET") or "").strip()


def _amadeus_host() -> str:
    host = (os.environ.get("AMADEUS_HOST") or "test.api.amadeus.com").strip()
    return host.replace("https://", "").replace("http://", "").strip("/")


def _http(url: str, *, data: bytes | None = None, headers: dict | None = None,
          method: str | None = None, timeout: int = 20) -> dict:
    request = urllib.request.Request(
        url, data=data, headers=headers or {}, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:400]
        except Exception:  # noqa: BLE001 - the body is only for the log
            pass
        raise FeedUnavailable(f"HTTP {exc.code} from the flight feed: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise FeedUnavailable(f"Flight feed unreachable: {exc}") from exc


# --------------------------------------------------------------------- Amadeus
def _amadeus_access_token() -> str:
    now = time.time()
    if _amadeus_token["token"] and _amadeus_token["expires_at"] > now + 60:
        return _amadeus_token["token"]
    if not (_amadeus_id() and _amadeus_secret()):
        raise FeedUnavailable("Amadeus keys are not set.")
    body = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": _amadeus_id(),
            "client_secret": _amadeus_secret(),
        }
    ).encode()
    payload = _http(
        f"https://{_amadeus_host()}/v1/security/oauth2/token",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    token = payload.get("access_token")
    if not token:
        raise FeedUnavailable("Amadeus refused the client credentials.")
    _amadeus_token["token"] = token
    _amadeus_token["expires_at"] = now + float(payload.get("expires_in") or 1200)
    return token


def _hms(local_time: str) -> str:
    """'2027-02-11T06:00:00' -> '06:00'."""
    text = (local_time or "").replace(" ", "T")
    return text[11:16] if len(text) >= 16 else ""


def _amadeus_search(origin: str, destination: str, day: str, adults: int) -> dict:
    token = _amadeus_access_token()
    params = urllib.parse.urlencode(
        {
            "originLocationCode": origin,
            "destinationLocationCode": destination,
            "departureDate": day,
            "adults": max(adults, 1),
            "currencyCode": (os.environ.get("AMADEUS_CURRENCY") or "KES").strip(),
            "max": 10,
            "nonStop": "true",
        }
    )
    payload = _http(
        f"https://{_amadeus_host()}/v2/shopping/flight-offers?{params}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    offers = []
    for row in payload.get("data") or []:
        itinerary = (row.get("itineraries") or [{}])[0]
        segments = itinerary.get("segments") or []
        if not segments:
            continue
        first, last = segments[0], segments[-1]
        price = row.get("price") or {}
        try:
            amount = float(price.get("grandTotal") or price.get("total") or 0)
        except (TypeError, ValueError):
            continue
        carrier_code = first.get("carrierCode") or ""
        offers.append(
            {
                "id": row.get("id") or "",
                "airline": AIRLINE_NAMES.get(carrier_code, carrier_code),
                "flight": f"{first.get('carrierCode', '')}{first.get('number', '')}",
                "dep": _hms(first.get("departure", {}).get("at", "")),
                "arr": _hms(last.get("arrival", {}).get("at", "")),
                "stops": max(len(segments) - 1, 0),
                "total": round(amount),
                "currency": price.get("currency") or "KES",
                "seats": row.get("numberOfBookableSeats"),
                "expires": "",
            }
        )
    return {"provider": "amadeus", "offers": offers}


# ---------------------------------------------------------------------- Duffel
def _duffel_search(origin: str, destination: str, day: str, adults: int) -> dict:
    token = _duffel_token()
    if not token:
        raise FeedUnavailable("The Duffel token is not set.")
    body = {
        "data": {
            "slices": [
                {"origin": origin, "destination": destination, "departure_date": day}
            ],
            "passengers": [{"type": "adult"} for _ in range(max(adults, 1))],
            "cabin_class": "economy",
        }
    }
    payload = _http(
        "https://api.duffel.com/air/offer_requests?return_offers=true&supplier_timeout=20000",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Duffel-Version": (os.environ.get("DUFFEL_VERSION") or "v2").strip(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
        timeout=30,
    )
    offers = []
    for row in (payload.get("data") or {}).get("offers") or []:
        slices = row.get("slices") or []
        segments = (slices[0].get("segments") if slices else None) or []
        if not segments:
            continue
        first, last = segments[0], segments[-1]
        owner = row.get("owner") or {}
        carrier = first.get("marketing_carrier") or {}
        try:
            amount = float(row.get("total_amount") or 0)
        except (TypeError, ValueError):
            continue
        offers.append(
            {
                "id": row.get("id") or "",
                "airline": owner.get("name") or carrier.get("name") or "",
                "flight": f"{carrier.get('iata_code', '')}{carrier.get('flight_number', '')}",
                "dep": _hms(first.get("departing_at", "")),
                "arr": _hms(last.get("arriving_at", "")),
                "stops": max(len(segments) - 1, 0),
                "total": round(amount, 2),
                "currency": row.get("total_currency") or "KES",
                "seats": None,
                "expires": (row.get("expires_at") or "")[:19].replace("T", " "),
            }
        )
    return {"provider": "duffel", "offers": offers}


# ------------------------------------------------------------------ the search
def search(origin: str, destination: str, day: str, adults: int = 1) -> dict:
    """Live one-way offers for one route and date.

    Returns ``{"provider", "offers", "checked_at"}``. Raises ``FeedUnavailable``
    with a message safe to show to the desk, never to the guest.
    """
    origin = (origin or "").upper()
    destination = (destination or "").upper()
    if not (origin and destination and day) or origin == destination:
        raise FeedUnavailable("A search needs two different airports and a date.")

    key = (provider() or "", origin, destination, day, adults)
    hit = _cache.get(key)
    now = time.time()
    if hit and hit[0] > now:
        return hit[1]

    which = provider()
    if which == "duffel":
        result = _duffel_search(origin, destination, day, adults)
    elif which == "amadeus":
        result = _amadeus_search(origin, destination, day, adults)
    else:
        raise FeedUnavailable("No flight feed is configured.")

    # Kenyan travellers read the time their seat price was looked up in EAT,
    # whatever clock the server happens to keep.
    result["checked_at"] = datetime.now(ZoneInfo("Africa/Nairobi")).strftime("%H:%M")
    result["offers"].sort(key=lambda o: o["total"])
    _cache[key] = (now + CACHE_SECONDS, result)
    return result


def reset_cache() -> None:
    """Forget the warm searches (used by tests and after a config change)."""
    _cache.clear()
    _amadeus_token["token"] = None
    _amadeus_token["expires_at"] = 0.0
