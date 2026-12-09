"""Leave: booking it, approving it, and the days that count.

The office needs one place for annual leave, sick leave, maternity and the rest,
with the same rules every time: how many days a request really costs, what the
person has left, who is away today, and a reminder before a leave date arrives
rather than after. This module holds the rules and the queries; the pages that
show them and the emails that go with them live in ``app.py``.

Two details decide most of the arithmetic:

*Days, not dates.* A request is counted in working days for the leave types
that work that way — weekends and public holidays are not charged — and in
calendar days for maternity and paternity, which run through the calendar.

*The leave year.* The contract gives annual leave after each twelve months of
service, so the year runs from the start date on the person's contract when the
office has recorded one, and from January otherwise. Entitlement, taken days and
what is left are all read over that window.

The day counts in ``leave_type`` are defaults, seeded once: they can be changed
on the page without touching code, because the figures that apply to a member of
staff are agreed with them, not fixed here. Maternity, paternity and sick leave
follow the Employment Act, 2007 — the notes on each type say so, and the office
should confirm the numbers against the Act.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable

MAX_REQUEST_DAYS = 365

STATUSES = {
    "pending": "Waiting for the manager",
    "approved": "Approved",
    "declined": "Not approved",
    "cancelled": "Cancelled",
}


# --------------------------------------------------------------- what is set up


def types(db) -> list[dict]:
    """The leave types, in the order the page shows them."""
    return db.execute(
        "SELECT code, label, days_per_year, working_days_only, paid, note "
        "FROM leave_type ORDER BY sort_order, label"
    ).fetchall()


def type_for(db, code: str):
    return db.execute(
        "SELECT code, label, days_per_year, working_days_only, paid, note "
        "FROM leave_type WHERE code = ?",
        (code,),
    ).fetchone()


def set_allowance(db, code: str, days) -> dict:
    """Change how many days a kind of leave allows in one leave year.

    The figures live in the database rather than in the code, because the
    allowance is agreed with each member of staff. Zero means no cap: the days
    are still recorded, but nothing is counted against a limit.
    """
    leave_type = type_for(db, (code or "").strip())
    if leave_type is None:
        raise ValueError("That kind of leave is not one the office keeps.")
    label = leave_type["label"]
    text = str(days if days is not None else "").strip().replace(",", ".")
    if not text:
        raise ValueError(f"Give {label} a number of days — 0 means no cap.")
    try:
        value = float(text)
    except ValueError:
        raise ValueError(
            f"“{text}” is not a number of days. Use a figure like 21 or 10.5."
        ) from None
    if value < 0 or value > MAX_REQUEST_DAYS:
        raise ValueError(
            f"{label} has to be between 0 and {MAX_REQUEST_DAYS} days. "
            "Use 0 for no cap."
        )
    value = round(value, 1)
    row = db.execute(
        "UPDATE leave_type SET days_per_year = ? WHERE code = ? "
        "RETURNING code, label, days_per_year, working_days_only, paid, note",
        (value, leave_type["code"]),
    ).fetchone()
    return row


# ------------------------------------------------------------- public holidays


def holidays(db, first: date | None = None, last: date | None = None) -> list[dict]:
    """The gazetted days the office has entered, oldest first."""
    sql = "SELECT id::text AS id, to_char(day, 'YYYY-MM-DD') AS day, name FROM public_holiday"
    params: tuple = ()
    if first and last:
        sql += " WHERE day BETWEEN ?::date AND ?::date"
        params = (first, last)
    sql += " ORDER BY day"
    return db.execute(sql, params).fetchall()


def holiday_set(db, first: date, last: date) -> set[date]:
    """The holiday dates in a window, for counting leave that skips them."""
    rows = db.execute(
        "SELECT day FROM public_holiday WHERE day BETWEEN ?::date AND ?::date",
        (first, last),
    ).fetchall()
    return {row["day"] for row in rows}


def add_holiday(db, day, name: str) -> dict:
    """Add a public holiday. A day already in the list is corrected, not doubled."""
    day = _day(day, "the holiday date")
    name = (name or "").strip()
    if not name:
        raise ValueError("Give the holiday a name — for example “Madaraka Day”.")
    if len(name) > 80:
        raise ValueError("That name is too long — keep it to a few words.")
    row = db.execute(
        "INSERT INTO public_holiday (day, name) VALUES (?::date, ?) "
        "ON CONFLICT (day) DO UPDATE SET name = excluded.name "
        "RETURNING id::text AS id, to_char(day, 'YYYY-MM-DD') AS day, name",
        (day, name),
    ).fetchone()
    return row


def remove_holiday(db, holiday_id) -> bool:
    if not holiday_id:
        return False
    cursor = db.execute(
        "DELETE FROM public_holiday WHERE id = ?::uuid", (str(holiday_id),)
    )
    return bool(cursor.rowcount)


# ------------------------------------------------------------------- the maths


def working_days(start: date, end: date, closed: Iterable[date] = ()) -> int:
    """Monday to Friday between two dates, less the public holidays in them."""
    closed = set(closed)
    count = 0
    day = start
    while day <= end:
        if day.weekday() < 5 and day not in closed:
            count += 1
        day += timedelta(days=1)
    return count


def calendar_days(start: date, end: date) -> int:
    return (end - start).days + 1


def count_days(leave_type, start: date, end: date, closed: Iterable[date] = ()) -> int:
    """What a request costs: working days, or every day for the long leave."""
    if leave_type["working_days_only"]:
        return working_days(start, end, closed)
    return calendar_days(start, end)


def year_bounds(db, user_id, today: date | None = None) -> tuple[date, date]:
    """The twelve months the person's leave is counted over.

    From the contract's start date when the office has recorded one, so leave is
    earned after a year of service as the contract says; January to December
    otherwise.
    """
    today = today or date.today()
    row = db.execute(
        "SELECT starts_on FROM staff_document "
        "WHERE user_id = ?::uuid AND kind = 'contract' AND starts_on IS NOT NULL "
        "ORDER BY starts_on DESC LIMIT 1",
        (str(user_id),),
    ).fetchone()
    start = row["starts_on"] if row else date(today.year, 1, 1)
    if start is None:
        start = date(today.year, 1, 1)
    try:
        this_year = start.replace(year=today.year)
    except ValueError:  # 29 February
        this_year = start.replace(year=today.year, day=28)
    if this_year > today:
        try:
            this_year = start.replace(year=today.year - 1)
        except ValueError:
            this_year = start.replace(year=today.year - 1, day=28)
    try:
        following = this_year.replace(year=this_year.year + 1)
    except ValueError:
        following = this_year.replace(year=this_year.year + 1, day=28)
    return this_year, following - timedelta(days=1)


_SELECT = """
SELECT r.id::text AS id,
       r.user_id::text AS user_id,
       u.full_name AS person_name,
       u.email AS person_email,
       r.type_code,
       t.label AS type_label,
       to_char(r.starts_on, 'YYYY-MM-DD') AS starts_on,
       to_char(r.ends_on, 'YYYY-MM-DD') AS ends_on,
       r.starts_on AS starts_day,
       r.ends_on AS ends_day,
       r.days,
       r.reason,
       r.status,
       r.decision_note,
       r.decided_by,
       to_char(r.decided_at, 'YYYY-MM-DD') AS decided_on,
       to_char(r.created_at, 'YYYY-MM-DD') AS raised_on
  FROM leave_request r
  JOIN team_user u ON u.id = r.user_id
  JOIN leave_type t ON t.code = r.type_code
"""


def _shape(row) -> dict:
    out = dict(row)
    out["status_label"] = STATUSES.get(row["status"], row["status"])
    out["days"] = float(row["days"])
    if out["days"] == int(out["days"]):
        out["days"] = int(out["days"])
    out["paid"] = row["type_code"] not in ("unpaid",)
    return out


def requests(db, user_id=None, status=None, limit=200) -> list[dict]:
    sql = _SELECT
    clauses, params = [], []
    if user_id:
        clauses.append("r.user_id = ?::uuid")
        params.append(str(user_id))
    if status:
        clauses.append("r.status = ?")
        params.append(status)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY r.starts_on DESC, r.created_at DESC LIMIT ?"
    params.append(int(limit))
    return [_shape(row) for row in db.execute(sql, tuple(params)).fetchall()]


def get(db, request_id) -> dict | None:
    if not request_id:
        return None
    try:
        row = db.execute(_SELECT + " WHERE r.id = ?::uuid", (str(request_id),)).fetchone()
    except Exception:  # not a uuid, or the row is gone
        return None
    return _shape(row) if row else None


def pending(db) -> list[dict]:
    """Everything waiting for a decision, oldest request first."""
    rows = db.execute(_SELECT + " WHERE r.status = 'pending' ORDER BY r.created_at").fetchall()
    return [_shape(row) for row in rows]


def upcoming(db, days: int = 60, today: date | None = None) -> list[dict]:
    """Approved leave that has not finished yet — what the rota has to cover."""
    today = today or date.today()
    horizon = today + timedelta(days=days)
    rows = db.execute(
        _SELECT
        + " WHERE r.status = 'approved' AND r.ends_on >= ?::date AND r.starts_on <= ?::date"
        " ORDER BY r.starts_on, u.full_name",
        (today, horizon),
    ).fetchall()
    return [_shape(row) for row in rows]


def away_today(db, today: date | None = None) -> list[dict]:
    today = today or date.today()
    rows = db.execute(
        _SELECT
        + " WHERE r.status = 'approved' AND r.starts_on <= ?::date AND r.ends_on >= ?::date"
        " ORDER BY u.full_name",
        (today, today),
    ).fetchall()
    return [_shape(row) for row in rows]


def balance(db, user_id, today: date | None = None) -> list[dict]:
    """Each type with what is allowed this leave year, taken, and left."""
    today = today or date.today()
    first, last = year_bounds(db, user_id, today)
    rows = db.execute(
        "SELECT type_code, "
        "SUM(CASE WHEN status = 'approved' THEN days ELSE 0 END) AS taken, "
        "SUM(CASE WHEN status = 'pending' THEN days ELSE 0 END) AS waiting "
        "FROM leave_request "
        "WHERE user_id = ?::uuid AND starts_on BETWEEN ?::date AND ?::date "
        "GROUP BY type_code",
        (str(user_id), first, last),
    ).fetchall()
    used = {row["type_code"]: row for row in rows}
    out = []
    for leave_type in types(db):
        row = used.get(leave_type["code"])
        taken = float(row["taken"] or 0) if row else 0.0
        waiting = float(row["waiting"] or 0) if row else 0.0
        allowed = float(leave_type["days_per_year"]) if leave_type["days_per_year"] else None
        left = None if allowed is None else round(allowed - taken, 1)
        out.append(
            {
                **leave_type,
                "allowed": _number(allowed) if allowed is not None else None,
                "taken": _number(taken),
                "waiting": _number(waiting),
                "left": _number(left) if left is not None else None,
                "over": bool(left is not None and left < 0),
                "year_from": first.strftime("%-d %b %Y"),
                "year_to": last.strftime("%-d %b %Y"),
            }
        )
    return out


def _number(value):
    if value is None:
        return None
    value = float(value)
    return int(value) if value == int(value) else round(value, 1)


# ---------------------------------------------------------------- applying


def add(db, user_id, type_code, starts_on, ends_on, reason: str = "") -> dict:
    """Book leave for one person, after checking it makes sense."""
    leave_type = type_for(db, (type_code or "").strip())
    if leave_type is None:
        raise ValueError("Choose the kind of leave.")
    start = _day(starts_on, "the first day")
    end = _day(ends_on or starts_on, "the last day")
    if end < start:
        raise ValueError("The last day is before the first day.")
    if (end - start).days + 1 > MAX_REQUEST_DAYS:
        raise ValueError("That is more than a year — book it in shorter pieces.")
    reason = (reason or "").strip()
    if len(reason) > 500:
        raise ValueError("That reason is a bit long — keep it to a couple of sentences.")

    first, last = year_bounds(db, user_id)
    closed = holiday_set(db, start, end)
    days = count_days(leave_type, start, end, closed)
    if days <= 0:
        raise ValueError(
            "Those dates are all weekend or public holiday — there is no working day to take."
        )

    clash = db.execute(
        "SELECT to_char(starts_on, 'YYYY-MM-DD') AS starts_on, "
        "to_char(ends_on, 'YYYY-MM-DD') AS ends_on "
        "FROM leave_request "
        "WHERE user_id = ?::uuid AND status IN ('pending', 'approved') "
        "AND starts_on <= ?::date AND ends_on >= ?::date LIMIT 1",
        (str(user_id), end, start),
    ).fetchone()
    if clash:
        raise ValueError(
            f"There is already leave booked for {clash['starts_on']} to "
            f"{clash['ends_on']}. Cancel that one first, or pick other dates."
        )

    row = db.execute(
        "INSERT INTO leave_request "
        "(user_id, type_code, starts_on, ends_on, days, reason) "
        "VALUES (?::uuid, ?, ?::date, ?::date, ?, ?) "
        "RETURNING id::text AS id",
        (str(user_id), leave_type["code"], start, end, days, reason),
    ).fetchone()
    out = get(db, row["id"])
    out["leave_year"] = (first.strftime("%-d %b %Y"), last.strftime("%-d %b %Y"))
    return out


def decide(
    db,
    request_id,
    approved: bool,
    note: str = "",
    decided_by: str = "",
) -> dict:
    """Approve or decline one request, once."""
    request_row = get(db, request_id)
    if request_row is None:
        raise ValueError("That request has gone — reload the page.")
    if request_row["status"] != "pending":
        raise ValueError(
            f"{request_row['person_name']}'s request was already "
            f"{request_row['status_label'].lower()}."
        )
    note = (note or "").strip()
    if len(note) > 500:
        raise ValueError("That note is a bit long — keep it to a couple of sentences.")
    status = "approved" if approved else "declined"
    db.execute(
        "UPDATE leave_request SET status = ?, decision_note = ?, decided_by = ?, "
        "decided_at = now() WHERE id = ?::uuid",
        (status, note, decided_by[:120], str(request_id)),
    )
    out = get(db, request_id)
    out["balance_after"] = [
        row for row in balance(db, out["user_id"]) if row["code"] == out["type_code"]
    ]
    return out


def cancel(db, request_id, user_id=None) -> dict:
    """Take back a request before it is decided (or before it starts)."""
    request_row = get(db, request_id)
    if request_row is None:
        raise ValueError("That request has gone — reload the page.")
    if user_id and request_row["user_id"] != str(user_id):
        raise ValueError("That is somebody else's leave.")
    if request_row["status"] not in ("pending", "approved"):
        raise ValueError("That request is already closed.")
    if request_row["status"] == "approved" and _started(request_row):
        raise ValueError("That leave has already started — speak to the manager.")
    db.execute(
        "UPDATE leave_request SET status = 'cancelled' WHERE id = ?::uuid",
        (str(request_id),),
    )
    return get(db, request_id)


def _started(request_row: dict) -> bool:
    try:
        start = date.fromisoformat(request_row["starts_on"])
    except (TypeError, ValueError):
        return False
    return start <= date.today()


# ------------------------------------------------------------------ reminders


def awaiting_reminder(db, today: date | None = None, quiet_days: int = 1) -> list[dict]:
    """Requests still undecided after a day, not yet reminded about today."""
    today = today or date.today()
    cutoff = today - timedelta(days=quiet_days)
    rows = db.execute(
        _SELECT
        + " WHERE r.status = 'pending' AND r.created_at::date <= ?::date"
        " AND (r.reminded_on IS NULL OR r.reminded_on < ?::date)"
        " ORDER BY r.created_at",
        (cutoff, today),
    ).fetchall()
    return [_shape(row) for row in rows]


def starting_soon(db, today: date | None = None, days: int = 3) -> list[dict]:
    """Approved leave that begins within a few days, not yet reminded about."""
    today = today or date.today()
    horizon = today + timedelta(days=days)
    rows = db.execute(
        _SELECT
        + " WHERE r.status = 'approved' AND r.starts_on BETWEEN ?::date AND ?::date"
        " AND (r.reminded_on IS NULL OR r.reminded_on < ?::date)"
        " ORDER BY r.starts_on, u.full_name",
        (today, horizon, today),
    ).fetchall()
    return [_shape(row) for row in rows]


def mark_reminded(db, request_ids, day: date | None = None) -> int:
    """Note that everybody has been told, so it is said once a day."""
    day = day or date.today()
    ids = [str(item) for item in request_ids if item]
    if not ids:
        return 0
    cursor = db.execute(
        "UPDATE leave_request SET reminded_on = ?::date WHERE id = ANY(?::uuid[])",
        (day, ids),
    )
    return cursor.rowcount


# --------------------------------------------------------------------- helpers


def _day(value, what: str) -> date:
    if isinstance(value, date):
        return value
    text = (value or "").strip()
    if not text:
        raise ValueError(f"Give {what} — for example 2026-03-02.")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"{what.capitalize()} should look like 2026-03-02 (year-month-day)."
        ) from None


def pretty(value) -> str:
    """A date the way the page reads it: 2 Mar 2026."""
    if isinstance(value, date):
        return value.strftime("%-d %b %Y")
    try:
        return date.fromisoformat(str(value)).strftime("%-d %b %Y")
    except (TypeError, ValueError):
        return str(value or "")
