"""Who used the team area, for how long, and what they changed.

The owner's question is a short one — "what happened while I was away?" — and
this answers it without an analytics service: one row when somebody signs in, a
heartbeat while they work, and a line for every change they save.

Guests are not tracked. Only a browser that has signed in to the team area
writes to these tables, and a request that never reaches a change records
nothing but the visit itself.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

# The page that makes a change -> the words the owner would use for it. A new
# screen that is not listed here is simply not reported as a change, so add it
# when it is built rather than letting the report guess.
WRITE_LABELS = {
    "admin_booking_brief": "Saved or emailed a crew briefing",
    "admin_photo_delete": "Deleted a gallery photo",
    "admin_photo_hero": "Made a photo the hero",
    "admin_photos": "Added or arranged gallery photos",
    "admin_photos_outdated_remove": "Removed an outdated image",
    "admin_team": "Added a team account",
    "admin_team_update": "Changed a team account",
    "admin_update": "Updated a booking",
    "reconciliation_resolve": "Settled a money difference",
}

# Pages that are not "work" and would only add noise to the session list.
QUIET_ENDPOINTS = {"static", "admin_login", "admin_logout"}


# ------------------------------------------------------------------ writing
def start(conn, *, session_key: str, user_id: str | None, label: str, ip: str = "") -> int:
    """Open a visit. Returns its id, which the browser keeps for the visit."""
    row = conn.execute(
        """
        INSERT INTO team_session (session_key, user_id, label, ip)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (session_key, user_id, label, ip or None),
    ).fetchone()
    return int(row["id"])


def heartbeat(conn, session_id: int) -> None:
    """Mark the visit as still going: one page (or action) further on."""
    conn.execute(
        "UPDATE team_session SET last_seen_at = now(), requests = requests + 1 "
        " WHERE id = %s",
        (session_id,),
    )


def note(
    conn,
    session_id: int,
    *,
    user_id: str | None,
    label: str,
    action: str,
    detail: str = "",
    ip: str = "",
) -> None:
    """Record one change, so the report can say what the visit was for."""
    conn.execute(
        """
        INSERT INTO team_activity (session_id, user_id, label, action, detail, ip)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (session_id, user_id, label, action, detail or None, ip or None),
    )


def end(conn, session_id: int) -> None:
    """Close the visit when somebody signs out."""
    conn.execute(
        "UPDATE team_session SET ended_at = now(), "
        "       last_seen_at = GREATEST(last_seen_at, now()) "
        " WHERE id = %s AND ended_at IS NULL",
        (session_id,),
    )


# ------------------------------------------------------------------ reading
def sessions(conn, days: int = 7, limit: int = 200) -> list[dict]:
    """Every visit in the window, newest first, with what each one changed."""
    return conn.execute(
        """
        SELECT s.id::text AS id,
               s.label,
               s.user_id,
               s.ip,
               s.started_at,
               s.last_seen_at,
               s.ended_at,
               s.requests,
               COALESCE(
                   array_agg(a.action ORDER BY a.at) FILTER (WHERE a.id IS NOT NULL),
                   '{}'
               ) AS actions
          FROM team_session s
          LEFT JOIN team_activity a ON a.session_id = s.id
         WHERE s.started_at > now() - make_interval(days => %s)
         GROUP BY s.id
         ORDER BY s.started_at DESC
         LIMIT %s
        """,
        (max(int(days), 1), max(int(limit), 1)),
    ).fetchall()


def activity(conn, days: int = 7, limit: int = 300) -> list[dict]:
    """The individual changes in the window, newest first."""
    return conn.execute(
        """
        SELECT a.at, a.label, a.action, a.detail, a.ip, s.id::text AS session_id
          FROM team_activity a
          LEFT JOIN team_session s ON s.id = a.session_id
         WHERE a.at > now() - make_interval(days => %s)
         ORDER BY a.at DESC
         LIMIT %s
        """,
        (max(int(days), 1), max(int(limit), 1)),
    ).fetchall()


def time_on(row) -> str:
    """How long the visit lasted, in words: 'under a minute', '42 min', '2 h 5 min'."""
    end_at = row["ended_at"] or row["last_seen_at"]
    seconds = max(0, int((end_at - row["started_at"]).total_seconds()))
    if seconds < 60:
        return "under a minute"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if rest else f"{hours} h"


def still_here(row, now=None) -> bool:
    """True when nobody signed out and the last page was within five minutes."""
    if row["ended_at"]:
        return False
    now = now or datetime.now(timezone.utc)
    return (now - row["last_seen_at"]) < timedelta(minutes=5)


def summary(rows) -> dict:
    """The three numbers worth reading first."""
    people = {row["label"] for row in rows}
    total = 0
    for row in rows:
        end_at = row["ended_at"] or row["last_seen_at"]
        total += max(0, int((end_at - row["started_at"]).total_seconds()))
    minutes = total // 60
    hours, rest = divmod(minutes, 60)
    spent = f"{hours} h {rest} min" if hours else f"{rest} min"
    changes = sum(len(row["actions"] or []) for row in rows)
    return {
        "visits": len(rows),
        "people": len(people),
        "time": "under a minute" if total < 60 else spent,
        "changes": changes,
    }
