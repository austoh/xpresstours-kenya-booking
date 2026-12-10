"""What the guest eats, day by day, kept once and used on several trips.

A meal plan is a menu and a cost: three meals and a snack for each day of a
trip, what that costs us per adult and per child per day, and the meal budget
the trip is allowed. The same plan is then given to any number of trips, so
the Mara full board is written once and used on the three, four and five-day
versions instead of being typed again for each one.

The cost figures are the office's own. Nothing is filled in here: a plan that
has not been costed shows no total and says so, rather than a number nobody
checked.
"""

from __future__ import annotations

import data

BASES = (
    ("bed-and-breakfast", "Bed & breakfast"),
    ("half-board", "Half board"),
    ("full-board", "Full board"),
    ("all-inclusive", "All inclusive"),
)
BASIS_LABELS = dict(BASES)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meal_plan (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name              text NOT NULL,
    basis             text NOT NULL DEFAULT 'full-board',
    adult_day_kes     int  NOT NULL DEFAULT 0,
    child_day_kes     int  NOT NULL DEFAULT 0,
    budget_adult_kes  int  NOT NULL DEFAULT 0,
    note              text NOT NULL DEFAULT '',
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

-- One row for each day of the trip. A meal left empty is not served that day,
-- so a half-board plan simply has no lunch and no snack row filled.
CREATE TABLE IF NOT EXISTS meal_plan_day (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_id    uuid NOT NULL REFERENCES meal_plan(id) ON DELETE CASCADE,
    day_no     int  NOT NULL,
    title      text NOT NULL DEFAULT '',
    where_at   text NOT NULL DEFAULT '',
    breakfast  text NOT NULL DEFAULT '',
    lunch      text NOT NULL DEFAULT '',
    dinner     text NOT NULL DEFAULT '',
    snacks     text NOT NULL DEFAULT '',
    UNIQUE (plan_id, day_no)
);

-- Which trips eat this plan. One plan per trip, many trips per plan.
CREATE TABLE IF NOT EXISTS meal_plan_trip (
    variant  text PRIMARY KEY,
    plan_id  uuid NOT NULL REFERENCES meal_plan(id) ON DELETE CASCADE
);
"""


def ensure_schema(db) -> None:
    body = "\n".join(
        line for line in _SCHEMA.splitlines()
        if not line.strip().startswith("--")
    )
    for statement in body.split(";"):
        if statement.strip():
            db.execute(statement)


# ------------------------------------------------------------------- seeding
# Three plans written the way the camps and hotels serve them. The dishes are
# a starting point the office edits to match what each property actually puts
# on the table; the costs are left at zero until the office puts in its own.
SEED = [
    {
        "name": "Safari full board",
        "basis": "full-board",
        "note": (
            "Breakfast, lunch, dinner and a snack every day, as the camps serve them. "
            "Dishes here are a starting point — change them to match the camp."
        ),
        "days": [
            (
                "Arrival day", "On the road, then the camp",
                "At home, or a packed breakfast if the pickup is before six.",
                "Lunch at the camp on arrival: soup, grilled chicken, salad and fruit.",
                "Three courses: pumpkin soup, beef fillet or tilapia, chocolate fondant.",
                "Tea and mandazi after the evening drive.",
            ),
            (
                "Full day in the reserve", "The camp",
                "Bush breakfast after the sunrise drive: eggs, sausage, fresh bread, coffee.",
                "Buffet at the camp: two mains, rice and chapati, salad bar.",
                "Nyama choma night with ugali and kachumbari.",
                "Coffee and biscuits before the afternoon drive.",
            ),
            (
                "Last day", "The camp, then home",
                "Full breakfast at the camp.",
                "Packed lunch for the road: sandwich, fruit, water, cake.",
                "",
                "Water and fruit in the vehicle.",
            ),
        ],
    },
    {
        "name": "Coast half board",
        "basis": "half-board",
        "note": (
            "Breakfast and dinner at the hotel, and lunch planned separately so the "
            "guest can eat out. Change the dishes to what the hotel serves."
        ),
        "days": [
            (
                "Arrival day", "The hotel",
                "",
                "Arrival lunch at the beach bar: grilled fish, chips, salad.",
                "Buffet dinner at the hotel.",
                "Fruit at the pool.",
            ),
            (
                "Beach and old town", "The hotel and the old town",
                "Buffet breakfast at the hotel.",
                "On your own — a Swahili lunch in the old town, on the guest's account.",
                "Seafood grill at the hotel.",
                "Ice cream in the afternoon.",
            ),
            (
                "Last day", "The hotel, then home",
                "Buffet breakfast at the hotel.",
                "Packed snack for the train or the flight.",
                "",
                "",
            ),
        ],
    },
    {
        "name": "City bed & breakfast",
        "basis": "bed-and-breakfast",
        "note": (
            "Breakfast only, for a city stay where the guest chooses where to eat. "
            "Usual for a Nairobi night before an early flight."
        ),
        "days": [
            (
                "Night in the city", "The hotel",
                "Buffet breakfast at the hotel.",
                "",
                "",
                "",
            ),
        ],
    },
]


def seed(db) -> int:
    """Fill an empty table with the three starting plans. Returns how many."""
    found = db.execute("SELECT count(*) AS n FROM meal_plan").fetchone()
    if found and found["n"]:
        return 0
    for entry in SEED:
        # One statement, so two visitors arriving together cannot both decide
        # the table is empty and write the same three plans twice.
        row = db.execute(
            "INSERT INTO meal_plan (name, basis, note) "
            "SELECT ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM meal_plan WHERE name = ?) "
            "RETURNING id::text AS id",
            (entry["name"], entry["basis"], entry["note"], entry["name"]),
        ).fetchone()
        if row is None:
            continue
        for day_no, day in enumerate(entry["days"], start=1):
            db.execute(
                "INSERT INTO meal_plan_day (plan_id, day_no, title, where_at, breakfast, "
                "lunch, dinner, snacks) VALUES (?::uuid, ?, ?, ?, ?, ?, ?, ?)",
                (row["id"], day_no, *day),
            )
    return len(SEED)


# -------------------------------------------------------------------- reading
_SELECT = """
SELECT id::text AS id, name, basis, adult_day_kes, child_day_kes,
       budget_adult_kes, note,
       (SELECT count(*) FROM meal_plan_day d WHERE d.plan_id = meal_plan.id) AS days,
       (SELECT count(*) FROM meal_plan_trip t WHERE t.plan_id = meal_plan.id) AS trips
FROM meal_plan
"""


def _cost(row, adults: int = 2, children: int = 0) -> dict:
    """What this plan costs, and whether it fits the budget.

    The cost and the budget are both written per adult per day, so the
    comparison is like for like: what we allow each day against what the menu
    costs each day, then both multiplied by the days of the trip.
    """
    days = max(1, int(row["days"] or 0))
    adults = max(0, int(adults or 0))
    children = max(0, int(children or 0))
    adult_day = int(row["adult_day_kes"] or 0)
    child_day = int(row["child_day_kes"] or 0)
    budget_day = int(row["budget_adult_kes"] or 0)
    adult_total = adult_day * days
    child_total = child_day * days
    budget_total = budget_day * days
    diff = budget_total - adult_total
    return {
        "days": days,
        "adult_day": adult_day,
        "child_day": child_day,
        "budget_day": budget_day,
        "adult_total": adult_total,
        "child_total": child_total,
        "budget_total": budget_total,
        "group_total": adult_total * adults + child_total * children,
        "difference": diff,
        "over": bool(budget_day) and diff < 0,
        "costed": bool(adult_day),
        "budgeted": bool(budget_day),
        "adults": adults,
        "children": children,
    }


def _as_plan(row, adults: int = 2, children: int = 0) -> dict:
    plan = dict(row)
    plan["basis_label"] = BASIS_LABELS.get(row["basis"], row["basis"])
    plan.update(_cost(row, adults, children))
    return plan


def listing(db, adults: int = 2, children: int = 0) -> list[dict]:
    rows = db.execute(_SELECT + " ORDER BY name").fetchall()
    plans = [_as_plan(row, adults, children) for row in rows]
    trips = {}
    for row in db.execute("SELECT variant, plan_id::text AS plan_id FROM meal_plan_trip").fetchall():
        trips.setdefault(row["plan_id"], []).append(row["variant"])
    for plan in plans:
        plan["variants"] = trips.get(plan["id"], [])
    return plans


def days_for(db, plan_id: str) -> list[dict]:
    return db.execute(
        "SELECT id::text AS id, day_no, title, where_at, breakfast, lunch, dinner, snacks "
        "FROM meal_plan_day WHERE plan_id = ?::uuid ORDER BY day_no",
        (plan_id,),
    ).fetchall()


def get(db, plan_id: str, adults: int = 2, children: int = 0):
    row = db.execute(_SELECT + " WHERE id = ?::uuid", (plan_id,)).fetchone()
    if row is None:
        return None
    plan = _as_plan(row, adults, children)
    plan["menu"] = days_for(db, plan_id)
    plan["variants"] = [
        r["variant"] for r in db.execute(
            "SELECT variant FROM meal_plan_trip WHERE plan_id = ?::uuid ORDER BY variant",
            (plan_id,),
        ).fetchall()
    ]
    return plan


def for_trip(db, variant: str):
    """The plan a trip eats, or None when nobody has chosen one yet."""
    row = db.execute(
        "SELECT plan_id::text AS plan_id FROM meal_plan_trip WHERE variant = ?", (variant,)
    ).fetchone()
    if row is None:
        return None
    return get(db, row["plan_id"])


# -------------------------------------------------------------------- writing
def _int(raw, fallback: int = 0) -> int:
    try:
        value = int(float(str(raw).replace(",", "").strip() or 0))
    except (TypeError, ValueError):
        return fallback
    return max(0, value)


def create(db, name: str, basis: str = "full-board") -> str:
    wanted = (name or "New plan").strip() or "New plan"
    # Two plans with one name are a nuisance in a list, so the second gets a 2.
    taken = {
        row["name"]
        for row in db.execute("SELECT name FROM meal_plan").fetchall()
    }
    final, n = wanted, 2
    while final in taken:
        final = f"{wanted} {n}"
        n += 1
    row = db.execute(
        "INSERT INTO meal_plan (name, basis) VALUES (?, ?) RETURNING id::text AS id",
        (final, basis if basis in BASIS_LABELS else "full-board"),
    ).fetchone()
    return row["id"]


def save(db, plan_id: str, form) -> None:
    basis = (form.get("basis") or "").strip()
    db.execute(
        "UPDATE meal_plan SET name = ?, basis = ?, adult_day_kes = ?, child_day_kes = ?, "
        "budget_adult_kes = ?, note = ?, updated_at = now() WHERE id = ?::uuid",
        (
            (form.get("name") or "").strip() or "Untitled plan",
            basis if basis in BASIS_LABELS else "full-board",
            _int(form.get("adult_day_kes")),
            _int(form.get("child_day_kes")),
            _int(form.get("budget_adult_kes")),
            (form.get("note") or "").strip(),
            plan_id,
        ),
    )


def add_day(db, plan_id: str) -> None:
    row = db.execute(
        "SELECT coalesce(max(day_no), 0) AS last FROM meal_plan_day WHERE plan_id = ?::uuid",
        (plan_id,),
    ).fetchone()
    db.execute(
        "INSERT INTO meal_plan_day (plan_id, day_no) VALUES (?::uuid, ?)",
        (plan_id, int(row["last"]) + 1),
    )


def save_day(db, plan_id: str, day_id: str, form) -> None:
    db.execute(
        "UPDATE meal_plan_day SET title = ?, where_at = ?, breakfast = ?, lunch = ?, "
        "dinner = ?, snacks = ? WHERE id = ?::uuid AND plan_id = ?::uuid",
        (
            (form.get("title") or "").strip(),
            (form.get("where_at") or "").strip(),
            (form.get("breakfast") or "").strip(),
            (form.get("lunch") or "").strip(),
            (form.get("dinner") or "").strip(),
            (form.get("snacks") or "").strip(),
            day_id, plan_id,
        ),
    )


def delete_day(db, plan_id: str, day_id: str) -> None:
    db.execute(
        "DELETE FROM meal_plan_day WHERE id = ?::uuid AND plan_id = ?::uuid", (day_id, plan_id)
    )
    # Keep the numbering unbroken, so "Day 3" never follows "Day 1".
    for new_no, row in enumerate(days_for(db, plan_id), start=1):
        db.execute("UPDATE meal_plan_day SET day_no = ? WHERE id = ?::uuid", (new_no, row["id"]))


def delete_plan(db, plan_id: str) -> None:
    db.execute("DELETE FROM meal_plan WHERE id = ?::uuid", (plan_id,))


def assign(db, plan_id: str, variants: list[str]) -> None:
    """Give the plan to the trips ticked, and take it off the rest."""
    known = {p["variant"] for p in data.PACKAGES}
    wanted = {v for v in variants if v in known}
    for variant in wanted:
        db.execute(
            "INSERT INTO meal_plan_trip (variant, plan_id) VALUES (?, ?::uuid) "
            "ON CONFLICT (variant) DO UPDATE SET plan_id = EXCLUDED.plan_id",
            (variant, plan_id),
        )
    for row in db.execute(
        "SELECT variant FROM meal_plan_trip WHERE plan_id = ?::uuid", (plan_id,)
    ).fetchall():
        if row["variant"] not in wanted:
            db.execute("DELETE FROM meal_plan_trip WHERE variant = ?", (row["variant"],))


def trips() -> list[dict]:
    """Every trip a plan can be given to, longest first."""
    return sorted(
        (
            {
                "variant": p["variant"],
                "name": p["name"],
                "duration": p.get("duration", ""),
                "nights": p.get("nights", 0),
            }
            for p in data.PACKAGES
        ),
        key=lambda p: (-int(p["nights"] or 0), p["name"]),
    )
