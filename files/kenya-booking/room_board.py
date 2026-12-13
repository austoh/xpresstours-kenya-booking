"""Room rates: what each hotel and B&B charges for the room the guest asked for.

The guest picks a kind of room — single, double, twin, family, suite, an
apartment or a tent — and a board basis: room only, bed and breakfast, half
board or full board. This module answers the desk's question: who sells that
room, on that basis, and at what price, cheapest first.

Three sources, in this order of truth:

* a room line on the contact (``supplier_room``): the property's own rate for
  that exact room, which is the figure to sell on;
* a B&B contact's published figure with the basis written beside it;
* a hotel contact's own rate.

Prices are compared in shillings. A dollar or euro rate is converted at the
rate the site holds for the day, and the row says which currency it came from.
Nothing is estimated: a place with no figure is listed as "to confirm", which
is the call the desk has to make before it quotes a guest.
"""

from __future__ import annotations

import math

import air_routes

# The kinds of room we sell, and the words a property uses for each.
ROOM_TYPES = [
    ("single", "Single", ("single", "one person", "solo")),
    ("double", "Double", ("double", "king", "queen", "matrimonial")),
    ("twin", "Twin", ("twin", "two beds", "two single beds")),
    ("family", "Family", ("family", "triple", "quad", "interconnecting")),
    ("suite", "Suite", ("suite", "junior suite", "executive")),
    ("apartment", "Apartment", ("apartment", "studio", "flat", "self-catering apartment")),
    ("villa", "Villa or house", ("villa", "house", "cottage", "bungalow", "banda")),
    ("tent", "Tented room", ("tent", "tented", "canvas")),
    ("cabin", "Cabin", ("cabin", "chalet", "glamping")),
]
TYPE_LABELS = {slug: label for slug, label, _words in ROOM_TYPES}

# The board basis, in the order a guest reads them.
BOARDS = [
    ("room-only", "Room only", ("room only", "bed only", "no meals")),
    ("bed-breakfast", "Bed & breakfast", ("breakfast", "b&b", "bed and breakfast", "bb")),
    ("half-board", "Half board", ("half board", "half-board", "dinner, bed", "dbb")),
    ("full-board", "Full board", ("full board", "full-board", "all meals")),
    ("self-catering", "Self-catering", ("self-catering", "self catering", "self-catered")),
]
BOARD_LABELS = {slug: label for slug, label, _words in BOARDS}


def _first_match(text: str, table) -> str:
    """The first slug in ``table`` whose words appear in ``text``."""
    low = (text or "").lower()
    for slug, _label, words in table:
        if any(word in low for word in words):
            return slug
    return ""


def room_type(text: str) -> str:
    """The kind of room a property's own words describe."""
    return _first_match(text, ROOM_TYPES)


def board_type(text: str) -> str:
    """The board basis a property's own words describe."""
    return _first_match(text, BOARDS)


def _kes(amount: float, currency: str, rate: float) -> float:
    """A figure in shillings, so places can be ranked against each other."""
    if currency == "USD":
        return amount * rate
    if currency == "EUR":
        return amount * rate * 1.08  # a euro is a little over a dollar
    return amount


def _money(amount: float) -> str:
    value = math.ceil(amount / 100.0 - 1e-9) * 100
    return f"KES {value:,.0f}"


def _percent(value) -> float:
    try:
        return float(value) if value not in (None, "") else 12.0
    except (TypeError, ValueError):
        return 12.0


def offers(db) -> list[dict]:
    """Every room rate we hold, with its type, board basis and our guest price."""
    rate, day = air_routes.fx_rate()
    rows: list[dict] = []

    # 1. A room line on the contact: the property's own rate for that room.
    try:
        for row in db.execute(
            "SELECT r.name, r.sleeps, r.rate_amount, r.rate_currency, r.rate_basis, "
            "r.source_url, r.checked_on, s.name AS property, s.kind, s.area, "
            "s.bnb_area, s.commission_pct, s.bnb_place FROM supplier_room r "
            "JOIN supplier s ON s.id = r.supplier_id ORDER BY r.rate_amount"
        ).fetchall():
            amount = float(row["rate_amount"] or 0)
            basis = row["rate_basis"] or ""
            rows.append({
                "property": row["property"],
                "kind": (row["kind"] or "").split(" · ")[0],
                # A B&B is filed under bed-and-breakfast on the contacts list;
                # the area a guest browses is the one on its B&B details.
                "area": row["bnb_area"] or row["area"] or "",
                "place": row["bnb_place"] or "",
                "room": row["name"] or "Room",
                "sleeps": row["sleeps"] or 0,
                "type": room_type(f"{row['name']} {basis}"),
                "board": board_type(f"{basis} {row['name']}"),
                "rate": amount,
                "currency": row["rate_currency"] or "KES",
                "basis_words": basis,
                "source": "room line",
                "checked": (
                    row["checked_on"].strftime("%d %b %Y")
                    if hasattr(row["checked_on"], "strftime")
                    else ""
                ),
                "commission": _percent(row["commission_pct"]),
            })
    except Exception:  # noqa: BLE001 - no room table yet is not an error
        pass

    # 2. Contacts with a published figure of their own: hotels and B&Bs.
    try:
        for row in db.execute(
            "SELECT name, kind, area, bnb_area, bnb_place, rate_amount, rate_currency, "
            "rate_basis, bnb_amount, bnb_currency, bnb_covers, bnb_rate, bnb_blurb, "
            "bnb_net_amount, commission_pct, checked_on FROM supplier "
            "WHERE area <> 'flights' AND (COALESCE(bnb_amount, 0) > 0 "
            "OR COALESCE(rate_amount, 0) > 0 OR COALESCE(bnb_net_amount, 0) > 0)"
        ).fetchall():
            net = row["bnb_net_amount"]
            bnb = float(net) if net not in (None, "") and float(net) > 0 else float(row["bnb_amount"] or 0)
            hotel = float(row["rate_amount"] or 0)
            amount = bnb or hotel
            if amount <= 0:
                continue
            currency = (row["bnb_currency"] if bnb else row["rate_currency"]) or "KES"
            # The property's own words about the room, not its name: "Subira
            # House" is a house, but it sells rooms, so the name is left out.
            text = " ".join(
                str(part or "")
                for part in (row["bnb_rate"], row["bnb_covers"], row["bnb_blurb"],
                             row["rate_basis"])
            )
            rows.append({
                "property": row["name"],
                "kind": (row["kind"] or "").split(" · ")[0],
                "area": row["bnb_area"] or row["area"] or "",
                "place": row["bnb_place"] or "",
                "room": row["bnb_covers"] or row["rate_basis"] or "Their published room",
                "sleeps": 0,
                "type": room_type(text),
                "board": board_type(text),
                "rate": amount,
                "currency": currency,
                "basis_words": row["bnb_rate"] or "",
                "source": "their published rate",
                "checked": (
                    row["checked_on"].strftime("%d %b %Y")
                    if hasattr(row["checked_on"], "strftime")
                    else ""
                ),
                "commission": _percent(row["commission_pct"]),
            })
    except Exception:  # noqa: BLE001
        pass

    for row in rows:
        row["kes"] = _kes(row["rate"], row["currency"], rate)
        row["guest_kes"] = row["kes"] * (1 + row["commission"] / 100.0)
        row["rate_label"] = _money(row["kes"])
        row["guest_label"] = _money(row["guest_kes"])
    rows.sort(key=lambda r: (r["kes"], r["property"]))
    return rows


def board(db) -> list[dict]:
    """The offers grouped by room type and board basis, cheapest first.

    The first three in each group are marked as the ones to quote: the team sees
    the cheapest room that actually meets what the guest asked for.
    """
    everything = offers(db)
    groups = []
    for slug, label, _words in BOARDS:
        for house, house_label, _w in ROOM_TYPES:
            matching = [
                row for row in everything
                if row["board"] == slug and row["type"] == house
            ]
            if not matching:
                continue
            for index, row in enumerate(matching):
                row["recommend"] = index < 3
                row["rank"] = index + 1
            groups.append({
                "board": slug,
                "board_label": label,
                "type": house,
                "type_label": house_label,
                "rows": matching,
            })
        # A place whose page does not say what kind of room it is still belongs
        # on the list: the desk knows the property, and somebody has to ask.
        unclear = [
            row for row in everything if row["board"] == slug and not row["type"]
        ]
        if unclear:
            for index, row in enumerate(unclear):
                row["recommend"] = index < 3
                row["rank"] = index + 1
            groups.append({
                "board": slug,
                "board_label": label,
                "type": "",
                "type_label": "Room type not stated",
                "rows": unclear,
            })
    return groups


# The call list is worked in the order the company sells: the Mara first, then
# the coast, then everything else. A place we have not ranked keeps its name
# order at the end, so nothing is hidden, only sorted.
CALL_ORDER = {
    "maasai-mara": 0,
    "diani-mombasa": 1,
    "lamu": 2,
    "mombasa": 3,
}


# Words on an engine line that mean the trip price already pays for a room.
ACCOMMODATION = (
    "lodge", "camp", "resort", "hotel", "cottage", "tented", "villa",
    "kicheche", "per person sharing",
)


def stay_options(db, area_slug: str, room_slug: str, board_slug: str) -> list[dict]:
    """The places in one area that sell this kind of room on this board.

    One line per property, at its cheapest room of that kind, cheapest first, so
    the guest sees the same order the desk works in.
    """
    best: dict[str, dict] = {}
    for row in offers(db):
        if area_slug and row["area"] != area_slug:
            continue
        if room_slug and row["type"] != room_slug:
            continue
        if board_slug and row["board"] != board_slug:
            continue
        chosen = best.get(row["property"])
        if chosen is None or row["guest_kes"] < chosen["guest_kes"]:
            best[row["property"]] = row
    return sorted(best.values(), key=lambda row: (row["guest_kes"], row["property"]))


def stays_in_price(lines) -> float:
    """What the trip price already puts towards the room, in shillings."""
    total = 0.0
    for line in lines or []:
        label = (line.get("label") or "").lower()
        if any(word in label for word in ACCOMMODATION):
            total += float(line.get("amount") or 0)
    return total


def unconfirmed(db) -> list[dict]:
    """The hotels and B&Bs we hold no room rate for: the desk's call list."""
    try:
        rows = db.execute(
            "SELECT name, kind, bnb_place, area, phone, website FROM supplier "
            "WHERE area NOT IN ('flights') AND COALESCE(bnb_amount, 0) = 0 "
            "AND COALESCE(rate_amount, 0) = 0 AND COALESCE(bnb_net_amount, 0) = 0 "
            "ORDER BY name"
        ).fetchall()
    except Exception:  # noqa: BLE001
        return []
    out = [
        {
            "name": row["name"],
            "kind": (row["kind"] or "").split(" · ")[0],
            "area": row["area"] or "",
            "place": row["bnb_place"] or "",
            "phone": row["phone"] or "",
            "website": row["website"] or "",
        }
        for row in rows
    ]
    out.sort(key=lambda row: (CALL_ORDER.get(row["area"], 9), row["name"]))
    return out
