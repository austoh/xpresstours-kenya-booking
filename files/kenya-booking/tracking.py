"""Live map for one trip: where the driver is, where the guest is, which stop is next.

Two people open two links, and each link shows the same map. The phone sends its
own position every few seconds, so the other side sees how far away it is and in
which direction. The driver presses one button when the guest is in the car; that
records the stop and turns the map to the next one.

Nothing here needs an account. The links carry a long random token, and the token
is the only key: it is the guest's link or the driver's link, and it cannot be
guessed. A trip gets one pair of links, and starting a trip again reuses them so
a link already sent to a guest keeps working.

The positions are kept only while a trip is running: starting again clears them,
and they are never shown to anyone without the link.
"""

from __future__ import annotations

import secrets

import places

DRIVER = "driver"
GUEST = "guest"
SIDES = (DRIVER, GUEST)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS trip_track (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id     uuid NOT NULL REFERENCES booking(id) ON DELETE CASCADE,
    driver_token   text NOT NULL UNIQUE,
    guest_token    text NOT NULL UNIQUE,
    started_at     timestamptz NOT NULL DEFAULT now(),
    started_by     text NOT NULL DEFAULT '',
    UNIQUE (booking_id)
);

-- One row per stop on the day, in the order the driver meets them. The first is
-- the pickup; the next is where the trip goes after that. `lat`/`lng` are empty
-- when the office only wrote a name, and then the map shows the name and a
-- directions link instead of a pin.
CREATE TABLE IF NOT EXISTS trip_track_stop (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    track_id      uuid NOT NULL REFERENCES trip_track(id) ON DELETE CASCADE,
    seq           int NOT NULL,
    title         text NOT NULL DEFAULT '',
    detail        text NOT NULL DEFAULT '',
    lat           double precision,
    lng           double precision,
    confirmed_at  timestamptz,
    confirmed_by  text NOT NULL DEFAULT '',
    UNIQUE (track_id, seq)
);

-- The last position each phone sent. One row per side, replaced on every ping,
-- so the table cannot grow while a trip runs.
CREATE TABLE IF NOT EXISTS trip_track_ping (
    track_id  uuid NOT NULL REFERENCES trip_track(id) ON DELETE CASCADE,
    side      text NOT NULL,
    lat       double precision NOT NULL,
    lng       double precision NOT NULL,
    accuracy  double precision,
    at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (track_id, side)
);
"""


def ensure_schema(db) -> None:
    # Comment lines go before splitting: a comment can carry a semicolon of its
    # own, and splitting on that would send half a sentence as SQL.
    body = "\n".join(
        line for line in _SCHEMA.splitlines()
        if not line.strip().startswith("--")
    )
    for statement in body.split(";"):
        if statement.strip():
            db.execute(statement)


def _token() -> str:
    """A long link that cannot be guessed and does not name the trip."""
    return secrets.token_urlsafe(18)


def _place(text) -> tuple[float | None, float | None]:
    """The pin for a written place, when the office gave coordinates or a link."""
    pin = places.coordinates(text)
    if not pin:
        return None, None
    lat, lng = pin.split(",")
    return float(lat), float(lng)


def stops_for(booking) -> list[dict]:
    """The stops the driver works down: the pickup first, then the destination."""
    meet = (booking.get("trip_meet_point") or booking.get("pickup_point") or "").strip()
    lat, lng = _place(meet)
    stops = [
        {
            "seq": 1,
            "title": "Meet the guest",
            "detail": meet or "The meeting point is set by the office.",
            "lat": lat,
            "lng": lng,
        }
    ]
    # The office can pin the next stop, or just name it. A name still works:
    # the map shows the stop and the directions button opens it in Maps.
    next_stop = (booking.get("trip_next_stop") or "").strip()
    destination = next_stop or places.destination_name(booking)
    if destination:
        lat, lng = _place(next_stop)
        name = destination.split(",")[0].strip()
        # Pasting only coordinates would read "To -4.2932": use the trip's own
        # place name for the heading and keep the pin for the map.
        if not any(character.isalpha() for character in name):
            name = places.destination_name(booking).split(",")[0].strip() or "the next stop"
        stops.append(
            {
                "seq": len(stops) + 1,
                "title": name,
                "detail": destination,
                "lat": lat,
                "lng": lng,
            }
        )
    return stops


def start(db, booking, by: str = "") -> dict:
    """Open the map for this trip, or open it again with the same two links."""
    found = db.execute(
        "SELECT id::text AS id, driver_token, guest_token, started_at "
        "FROM trip_track WHERE booking_id = ?::uuid",
        (booking["id"],),
    ).fetchone()
    if found is None:
        found = db.execute(
            "INSERT INTO trip_track (booking_id, driver_token, guest_token, "
            "started_by) VALUES (?::uuid, ?, ?, ?) "
            "RETURNING id::text AS id, driver_token, guest_token, started_at",
            (booking["id"], _token(), _token(), (by or "")[:80]),
        ).fetchone()
    else:
        db.execute(
            "UPDATE trip_track SET started_at = now(), started_by = ? "
            "WHERE id = ?::uuid",
            ((by or "")[:80], found["id"]),
        )
    # Starting again means today's stops and positions, not last week's.
    db.execute("DELETE FROM trip_track_stop WHERE track_id = ?::uuid", (found["id"],))
    db.execute("DELETE FROM trip_track_ping WHERE track_id = ?::uuid", (found["id"],))
    for stop in stops_for(booking):
        db.execute(
            "INSERT INTO trip_track_stop (track_id, seq, title, detail, lat, lng) "
            "VALUES (?::uuid, ?, ?, ?, ?, ?)",
            (found["id"], stop["seq"], stop["title"], stop["detail"],
             stop["lat"], stop["lng"]),
        )
    return {
        "id": found["id"],
        "driver_token": found["driver_token"],
        "guest_token": found["guest_token"],
    }


def ensure(db, booking, by: str = "") -> dict:
    """The trip's links, opening the map only when it is not open yet.

    Unlike ``start`` this never clears a running trip: it is what the briefing
    email uses, so sending the driver their link cannot wipe today's positions.
    """
    found = for_booking(db, booking["id"])
    if found is not None:
        return found
    return start(db, booking, by=by)


def for_booking(db, booking_id) -> dict | None:
    """The links for this trip, or nothing when nobody has opened the map yet."""
    if not booking_id:
        return None
    return db.execute(
        "SELECT id::text AS id, driver_token, guest_token, "
        "to_char(started_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS started_at "
        "FROM trip_track WHERE booking_id = ?::uuid",
        (str(booking_id),),
    ).fetchone()


def find_by_token(db, token: str) -> tuple[dict, str] | None:
    """The trip a link belongs to, and which side of it the link is for."""
    token = (token or "").strip()
    if not token:
        return None
    track = db.execute(
        "SELECT t.id::text AS id, t.booking_id::text AS booking_id, "
        "t.driver_token, t.guest_token, b.reference, b.contact_name, "
        "b.package_name, b.trip_meet_point, b.pickup_point "
        "FROM trip_track t JOIN booking b ON b.id = t.booking_id "
        "WHERE t.driver_token = ? OR t.guest_token = ?",
        (token, token),
    ).fetchone()
    if track is None:
        return None
    role = DRIVER if secrets.compare_digest(token, track["driver_token"]) else GUEST
    return track, role


def state(db, track_id) -> dict:
    """Everything the two maps draw: the stops, where each side is, what is next."""
    stops = [
        {
            "seq": row["seq"],
            "title": row["title"] or "",
            "detail": row["detail"] or "",
            "lat": row["lat"],
            "lng": row["lng"],
            "confirmed_at": row["confirmed_at"].isoformat() if row["confirmed_at"] else "",
            "confirmed_by": row["confirmed_by"] or "",
        }
        for row in db.execute(
            "SELECT seq, title, detail, lat, lng, confirmed_at, confirmed_by "
            "FROM trip_track_stop WHERE track_id = ?::uuid ORDER BY seq",
            (str(track_id),),
        ).fetchall()
    ]
    current = next((stop for stop in stops if not stop["confirmed_at"]), None)
    for stop in stops:
        stop["current"] = bool(current and stop["seq"] == current["seq"])
    pings = {}
    for row in db.execute(
        "SELECT side, lat, lng, accuracy, at FROM trip_track_ping "
        "WHERE track_id = ?::uuid",
        (str(track_id),),
    ).fetchall():
        pings[row["side"]] = {
            "lat": row["lat"],
            "lng": row["lng"],
            "accuracy": row["accuracy"],
            "at": row["at"].isoformat() if row["at"] else "",
        }
    return {
        "stops": stops,
        "current": current["seq"] if current else None,
        "done": current is None,
        "pings": pings,
    }


def ping(db, track_id, side: str, lat, lng, accuracy=None) -> None:
    """Store where one phone says it is. The newer reading always wins."""
    if side not in SIDES:
        raise ValueError("unknown side")
    db.execute(
        "INSERT INTO trip_track_ping (track_id, side, lat, lng, accuracy, at) "
        "VALUES (?::uuid, ?, ?, ?, ?, now()) "
        "ON CONFLICT (track_id, side) DO UPDATE SET lat = EXCLUDED.lat, "
        "lng = EXCLUDED.lng, accuracy = EXCLUDED.accuracy, at = now()",
        (str(track_id), side, float(lat), float(lng), accuracy),
    )


def confirm(db, track_id, by: str = "") -> dict | None:
    """The driver says the current stop is done. Returns the new current stop."""
    stops = state(db, track_id)
    current = stops["current"]
    if current is None:
        return None
    db.execute(
        "UPDATE trip_track_stop SET confirmed_at = now(), confirmed_by = ? "
        "WHERE track_id = ?::uuid AND seq = ? AND confirmed_at IS NULL",
        ((by or "")[:80], str(track_id), current),
    )
    return state(db, track_id)
