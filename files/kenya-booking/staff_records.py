"""Staff records: what each person's job is, and the paperwork behind it.

The job description is not typed in a second time. It is the role's own wording
in team.py, so this page can never disagree with the job the account is set to:
change the job on the Accounts page and the description here changes with it.

What is stored is the signed paperwork — the contract, any agreement, the
confidentiality undertaking and the job description handed over — with its
dates, so the owner can see at a glance who is covered and what is about to
run out.
"""

from __future__ import annotations

import re
from datetime import date

import team

# The paperwork the desk actually keeps for a member of staff. "Job
# description" is here as well as on the page because what the page shows is
# the role's wording; the entry records that a copy was signed and handed over.
DOC_KINDS = {
    "contract": "Employment contract",
    "agreement": "Agreement",
    "job_description": "Job description",
    "confidentiality": "Confidentiality undertaking",
    "other": "Other paperwork",
}

# What each job is emailed for a booking, in the owner's words (see team.py).
BRIEFINGS = {
    None: "No crew briefing",
    "ticketing": "Ticketing & accommodation briefing",
    "driver": "Crew day briefing",
}

# A contract this close to its end date is called out rather than shown as
# simply running, so a renewal is not missed.
ENDING_SOON_DAYS = 30

_SELECT = """
SELECT d.id::text AS id,
       d.user_id::text AS user_id,
       d.kind,
       d.title,
       d.note,
       d.created_by,
       to_char(d.signed_on, 'YYYY-MM-DD') AS signed_on,
       to_char(d.starts_on, 'YYYY-MM-DD') AS starts_on,
       to_char(d.ends_on, 'YYYY-MM-DD') AS ends_on,
       u.full_name AS person_name,
       u.job_role AS person_role,
       u.permission_level AS person_level,
       u.is_active AS person_active
  FROM staff_document d
  JOIN team_user u ON u.id = d.user_id
"""


def tidy(value) -> str:
    """One line, no stray spaces — a pasted title often arrives with both."""
    return " ".join(str(value or "").split())


_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _uuid(value, message: str) -> str:
    """An id from the form, checked before it reaches the database.

    A blank or half-copied id would otherwise come back as a raw database error
    instead of a sentence the owner can act on.
    """
    text = tidy(value)
    if not _UUID_RE.match(text):
        raise ValueError(message)
    return text


def _day(value, what: str) -> date | None:
    """A date the owner typed, or None when the box was left empty."""
    text = tidy(value)
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"Give the {what} as a date, like 2026-12-31, or leave it empty."
        ) from None


def status(doc, today: date | None = None) -> str:
    """Where this paperwork stands: not started, running, or ended."""
    today = today or date.today()
    starts = _day(doc.get("starts_on"), "start")
    ends = _day(doc.get("ends_on"), "end")
    if starts and starts > today:
        return "Starts later"
    if ends and ends < today:
        return "Ended"
    if ends:
        left = (ends - today).days
        if left == 0:
            return "Ends today"
        if left <= ENDING_SOON_DAYS:
            return f"Ends in {left} days"
    return "Running"


def _as_doc(row, today: date) -> dict:
    doc = {
        "id": row["id"],
        "user_id": row["user_id"],
        "kind": row["kind"],
        "kind_label": DOC_KINDS.get(row["kind"], row["kind"]),
        "title": row["title"],
        "note": row["note"],
        "created_by": row["created_by"],
        "signed_on": row["signed_on"],
        "starts_on": row["starts_on"],
        "ends_on": row["ends_on"],
        "person_name": row["person_name"],
        "person_role": row["person_role"] or "",
        "person_role_label": team.JOB_ROLES.get(
            row["person_role"] or "", row["person_role"] or "No job set"
        ),
        "person_level_label": team.LEVELS.get(
            row["person_level"] or "", row["person_level"] or ""
        ),
        "person_active": row["person_active"],
    }
    doc["status"] = status(doc, today)
    doc["running"] = doc["status"] in ("Running", "Ends today") or doc[
        "status"
    ].startswith("Ends in")
    return doc


def documents(db, today: date | None = None) -> list[dict]:
    """Every contract, agreement and undertaking on file, newest first."""
    today = today or date.today()
    rows = db.execute(_SELECT + " ORDER BY d.created_at DESC").fetchall()
    return [_as_doc(row, today) for row in rows]


def people(db, today: date | None = None) -> list[dict]:
    """The team list with its job description and the paperwork on file."""
    today = today or date.today()
    on_file = documents(db, today)
    by_person: dict[str, list[dict]] = {}
    for doc in on_file:
        by_person.setdefault(doc["user_id"], []).append(doc)
    out = []
    for member in team.users(db):
        role = member.get("job_role") or ""
        docs = by_person.get(member["id"], [])
        out.append(
            {
                **member,
                "role_label": team.JOB_ROLES.get(role, role or "No job set"),
                "level_label": team.LEVELS.get(
                    member.get("permission_level"), member.get("permission_level") or ""
                ),
                "job_note": team.JOB_NOTES.get(role, ""),
                "job_access": team.JOB_ACCESS.get(role, ""),
                "briefing": BRIEFINGS.get(team.JOB_BRIEFINGS.get(role), ""),
                "documents": docs,
                # A contract that ran out is not cover, so it does not count.
                "covered": any(
                    doc["kind"] == "contract" and doc["status"] != "Ended"
                    for doc in docs
                ),
            }
        )
    return out


def add(
    db,
    user_id,
    kind,
    title="",
    signed_on="",
    starts_on="",
    ends_on="",
    note="",
    by="",
) -> str:
    """Record one piece of paperwork. Returns the title, for the message back."""
    kind = tidy(kind).lower()
    if kind not in DOC_KINDS:
        raise ValueError("Choose what kind of paperwork this is.")
    user_id = _uuid(
        user_id,
        "Choose whose paperwork this is — reload the page and pick the person again.",
    )
    found = db.execute(
        "SELECT full_name FROM team_user WHERE id = ?::uuid", (user_id,)
    ).fetchone()
    if found is None:
        raise ValueError(
            "That person is no longer on the team list — reload and try again."
        )
    starts = _day(starts_on, "start date")
    ends = _day(ends_on, "end date")
    if starts and ends and ends < starts:
        raise ValueError("The end date is before the start date — check the two dates.")
    title = tidy(title) or DOC_KINDS[kind]
    db.execute(
        "INSERT INTO staff_document "
        "(user_id, kind, title, signed_on, starts_on, ends_on, note, created_by) "
        "VALUES (?::uuid, ?, ?, ?, ?, ?, ?, ?)",
        (
            user_id,
            kind,
            title,
            _day(signed_on, "signed date"),
            starts,
            ends,
            tidy(note),
            tidy(by),
        ),
    )
    return title


def delete(db, document_id) -> bool:
    """Take one entry off the list. False when it has already gone."""
    document_id = _uuid(
        document_id,
        "That entry could not be identified — reload the page and try again.",
    )
    cursor = db.execute(
        "DELETE FROM staff_document WHERE id = ?::uuid", (document_id,)
    )
    return cursor.rowcount > 0
