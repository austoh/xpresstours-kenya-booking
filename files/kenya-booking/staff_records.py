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
from datetime import date, timedelta

import team

# The paperwork the desk actually keeps for a member of staff. "Job
# description" is here as well as on the page because what the page shows is
# the role's wording; the entry records that a copy was signed and handed over.
DOC_KINDS = {
    "contract": "Employment contract",
    "agreement": "Agreement",
    "job_description": "Job description",
    "confidentiality": "Confidentiality undertaking",
    "supplier_agreement": "Hotel or supplier agreement",
    "other": "Other paperwork",
}

# The paperwork a hotel or a supplier signs rather than a member of staff. The
# rest of the kinds still apply, so an old agreement can be filed here too.
SUPPLIER_KINDS = ("supplier_agreement", "agreement", "other")

# What each job is emailed for a booking, in the owner's words (see team.py).
BRIEFINGS = {
    None: "No crew briefing",
    "ticketing": "Ticketing & accommodation briefing",
    "driver": "Crew day briefing",
}

# A contract this close to its end date is called out rather than shown as
# simply running, so a renewal is not missed.
ENDING_SOON_DAYS = 30

# The signed copy itself: a scan or a photo of the signed page. Kept small
# enough to travel with a database backup, and stuck to two formats the office
# actually produces — anything else is probably the wrong file.
# How far ahead of its end date a contract is brought to the office's
# attention, by email, without anyone opening this page.
WARNING_DAYS = 30

MAX_FILE_BYTES = 8 * 1024 * 1024
FILE_TYPES = {"application/pdf": "PDF", "image/png": "PNG scan", "image/jpeg": "JPEG scan"}


def _sniff(head: bytes) -> str:
    """What the file really is, from its first bytes, not from what it claims."""
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return ""

_SELECT = """
SELECT d.id::text AS id,
       d.user_id::text AS user_id,
       d.supplier_id::text AS supplier_id,
       d.kind,
       d.title,
       d.note,
       d.created_by,
       to_char(d.signed_on, 'YYYY-MM-DD') AS signed_on,
       to_char(d.starts_on, 'YYYY-MM-DD') AS starts_on,
       to_char(d.ends_on, 'YYYY-MM-DD') AS ends_on,
       d.file_name,
       d.file_type,
       d.file_size,
       to_char(d.file_added_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS file_added,
       u.full_name AS person_name,
       u.job_role AS person_role,
       u.permission_level AS person_level,
       u.is_active AS person_active,
       s.name AS supplier_name,
       s.area AS supplier_area,
       s.kind AS supplier_kind
  FROM staff_document d
  LEFT JOIN team_user u ON u.id = d.user_id
  LEFT JOIN supplier s ON s.id = d.supplier_id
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
    # An entry with neither date is not "running": nobody knows yet, and saying
    # it runs would quietly pass for cover.
    if starts is None and ends is None:
        return "No dates recorded"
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
    owner_is_supplier = bool(row["supplier_id"])
    doc = {
        "id": row["id"],
        "user_id": row["user_id"] or "",
        "supplier_id": row["supplier_id"] or "",
        "owner_is_supplier": owner_is_supplier,
        "kind": row["kind"],
        "kind_label": DOC_KINDS.get(row["kind"], row["kind"]),
        "title": row["title"],
        "note": row["note"],
        "created_by": row["created_by"],
        "signed_on": row["signed_on"],
        "starts_on": row["starts_on"],
        "ends_on": row["ends_on"],
        "file_name": row["file_name"] or "",
        "file_label": FILE_TYPES.get(row["file_type"] or "", ""),
        "file_size_label": _size_label(row["file_size"]),
        "file_added": row["file_added"] or "",
        "person_name": row["person_name"] or row["supplier_name"] or "",
        "person_role": row["person_role"] or "",
        "person_role_label": team.JOB_ROLES.get(
            row["person_role"] or "", row["person_role"] or "No job set"
        ),
        "person_level_label": team.LEVELS.get(
            row["person_level"] or "", row["person_level"] or ""
        ),
        "person_active": bool(row["person_active"]),
        "supplier_name": row["supplier_name"] or "",
        "supplier_area": row["supplier_area"] or "",
        "supplier_kind": row["supplier_kind"] or "",
    }
    # One name for whoever the paperwork is with, so the lists and the emails
    # read the same whether it is a person or a hotel.
    doc["owner_name"] = doc["supplier_name"] if owner_is_supplier else doc["person_name"]
    # The supplier's own "kind" is already written for people ("Hotel · Naivasha"),
    # where "area" is only the slug the contacts page filters on.
    doc["owner_note"] = (
        doc["supplier_kind"] if owner_is_supplier else doc["person_role_label"]
    )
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


def get(db, document_id, today: date | None = None) -> dict | None:
    """One record by its id, for the draft written from it. None when gone."""
    document_id = _uuid(
        document_id,
        "That entry could not be identified — reload the page and try again.",
    )
    row = db.execute(
        _SELECT + " WHERE d.id = ?::uuid", (document_id,)
    ).fetchone()
    if row is None:
        return None
    return _as_doc(row, today or date.today())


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
                # A contract that ran out is not cover, and neither is one with
                # no dates on it — those still need chasing.
                "covered": any(
                    doc["kind"] == "contract"
                    and doc["status"] not in ("Ended", "No dates recorded")
                    for doc in docs
                ),
            }
        )
    return out


_EXPIRING = """
SELECT d.id::text AS id,
       d.title,
       d.kind,
       to_char(d.ends_on, 'YYYY-MM-DD') AS ends_on,
       d.ends_on AS ends_day,
       u.full_name AS person_name,
       u.job_role AS person_role,
       s.name AS supplier_name
  FROM staff_document d
  LEFT JOIN team_user u ON u.id = d.user_id
  LEFT JOIN supplier s ON s.id = d.supplier_id
 WHERE d.ends_on IS NOT NULL
   AND d.reminder_sent_on IS NULL
   AND d.ends_on <= ?::date
 ORDER BY d.ends_on, u.full_name, s.name
"""


def hotels(db) -> list[dict]:
    """Every hotel and supplier an agreement could be signed with, by name."""
    rows = db.execute(
        "SELECT id::text AS id, name, area, kind FROM supplier ORDER BY name"
    ).fetchall()
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "area": row["area"] or "",
            "kind": row["kind"] or "",
            # The kind already carries the area ("Hotel · Naivasha"), so the
            # list reads as a name and what the place is, nothing repeated.
            "label": " — ".join(
                part for part in (row["name"], row["kind"]) if part
            ),
        }
        for row in rows
    ]


def expiring(db, today: date | None = None, days: int = WARNING_DAYS) -> list[dict]:
    """Contracts inside the warning window that nobody has been told about yet.

    A contract that has already ended is included too: it is exactly the one
    that needs saying out loud, and it is only mentioned once.
    """
    today = today or date.today()
    horizon = today + timedelta(days=days)
    rows = db.execute(_EXPIRING, (horizon,)).fetchall()
    out = []
    for row in rows:
        left = (row["ends_day"] - today).days
        out.append(
            {
                "id": row["id"],
                "title": row["title"],
                "kind_label": DOC_KINDS.get(row["kind"], row["kind"]),
                # A hotel agreement is chased exactly like a contract, so the
                # warning names whichever party signed it.
                "person_name": row["supplier_name"] or row["person_name"],
                "person_role_label": (
                    "Hotel or supplier"
                    if row["supplier_name"]
                    else team.JOB_ROLES.get(row["person_role"] or "", "No job set")
                ),
                "is_supplier": bool(row["supplier_name"]),
                "ends_on": row["ends_on"],
                "days_left": left,
            }
        )
    return out


def mark_reminded(db, document_ids, day: date | None = None) -> int:
    """Note that the office has been told about these, so it is said once."""
    day = day or date.today()
    ids = [str(item) for item in document_ids if item]
    if not ids:
        return 0
    cursor = db.execute(
        "UPDATE staff_document SET reminder_sent_on = ? WHERE id = ANY(?::uuid[])",
        (day, ids),
    )
    return cursor.rowcount


def _size_label(size) -> str:
    """How big the attached scan is, in words the office reads at a glance."""
    if not size:
        return ""
    if int(size) < 1024:
        return f"{int(size)} bytes"
    kb = int(size) / 1024
    if kb < 1024:
        return f"{kb:.0f} KB"
    return f"{kb / 1024:.1f} MB"


def _clean_name(filename) -> str:
    """Just the file's own name: no folders, no stray characters."""
    name = tidy(filename).replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^\w.\- ]", "", name).strip(". ")
    return name[:120] or "signed copy"


def attach(db, document_id, upload) -> str:
    """Keep the signed scan with its record. Returns the file's name."""
    document_id = _uuid(
        document_id,
        "That entry could not be identified — reload the page and try again.",
    )
    found = db.execute(
        "SELECT title FROM staff_document WHERE id = ?::uuid", (document_id,)
    ).fetchone()
    if found is None:
        raise ValueError("That entry has gone — reload the page and try again.")
    if upload is None or not tidy(getattr(upload, "filename", "")):
        raise ValueError(
            "Choose the file first — a PDF, or a photo of the signed page."
        )
    data = upload.stream.read(MAX_FILE_BYTES + 1)
    if not data:
        raise ValueError("That file is empty — pick the scan again.")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(
            f"That file is bigger than {MAX_FILE_BYTES // (1024 * 1024)} MB. "
            "Scan it smaller, or photograph the page instead."
        )
    mime = _sniff(data[:16])
    if not mime:
        raise ValueError(
            "Attach a PDF or a JPEG/PNG scan — other kinds of file are not kept here."
        )
    name = _clean_name(upload.filename)
    db.execute(
        "UPDATE staff_document SET file_name = ?, file_type = ?, file_size = ?, "
        "file_bytes = ?, file_added_at = now() WHERE id = ?::uuid",
        (name, mime, len(data), data, document_id),
    )
    return name


def file_for(db, document_id) -> dict | None:
    """The stored scan itself, read one document at a time."""
    document_id = _uuid(
        document_id,
        "That entry could not be identified — reload the page and try again.",
    )
    row = db.execute(
        "SELECT file_name, file_type, file_bytes FROM staff_document "
        "WHERE id = ?::uuid",
        (document_id,),
    ).fetchone()
    if row is None or not row["file_bytes"]:
        return None
    return {
        "file_name": row["file_name"] or "signed copy",
        "file_type": row["file_type"] or "application/octet-stream",
        "file_bytes": bytes(row["file_bytes"]),
    }


def detach(db, document_id) -> bool:
    """Take the scan off the record, leaving the record itself in place."""
    document_id = _uuid(
        document_id,
        "That entry could not be identified — reload the page and try again.",
    )
    cursor = db.execute(
        "UPDATE staff_document SET file_name = '', file_type = '', file_size = NULL, "
        "file_bytes = NULL, file_added_at = NULL WHERE id = ?::uuid",
        (document_id,),
    )
    return cursor.rowcount > 0


def add(
    db,
    user_id="",
    kind="contract",
    supplier_id="",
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
    supplier_id = tidy(supplier_id)
    if supplier_id:
        # A hotel or supplier agreement: the other party is not on the team.
        supplier_id = _uuid(
            supplier_id,
            "Choose the hotel or supplier — reload the page and pick it again.",
        )
        found = db.execute(
            "SELECT name FROM supplier WHERE id = ?::uuid", (supplier_id,)
        ).fetchone()
        if found is None:
            raise ValueError(
                "That hotel is no longer on the supplier list — reload and try again."
            )
        user_id = ""
    else:
        supplier_id = ""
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
        "(user_id, supplier_id, kind, title, signed_on, starts_on, ends_on, "
        "note, created_by) "
        "VALUES (?::uuid, ?::uuid, ?, ?, ?, ?, ?, ?, ?)",
        (
            user_id or None,
            supplier_id or None,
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


def update(
    db,
    document_id,
    kind,
    title="",
    signed_on="",
    starts_on="",
    ends_on="",
    note="",
) -> str:
    """Correct an entry that is already on the list. Returns the new title."""
    document_id = _uuid(
        document_id,
        "That entry could not be identified — reload the page and try again.",
    )
    found = db.execute(
        "SELECT to_char(ends_on, 'YYYY-MM-DD') AS ends_on FROM staff_document "
        "WHERE id = ?::uuid",
        (document_id,),
    ).fetchone()
    if found is None:
        raise ValueError("That entry has gone — reload the page and try again.")
    kind = tidy(kind).lower()
    if kind not in DOC_KINDS:
        raise ValueError("Choose what kind of paperwork this is.")
    starts = _day(starts_on, "start date")
    ends = _day(ends_on, "end date")
    if starts and ends and ends < starts:
        raise ValueError("The end date is before the start date — check the two dates.")
    title = tidy(title) or DOC_KINDS[kind]
    db.execute(
        "UPDATE staff_document SET kind = ?, title = ?, signed_on = ?, "
        "starts_on = ?, ends_on = ?, note = ? WHERE id = ?::uuid",
        (
            kind,
            title,
            _day(signed_on, "signed date"),
            starts,
            ends,
            tidy(note),
            document_id,
        ),
    )
    # A new end date is a new warning: a renewal should be able to reach the
    # office by email again, where the old date had already been mentioned.
    if (found["ends_on"] or "") != (ends.isoformat() if ends else ""):
        db.execute(
            "UPDATE staff_document SET reminder_sent_on = NULL WHERE id = ?::uuid",
            (document_id,),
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
