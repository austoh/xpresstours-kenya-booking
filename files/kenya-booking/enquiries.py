"""What happened to each written price enquiry, so the desk can see what is open.

The live check finds properties whose own page shows no room price. Each of
those gets one letter, and this module keeps the state of that letter: not sent
yet, sent, chased, or answered. It is a note-taking list, nothing more: it never
changes a rate and never sends anything itself.

One row per property lives in ``enquiry``. The list is filled from the live
check the first time the page opens, and it is not rewritten afterwards, so a
property that later puts a price on its page still shows the state of its
letter.
"""

from __future__ import annotations

from datetime import datetime, timezone

STATUSES = ("open", "sent", "chased", "answered")
LABELS = {
    "open": "Not sent",
    "sent": "Sent",
    "chased": "Chased",
    "answered": "Answered",
}
# The order the desk works in: what is still open first.
ORDER = {status: rank for rank, status in enumerate(STATUSES)}

SCHEMA = """
CREATE TABLE IF NOT EXISTS enquiry (
    supplier_id UUID PRIMARY KEY REFERENCES supplier(id) ON DELETE CASCADE,
    status      TEXT NOT NULL DEFAULT 'open',
    note        TEXT,
    sent_at     TIMESTAMPTZ,
    chased_at   TIMESTAMPTZ,
    answered_at TIMESTAMPTZ,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


def ensure(db) -> None:
    db.execute(SCHEMA)
    db.commit()


def seed(db) -> int:
    """Put every property that showed no price on the list, once.

    A property already on the list keeps its state. A property that has since
    put a price on its page is not added again, because it no longer needs a
    letter.
    """
    ensure(db)
    try:
        result = db.execute(
            "INSERT INTO enquiry (supplier_id)"
            " SELECT l.supplier_id FROM live_rate l"
            " WHERE l.status = 'no-price'"
            " ON CONFLICT (supplier_id) DO NOTHING"
        )
        db.commit()
        return result.rowcount or 0
    except Exception:  # noqa: BLE001 - the live check may not have run yet
        db.rollback()
        return 0


def rows(db, status: str = "") -> list[dict]:
    """Every enquiry, open ones first, with the property and its address."""
    ensure(db)
    seed(db)
    query = (
        "SELECT e.supplier_id, e.status, e.note, e.sent_at, e.chased_at,"
        " e.answered_at, s.name, s.kind, s.area, s.bnb_area, s.website,"
        " COALESCE(NULLIF(s.email, ''), s.contact_email, '') AS email,"
        " COALESCE(NULLIF(s.phone, ''), s.contact_phone, '') AS phone"
        " FROM enquiry e JOIN supplier s ON s.id = e.supplier_id"
    )
    params: tuple = ()
    if status in ORDER:
        query += " WHERE e.status = ?"
        params = (status,)
    query += " ORDER BY s.name"
    out = []
    for row in db.execute(query, params).fetchall():
        item = dict(row)
        item["label"] = LABELS.get(item["status"], item["status"])
        item["areas"] = _where(item["bnb_area"], item["area"])
        out.append(item)
    out.sort(key=lambda item: (ORDER.get(item["status"], 9), item["name"]))
    return out


AREA_NAMES = {
    "maasai-mara": "Maasai Mara",
    "amboseli": "Amboseli",
    "diani-mombasa": "Diani and Mombasa",
    "mount-kenya-laikipia": "Mount Kenya and Laikipia",
    "nairobi": "Nairobi",
    "lake-nakuru-naivasha": "Naivasha and Nakuru",
    "samburu": "Samburu",
    "tsavo": "Tsavo",
    "lamu": "Lamu",
    "flights": "Kenya",
    "bed-and-breakfast": "Nairobi",
}


def _where(bnb_area: str | None, area: str | None) -> str:
    """One place name for the list: the B&B area if set, else the region."""
    for key in ((bnb_area or "").strip(), (area or "").strip()):
        if key and key != "bed-and-breakfast":
            return AREA_NAMES.get(key, key.replace("-", " ").title())
    return "Nairobi"


def counts(db) -> dict:
    """How many letters sit in each state, and how many in all."""
    ensure(db)
    seed(db)
    total = 0
    out = {status: 0 for status in STATUSES}
    for row in db.execute(
        "SELECT status, count(*) AS n FROM enquiry GROUP BY status"
    ).fetchall():
        out[row["status"]] = row["n"]
        total += row["n"]
    out["all"] = total
    return out


def mark(db, supplier_id, status: str, note: str | None = None) -> bool:
    """Set the state of one letter. The time it changed is kept."""
    if status not in STATUSES:
        return False
    ensure(db)
    now = datetime.now(timezone.utc)
    stamp = {
        "sent": "sent_at",
        "chased": "chased_at",
        "answered": "answered_at",
    }.get(status)
    sql = "UPDATE enquiry SET status = ?, updated_at = ?"
    params: list = [status, now]
    if stamp:
        sql += f", {stamp} = COALESCE({stamp}, ?)"
        params.append(now)
    if note is not None:
        sql += ", note = ?"
        params.append(note.strip() or None)
    sql += " WHERE supplier_id = ?"
    params.append(supplier_id)
    result = db.execute(sql, tuple(params))
    db.commit()
    return bool(result.rowcount)
