"""Confirm the site's prices every day, and report what changed.

The site charges from several places — the package "from" prices in ``data.py``,
the quote engine's rate plans and seasons, the transport rate sheet, the SGR and
flight fees, and the park gates. A price that drifts between them is a quote
dispute waiting to happen.

This module takes a snapshot of every price the site publishes, compares it with
the previous day, writes a short report (``logs/price-reports/``) and records the
checks that matter:

  * every advertised trip has an active rate plan, and the plan is not about to
    expire;
  * the engine can still price a sample of future dates for every trip;
  * no transport option is sold below what it costs us;
  * today's park fees, SGR fares and flight fees are all present;
  * hotel, flight, SGR and transfer rates have been re-checked within their
    limit, so a stale rate is flagged before it is quoted to a guest.

``app.py`` runs it once a day in the background, and ``/admin/prices`` shows the
latest report. The snapshot is the record: nothing is changed automatically
when a difference appears, because a price is a commercial decision, not a
repair.

The same report is emailed to ``NOTIFY_EMAIL`` each morning at ``PRICE_EMAIL_HOUR``
(07:00 by default), so nobody has to open the admin page to see what moved. One
email per day: a day that has already been mailed is skipped, and a failed send
is retried every half hour until it goes out.

    ./.venv/bin/python price_audit.py        # run now, print where the report is
    ./.venv/bin/python price_audit.py --email  # run now and mail it, even if today's already went
"""

from __future__ import annotations

import json
import os
import smtplib
import ssl
import sys
import threading
import time
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate
from html import escape
from pathlib import Path

import env_file
import quote_service
import site_db
import transport
from data import PACKAGES

# The one-off run below is a separate process from app.py, so it reads .env here.
env_file.load()

BASE_DIR = Path(__file__).resolve().parent
SNAPSHOT_DIR = BASE_DIR / "logs" / "price-checks"
REPORT_DIR = BASE_DIR / "logs" / "price-reports"
LOG_FILE = BASE_DIR / "logs" / "price-check.log"

# The engine is sampled on fixed calendar dates, never "today plus N days".
# A date that slides with the calendar compares two different nights, so a trip
# whose stay crosses a season boundary reads as a price change every morning.
# The first of March, June, September and December fall inside the four bands of
# the 2027 calendars, so every season is still covered.
SAMPLE_MONTH_DAYS = ((3, 1), (6, 1), (9, 1), (12, 1))
# How far ahead to look: enough to catch a season or a year that was never
# loaded, but never past the rate plans themselves.
SAMPLE_HORIZON_DAYS = 550


def sample_days(today: date) -> list[date]:
    """The fixed calendar dates to price, from today to the horizon."""
    until = today + timedelta(days=SAMPLE_HORIZON_DAYS)
    days = []
    for year in (today.year, today.year + 1, today.year + 2):
        for month, day in SAMPLE_MONTH_DAYS:
            candidate = date(year, month, day)
            if today <= candidate <= until:
                days.append(candidate)
    return days

GROUP_ORDER = [
    "Trips",
    "Trip rates",
    "Engine quotes",
    "SGR",
    "Flights",
    "Transport",
    "Hotels & rooms",
    "Park fees",
]

PLAN_EXPIRY_WARNING_DAYS = 120

# The rates we quote straight off a sheet, and how long a confirmation stays
# good. A hotel rate agreed in October is fine to quote in November and not in
# February; an airfare moves faster still. When one of these goes past its
# limit, the daily check says so until someone confirms it and marks it.
RECHECK_SOURCES = (
    {
        "source": "hotels",
        "group": "Hotels & rooms",
        "label": "Hotel & room rates",
        "limit": 30,
        "fix": "reconfirm with the properties",
    },
    {
        "source": "flights",
        "group": "Flights",
        "label": "Flight fees",
        "limit": 21,
        "fix": "reconfirm with the airlines",
        "sheet": True,
    },
    {
        "source": "sgr",
        "group": "SGR",
        "label": "SGR fares",
        "limit": 30,
        "fix": "reconfirm with Kenya Railways",
        "sheet": True,
    },
    {
        "source": "transport",
        "group": "Transport",
        "label": "Transfer & vehicle rates",
        # Fuel and driver rates move like airfares, so the same 21 days.
        "limit": 21,
        "fix": "reconfirm with the drivers and vehicle providers",
        "sheet": True,
    },
)
# Re-check dates live in the database (rate_review), not a file, so they travel
# with the nightly pg_dump and survive a move to another machine.
REVIEW_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS rate_review (
    id          bigserial PRIMARY KEY,
    source      text NOT NULL,
    checked_on  date NOT NULL,
    checked_by  text NOT NULL DEFAULT '',
    recorded_at timestamptz NOT NULL DEFAULT now()
)
"""
REVIEW_INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS rate_review_source_idx "
    "ON rate_review (source, recorded_at DESC)"
)

# The loop re-runs the check when a new day has no snapshot yet, and mails the
# report once the local clock passes EMAIL_HOUR. Both steps are skipped when the
# day already has a snapshot or an email, so waking often is cheap and safe.
CHECK_EVERY_MINUTES = 10
EMAIL_HOUR = int(os.environ.get("PRICE_EMAIL_HOUR", "7") or "7")
EMAIL_RETRY_MINUTES = 30


def _log(message: str) -> None:
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass


def _as_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _minor(value) -> float:
    """Money in the database is in cents; reports read in whole shillings."""
    return round((value or 0) / 100, 2)


def _add(entries, key, group, label, amount, currency="KES", detail=""):
    entries[key] = {
        "group": group,
        "label": label,
        "detail": detail,
        "amount": amount,
        "currency": currency,
    }


def collect() -> tuple[dict, list[dict]]:
    """Every published price, plus the checks that need a human."""
    entries: dict[str, dict] = {}
    checks: list[dict] = []

    def error(text: str):
        checks.append({"level": "error", "text": text})

    def warning(text: str):
        checks.append({"level": "warning", "text": text})

    # ---------------------------------------------------------------- trips
    for package in PACKAGES:
        # A trip can be published before it is priced; there is no from-price
        # to snapshot until the cost is agreed, and the rate-plan check below
        # already says it is not bookable at a fixed price yet.
        if package.get("kes") is not None:
            _add(
                entries,
                f"trip:{package['slug']}:kes",
                "Trips",
                package["name"],
                package["kes"],
                "KES",
                "from price, per person sharing",
            )
        if package.get("usd") is not None:
            _add(
                entries,
                f"trip:{package['slug']}:usd",
                "Trips",
                package["name"],
                package["usd"],
                "USD",
                "from price, per person sharing",
            )

    # ------------------------------------------------- SGR and flight tickets
    for fare in transport.sgr_fares():
        base = f"sgr:{fare['label']}"
        if fare.get("face") is not None:
            _add(entries, base + ":face", "SGR", f"{fare['label']} — Kenya Railways fare", fare["face"], "KES", "per seat, one way")
        _add(entries, base + ":fee", "SGR", f"{fare['label']} — our fee", fare["fee"], "KES", "per seat")
        if fare.get("total") is not None:
            _add(entries, base + ":total", "SGR", f"{fare['label']} — guest pays", fare["total"], "KES", "per seat, one way")

    for fee in transport.international_fees():
        _add(entries, f"fee:{fee['label']}", "Flights", f"{fee['label']} — our fee", fee["fee"], "KES", "per ticket")

    # ------------------------------------------------------- transport rates
    for option in transport.OPTIONS:
        if option.get("sell") is not None:
            _add(
                entries,
                f"transport:{option['area']}:{option['name']}:sell",
                "Transport",
                option["name"],
                option["sell"],
                "KES",
                f"{option['provider']} · what we charge",
            )
        if option.get("cost") is not None:
            _add(
                entries,
                f"transport:{option['area']}:{option['name']}:cost",
                "Transport",
                f"{option['name']} — cost",
                option["cost"],
                "KES",
                f"{option['provider']} · what we pay",
            )
        cost, sell = option.get("cost"), option.get("sell")
        if cost is not None and sell is not None and sell < cost:
            error(f"{option['name']}: we charge KES {sell:,} but pay KES {cost:,} — sold below cost.")

    # --------------------------------------------------------------- catalog
    db = None
    variants_with_plans: set[str] = set()
    plan_end: date | None = None
    try:
        db = site_db.connect()
    except Exception as exc:  # noqa: BLE001 - report it, keep the static prices
        error(f"Booking database unreachable: {str(exc)[:160]}")

    if db is not None:
        try:
            # Hotel and room rates, by property label and season.
            for row in db.execute(
                """
                SELECT p.slug, p.name AS package_name, v.code AS variant,
                       rp.currency, rp.residency_tier, rc.label, rc.price_basis,
                       pc.components,
                       COALESCE(s.code, 'all year') AS season,
                       rp2.age_band, rp2.occupancy, rp2.amount_minor
                  FROM rate_price rp2
                  JOIN rate_component rc ON rc.id = rp2.rate_component_id
                  JOIN rate_plan rp     ON rp.id = rc.rate_plan_id
                  JOIN package_variant v ON v.id = rp.package_variant_id
                  JOIN package p        ON p.id = v.package_id
                  JOIN (SELECT rate_plan_id, count(*) AS components
                          FROM rate_component
                         WHERE is_optional = false
                         GROUP BY rate_plan_id) pc ON pc.rate_plan_id = rp.id
                  LEFT JOIN season s    ON s.id = rp2.season_id
                 WHERE rp.is_active
                   AND rc.component_type = 'ACCOMMODATION'
                """
            ).fetchall():
                key = (
                    f"hotel:{row['variant']}:{row['currency']}:{row['label']}:"
                    f"{row['season']}:{row['age_band']}:{row['occupancy']}"
                )
                # A plan that carries the whole trip in one per-person line is a
                # trip rate, not a room rate. Filing it under "Hotels & rooms"
                # repeated the trip name twice and read like a hotel bill, so it
                # gets its own section and a plain name.
                whole_trip = (
                    int(row["components"]) == 1
                    and row["price_basis"] == "PER_PERSON"
                )
                if whole_trip:
                    group = "Trip rates"
                    label = row["package_name"]
                    detail = (
                        f"{row['age_band'].title()} · {row['occupancy']} sharing · "
                        f"{row['season']} · whole trip in one price"
                    )
                else:
                    group = "Hotels & rooms"
                    label = f"{row['package_name']} — {row['label']}"
                    detail = (
                        f"{row['age_band'].title()} · {row['occupancy']} sharing · "
                        f"{row['season']}"
                    )
                _add(
                    entries,
                    key,
                    group,
                    label,
                    _minor(row["amount_minor"]),
                    row["currency"],
                    detail,
                )

            # Park and conservancy gates, as they stand today.
            today = date.today()
            for row in db.execute(
                """
                SELECT p.slug, p.name AS park_name, f.residency_tier, f.age_band,
                       f.currency, f.amount_minor
                  FROM park_fee f
                  JOIN park p ON p.id = f.park_id
                 WHERE f.effective_from <= ?
                   AND COALESCE(f.effective_to, DATE '9999-12-31') >= ?
                """,
                (today, today),
            ).fetchall():
                _add(
                    entries,
                    f"park:{row['slug']}:{row['residency_tier']}:{row['age_band']}",
                    "Park fees",
                    row["park_name"],
                    _minor(row["amount_minor"]),
                    row["currency"],
                    f"{row['residency_tier'].title()} · {row['age_band'].title()} · per night",
                )

            # Plans: every advertised trip must have one, and it must not expire next week.
            plans = {
                row["code"]: row
                for row in db.execute(
                    """
                    SELECT v.code, v.name,
                           max(rp.valid_to) AS valid_to,
                           count(*)        AS plans
                      FROM rate_plan rp
                      JOIN package_variant v ON v.id = rp.package_variant_id
                     WHERE rp.is_active
                     GROUP BY v.code, v.name
                    """
                ).fetchall()
            }
            variants_with_plans = set(plans)
            ends = [_as_date(plan["valid_to"]) for plan in plans.values()]
            ends = [end for end in ends if end is not None]
            plan_end = max(ends) if ends else None
            horizon = date.today() + timedelta(days=PLAN_EXPIRY_WARNING_DAYS)
            for package in PACKAGES:
                variant = package.get("variant")
                if not variant:
                    continue
                plan = plans.get(variant)
                if plan is None:
                    error(f"{package['name']}: no active rate plan — the form will say “quote on request”.")
                    continue
                valid_to = _as_date(plan["valid_to"])
                if valid_to is not None and valid_to < horizon:
                    warning(
                        f"{package['name']}: the rate plan ends {valid_to.isoformat()} — "
                        f"load the next period before then."
                    )
        except Exception as exc:  # noqa: BLE001 - a broken check must not stop the report
            error(f"Catalog check failed: {str(exc)[:160]}")
        finally:
            db.close()

    # ------------------------------------------------- engine quote samples
    # Fixed dates only, and never past the last day the plans reach: a date the
    # tariff does not cover is a gap in the plans, not a price to compare.
    today = date.today()
    days = sample_days(today)
    if plan_end is not None:
        covered = [day for day in days if day <= plan_end]
        # If the plans run out before the next fixed date, still check the last
        # day they do cover rather than going blind as the tariff expires.
        days = covered or ([plan_end] if plan_end >= today else [])

    for package in PACKAGES:
        if not package.get("variant"):
            continue
        if package["variant"] not in variants_with_plans:
            continue  # already reported once above; a quote sample adds nothing
        for day in days:
            _sample_quote(entries, checks, package, day, "resident")
            _sample_quote(entries, checks, package, day, "international")

    return entries, checks


def _sample_quote(entries, checks, package, day: date, residency):
    quote = quote_service.build(package, day, 2, 0, residency)
    label = f"{package['name']} — {day.isoformat()}"
    if quote and "error" in quote:
        checks.append(
            {
                "level": "error",
                "text": f"{label} ({residency}): {quote['error'].get('code')} — {quote['error'].get('detail', '')[:140]}",
            }
        )
        return
    if not quote:
        return
    total = quote["totals"]["total"]
    key = f"engine:{package['slug']}:{residency}:{day.isoformat()}"
    _add(
        entries,
        key,
        "Engine quotes",
        package["name"],
        total,
        quote["currency"],
        f"{day.isoformat()} · 2 adults · {residency}",
    )
    # Kept so a sample that simply drops out of the window as its date passes
    # is not reported as a price that disappeared.
    entries[key]["sampled_on"] = day.isoformat()


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def snapshots() -> list[Path]:
    if not SNAPSHOT_DIR.exists():
        return []
    return sorted(SNAPSHOT_DIR.glob("*.json"))


def latest() -> dict | None:
    files = snapshots()
    return _load(files[-1]) if files else None


def previous(before: date) -> dict | None:
    wanted = before.isoformat()
    candidates = [path for path in snapshots() if path.stem < wanted]
    return _load(candidates[-1]) if candidates else None


def _latest_reviews() -> dict[str, dict]:
    """The most recent confirmation per source. Raises if the database is down."""
    db = site_db.connect()
    try:
        # The table is in site_db's start-up schema too; this keeps the standalone
        # command working on a database that has never run the site.
        with db.conn:
            db.execute(REVIEW_TABLE_SQL)
            db.execute(REVIEW_INDEX_SQL)
            rows = db.execute(
                """
                SELECT DISTINCT ON (source) source, checked_on, checked_by
                  FROM rate_review
                 ORDER BY source, recorded_at DESC, id DESC
                """
            ).fetchall()
    finally:
        db.close()
    return {
        row["source"]: {
            "checked": row["checked_on"],
            "by": row["checked_by"] or "",
        }
        for row in rows
    }


def _sheet_month() -> date | None:
    """The month transport.py says its rates were gathered — the only dated
    evidence the project holds for the flight and SGR sheets."""
    try:
        return datetime.strptime(transport.UPDATED, "%B %Y").date()
    except (AttributeError, ValueError):
        return None


def record_review(source: str, day: date | None = None, by: str = "team") -> dict:
    """Note that a source's rates were confirmed with the provider today."""
    known = {item["source"] for item in RECHECK_SOURCES}
    if source not in known:
        raise ValueError(f"Unknown rate source: {source}")
    checked = day or date.today()
    db = site_db.connect()
    try:
        with db.conn:
            db.execute(REVIEW_TABLE_SQL)
            db.execute(REVIEW_INDEX_SQL)
            db.execute(
                "INSERT INTO rate_review (source, checked_on, checked_by) "
                "VALUES (?, ?, ?)",
                (source, checked, by),
            )
    finally:
        db.close()
    entry = {
        "checked": checked.isoformat(),
        "by": by,
        "at": datetime.now().isoformat(timespec="seconds"),
    }
    _log(f"Re-check recorded: {source} on {entry['checked']} by {by}")
    return entry


def review_status(day: date | None = None) -> list[dict]:
    """When each quotable rate source was last confirmed, and whether that is stale."""
    day = day or date.today()
    try:
        latest = _latest_reviews()
    except Exception as exc:  # noqa: BLE001 - a broken database must not hide the report
        _log(f"Re-check dates unavailable: {type(exc).__name__}: {exc}")
        latest = {}
    rows = []
    for item in RECHECK_SOURCES:
        saved = latest.get(item["source"]) or {}
        checked = _as_date(saved.get("checked"))
        by = saved.get("by", "")
        if checked is None and item.get("sheet"):
            # Nothing marked yet: fall back to the rate sheet's own month, so the
            # warning is about a real date rather than a missing one.
            checked = _sheet_month()
            by = "rate sheet (no re-check recorded)"
        days = max((day - checked).days, 0) if checked else None
        rows.append(
            {
                "source": item["source"],
                "group": item["group"],
                "label": item["label"],
                "limit": item["limit"],
                "fix": item["fix"],
                # ISO string, not a date: the report is written to JSON and
                # rendered from it later.
                "checked": checked.isoformat() if checked else None,
                "by": by,
                "days": days,
                "stale": days is None or days > item["limit"],
            }
        )
    return rows


def _group_checks(report: dict, today: date | None = None) -> dict[str, dict]:
    """When each group of prices was last confirmed, and how long ago that was.

    A group is confirmed by the re-check that covers it (hotels, flights, SGR,
    transfers). The rest — trip prices, engine quotes, park gates — are read
    straight from the live catalogue when the check runs, so the day of that
    check is their confirmation date. The age is counted to ``today`` rather than
    to the day the report was written, so a sheet downloaded a week later still
    reads honestly.
    """
    today = today or date.today()
    snapshot = _as_date(report.get("day"))
    checked_by_group: dict[str, date | None] = {}
    for row in report.get("reviews") or []:
        checked_by_group[row.get("group", "")] = _as_date(row.get("checked"))
    for entry in (report.get("entries") or {}).values():
        checked_by_group.setdefault(entry.get("group", ""), snapshot)
    out = {}
    for group, checked in checked_by_group.items():
        out[group] = {
            "checked": checked.isoformat() if checked else "",
            "days": max((today - checked).days, 0) if checked else "",
        }
    return out


CSV_HEADER = [
    "Group", "Item", "Detail", "Currency", "Amount", "Last checked", "Days old",
]


def csv_rows(report: dict, today: date | None = None) -> list[list]:
    """The confirmed prices as spreadsheet rows, each carrying its own date.

    The date columns sit on the row rather than in a separate freshness table so
    the sheet can be opened, sorted and read on its own.
    """
    dates = _group_checks(report, today)
    rows = []
    for key, entry in sorted((report.get("entries") or {}).items()):
        checked = dates.get(entry.get("group", ""), {})
        rows.append(
            [
                entry["group"],
                entry["label"],
                entry.get("detail", ""),
                entry["currency"],
                entry["amount"],
                checked.get("checked", ""),
                checked.get("days", ""),
            ]
        )
    return rows


def _review_checks(reviews: list[dict]) -> list[dict]:
    checks = []
    for row in reviews:
        if not row["stale"]:
            continue
        if row["days"] is None:
            text = (
                f"{row['label']}: no re-check on record — {row['fix']} "
                f"before quoting (the limit is {row['limit']} days)."
            )
        else:
            text = (
                f"{row['label']}: last re-checked {row['days']} days ago "
                f"({date.fromisoformat(row['checked']):%d %b %Y}), "
                f"past the {row['limit']}-day limit — "
                f"{row['fix']} before quoting."
            )
        checks.append({"level": "warning", "text": text})
    return checks


def diff(before: dict | None, after: dict) -> dict:
    """What changed between two snapshots, by stable key."""
    old = (before or {}).get("entries", {})
    new = after.get("entries", {})
    changed, added, removed = [], [], []
    for key, entry in new.items():
        if key in old:
            if old[key]["amount"] != entry["amount"]:
                changed.append(
                    {
                        "group": entry["group"],
                        "label": entry["label"],
                        "detail": entry["detail"],
                        "currency": entry["currency"],
                        "before": old[key]["amount"],
                        "after": entry["amount"],
                    }
                )
        else:
            added.append(entry)
    for key, entry in old.items():
        if key not in new:
            sampled = _as_date(entry.get("sampled_on"))
            if sampled is not None and sampled < _as_date(after.get("day")):
                continue  # the sample date has moved into the past
            removed.append(entry)
    return {"changed": changed, "added": added, "removed": removed}


def _money(amount, currency) -> str:
    return f"{currency} {amount:,.0f}" if float(amount).is_integer() else f"{currency} {amount:,.2f}"


def write_report(report: dict, before: dict | None) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    day = date.fromisoformat(report["day"])
    lines = [f"# Daily price check — {day.strftime('%A %-d %B %Y')}", ""]
    if before:
        lines.append(f"Compared with {date.fromisoformat(before['day']).strftime('%-d %B %Y')}.")
    else:
        lines.append("First price check — no earlier snapshot to compare with.")

    changes = report["changes"]
    lines += ["", "## Changes", ""]
    if before is None:
        lines.append(f"Baseline recorded: {len(report['entries'])} prices. Changes show from the next check.")
    elif not (changes["changed"] or changes["added"] or changes["removed"]):
        lines.append("No price changes since the last check.")
    if before is not None:
        for row in changes["changed"]:
            lines.append(
                f"- **{row['label']}** ({row['group']}, {row['detail']}): "
                f"{_money(row['before'], row['currency'])} → {_money(row['after'], row['currency'])}"
            )
        for row in changes["added"]:
            lines.append(f"- New: **{row['label']}** ({row['group']}) at {_money(row['amount'], row['currency'])}")
        for row in changes["removed"]:
            lines.append(f"- Gone: **{row['label']}** ({row['group']}) was {_money(row['amount'], row['currency'])}")

    lines += ["", "## Checks", ""]
    if not report["checks"]:
        lines.append("All checks passed.")
    for check in report["checks"]:
        lines.append(f"- {check['level'].title()}: {check['text']}")

    lines += ["", "## Rate re-checks", ""]
    for row in report.get("reviews", []):
        if row["days"] is None:
            state = f"no re-check on record (limit {row['limit']} days)"
        else:
            state = (
                f"checked {row['days']} days ago "
                f"({date.fromisoformat(row['checked']):%d %b %Y})"
            )
            if row["stale"]:
                state += f" — overdue, limit {row['limit']} days"
        lines.append(f"- {row['label']}: {state}")

    lines += ["", "## Prices confirmed", ""]
    for group, count in report["counts"].items():
        lines.append(f"- {group}: {count}")
    lines.append("")
    lines.append(
        "Nothing is changed automatically. If a number here is wrong, correct it at its source "
        "(data.py for trip prices, transport.py for tickets, the rate plan for hotel rates)."
    )
    path = REPORT_DIR / f"{report['day']}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _notify_recipients() -> list[str]:
    raw = os.environ.get("NOTIFY_EMAIL", "")
    return [address.strip() for address in raw.split(",") if address.strip()]


def _smtp_settings() -> dict:
    """The same settings the booking email uses (see app.py)."""
    return {
        "host": os.environ.get("SMTP_HOST", "smtp.gmail.com"),
        "port": int(os.environ.get("SMTP_PORT", "587")),
        "tls": os.environ.get("SMTP_TLS", "starttls").strip().lower(),
        "user": os.environ.get("SMTP_USER", ""),
        "password": os.environ.get("SMTP_PASSWORD", "").strip(),
        "sender": (
            os.environ.get("SMTP_FROM")
            or os.environ.get("SMTP_USER")
            or "bookings@localhost"
        ),
    }


def _change_total(report: dict) -> int:
    changes = report["changes"]
    return sum(len(changes[key]) for key in ("changed", "added", "removed"))


def _split_checks(report: dict) -> tuple[list[dict], list[dict]]:
    errors = [check for check in report["checks"] if check["level"] == "error"]
    others = [check for check in report["checks"] if check["level"] != "error"]
    return errors, others


def _subject(report: dict, before: dict | None) -> str:
    day = date.fromisoformat(report["day"])
    errors, _ = _split_checks(report)
    changes = _change_total(report)
    if before is None:
        parts = [f"baseline, {len(report['entries'])} prices"]
    else:
        parts = [
            f"{changes} change{'s' if changes != 1 else ''}"
            if changes
            else "no changes"
        ]
    if errors:
        parts.append(f"{len(errors)} to fix")
    due = sum(1 for row in report.get("reviews", []) if row["stale"])
    if due:
        parts.append(f"{due} rate re-check{'s' if due != 1 else ''} due")
    return f"XpressTours price check, {day:%-d %b}: {', '.join(parts)}"


def _email_text(report: dict, before: dict | None) -> str:
    day = date.fromisoformat(report["day"])
    # On the very first run every price would read as "new"; the baseline is
    # better described in one line than as a 523-row list.
    changes = (
        {"changed": [], "added": [], "removed": []} if before is None else report["changes"]
    )
    total = len(report["entries"])
    errors, others = _split_checks(report)

    lines = [f"XpressTours daily price check — {day:%A %-d %B %Y}", ""]
    if before:
        prior = date.fromisoformat(before["day"])
        lines.append(
            f"{total} prices confirmed. {_change_total(report)} "
            f"change{'s' if _change_total(report) != 1 else ''} since {prior:%-d %B}."
        )
    else:
        lines.append(
            f"{total} prices confirmed. First check — this is the baseline; "
            "changes show from tomorrow."
        )

    lines += ["", "CHANGES"]
    if before is None:
        lines.append("  The baseline, so there is nothing to compare yet.")
    elif not _change_total(report):
        lines.append("  Nothing moved since the last check.")
    for row in changes["changed"]:
        lines.append(
            f"  {row['label']} ({row['group']}, {row['detail']}): "
            f"{_money(row['before'], row['currency'])} -> {_money(row['after'], row['currency'])}"
        )
    for row in changes["added"]:
        lines.append(
            f"  New: {row['label']} ({row['group']}) at {_money(row['amount'], row['currency'])}"
        )
    for row in changes["removed"]:
        lines.append(
            f"  Gone: {row['label']} ({row['group']}) was {_money(row['amount'], row['currency'])}"
        )

    lines += ["", "NEEDS ATTENTION"]
    if not errors and not others:
        lines.append("  All checks passed.")
    for check in errors:
        lines.append(f"  ! {check['text']}")
    for check in others:
        lines.append(f"  - {check['text']}")

    lines += ["", "RATE RE-CHECKS"]
    for row in report.get("reviews", []):
        if row["days"] is None:
            lines.append(
                f"  ! {row['label']}: no re-check on record (limit {row['limit']} days) "
                f"— {row['fix']} before quoting."
            )
        elif row["stale"]:
            lines.append(
                f"  ! {row['label']}: last checked {row['days']} days ago "
                f"({date.fromisoformat(row['checked']):%d %b %Y}), "
                f"past the {row['limit']}-day limit "
                f"— {row['fix']}."
            )
        else:
            lines.append(
                f"  - {row['label']}: checked {row['days']} days ago "
                f"({date.fromisoformat(row['checked']):%d %b %Y})."
            )

    lines += ["", "PRICES CONFIRMED"]
    for group, count in report["counts"].items():
        lines.append(f"  {group}: {count}")

    base = os.environ.get("SITE_URL", "http://localhost:3000").rstrip("/")
    lines += [
        "",
        "Nothing has been changed: a price is a commercial decision. Correct a wrong",
        "number at its source — data.py for trip prices, transport.py for tickets,",
        "the rate plan for hotel rates.",
        "",
        f"Open the price check: {base}/admin/prices",
    ]
    return "\n".join(lines)


def _email_html(report: dict, before: dict | None) -> str:
    day = date.fromisoformat(report["day"])
    changes = (
        {"changed": [], "added": [], "removed": []} if before is None else report["changes"]
    )
    errors, others = _split_checks(report)
    total = len(report["entries"])
    count = _change_total(report)

    rows = []
    for row in changes["changed"]:
        rows.append(
            '<tr>'
            f'<td style="padding:8px 14px 8px 0;border-bottom:1px solid #ecefe9;">'
            f'<strong style="color:#16211c;">{escape(row["label"])}</strong><br>'
            f'<span style="color:#7d8a83;font-size:12px;">{escape(row["group"])} '
            f'&middot; {escape(row["detail"])}</span></td>'
            f'<td style="padding:8px 14px 8px 0;border-bottom:1px solid #ecefe9;'
            f'color:#7d8a83;white-space:nowrap;">{_money(row["before"], row["currency"])}</td>'
            f'<td style="padding:8px 0;border-bottom:1px solid #ecefe9;'
            f'white-space:nowrap;color:#16211c;"><strong>{_money(row["after"], row["currency"])}</strong></td>'
            '</tr>'
        )
    for row in changes["added"]:
        rows.append(
            '<tr>'
            f'<td style="padding:8px 14px 8px 0;border-bottom:1px solid #ecefe9;">'
            f'<strong style="color:#16211c;">{escape(row["label"])}</strong><br>'
            f'<span style="color:#7d8a83;font-size:12px;">{escape(row["group"])} '
            f'&middot; {escape(row["detail"])}</span></td>'
            '<td style="padding:8px 14px 8px 0;border-bottom:1px solid #ecefe9;color:#7d8a83;">&mdash;</td>'
            f'<td style="padding:8px 0;border-bottom:1px solid #ecefe9;white-space:nowrap;">'
            f'<strong style="color:#16211c;">{_money(row["amount"], row["currency"])}</strong> '
            '<span style="color:#5e774e;font-size:12px;">new</span></td>'
            '</tr>'
        )
    for row in changes["removed"]:
        rows.append(
            '<tr>'
            f'<td style="padding:8px 14px 8px 0;border-bottom:1px solid #ecefe9;">'
            f'<strong style="color:#16211c;">{escape(row["label"])}</strong><br>'
            f'<span style="color:#7d8a83;font-size:12px;">{escape(row["group"])} '
            f'&middot; {escape(row["detail"])}</span></td>'
            f'<td style="padding:8px 14px 8px 0;border-bottom:1px solid #ecefe9;'
            f'color:#7d8a83;white-space:nowrap;">{_money(row["amount"], row["currency"])}</td>'
            '<td style="padding:8px 0;border-bottom:1px solid #ecefe9;color:#a3543f;">gone</td>'
            '</tr>'
        )
    change_block = (
        '<table role="presentation" cellpadding="0" cellspacing="0" '
        'style="width:100%;border-collapse:collapse;margin:6px 0 4px;">'
        + "".join(rows)
        + "</table>"
        if rows
        else (
            '<p style="margin:6px 0 0;color:#4c564f;font-size:14px;">'
            + (
                "First check: this is the baseline, so changes show from tomorrow."
                if before is None
                else "Nothing moved since the last check."
            )
            + "</p>"
        )
    )

    if errors or others:
        items = "".join(
            f'<li style="margin:0 0 6px;color:{"#8d3b25" if c["level"] == "error" else "#4c564f"};">'
            f'{escape(c["text"])}</li>'
            for c in errors + others
        )
        check_block = f'<ul style="margin:6px 0 0;padding-left:18px;font-size:14px;">{items}</ul>'
    else:
        check_block = (
            '<p style="margin:6px 0 0;color:#4c564f;font-size:14px;">All checks passed.</p>'
        )

    review_rows = "".join(
        f'<li style="margin:0 0 6px;color:{"#8d3b25" if row["stale"] else "#4c564f"};">'
        f'<strong>{escape(row["label"])}</strong> &mdash; '
        + (
            f'no re-check on record (limit {row["limit"]} days)'
            if row["days"] is None
            else f'checked {row["days"]} days ago '
            f'({date.fromisoformat(row["checked"]):%d %b %Y})'
            + (
                f', past the {row["limit"]}-day limit'
                if row["stale"]
                else ""
            )
        )
        + "</li>"
        for row in report.get("reviews", [])
    )
    review_block = (
        f'<ul style="margin:6px 0 0;padding-left:18px;font-size:14px;">{review_rows}</ul>'
        if review_rows
        else ""
    )

    counts = " &middot; ".join(
        f'{escape(group)} {count}' for group, count in report["counts"].items() if count
    )
    lead = (
        f"{total} prices confirmed. {count} change{'s' if count != 1 else ''} "
        f"since {date.fromisoformat(before['day']):%-d %B}."
        if before
        else f"{total} prices confirmed. First check — the baseline."
    )
    base = os.environ.get("SITE_URL", "http://localhost:3000").rstrip("/")

    return f"""<!doctype html>
<html><body style="margin:0;padding:24px;background:#f4f6f2;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;">
<div style="max-width:640px;margin:0 auto;background:#ffffff;border:1px solid #e3e7de;border-radius:10px;overflow:hidden;">
  <div style="background:#16211c;color:#f4f6f2;padding:18px 24px;">
    <div style="font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:#b9c7bb;">XpressTours &middot; daily price check</div>
    <div style="font-size:20px;margin-top:4px;">{day:%A %-d %B %Y}</div>
  </div>
  <div style="padding:20px 24px 8px;">
    <p style="margin:0;font-size:15px;color:#16211c;">{lead}</p>
    <h2 style="margin:22px 0 0;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#7d8a83;">Changes</h2>
    {change_block}
    <h2 style="margin:22px 0 0;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#7d8a83;">Needs attention</h2>
    {check_block}
    <h2 style="margin:22px 0 0;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:#7d8a83;">Rate re-checks</h2>
    {review_block}
    <p style="margin:22px 0 0;font-size:12px;color:#7d8a83;line-height:1.7;">{counts}</p>
    <p style="margin:18px 0 0;font-size:13px;color:#4c564f;line-height:1.6;">
      Nothing has been changed automatically — a price is a commercial decision. Correct a wrong
      number at its source: data.py for trip prices, transport.py for tickets, the rate plan for hotel rates.
    </p>
    <p style="margin:18px 0 24px;">
      <a href="{escape(base)}/admin/prices" style="display:inline-block;background:#5e774e;color:#ffffff;text-decoration:none;padding:10px 18px;border-radius:6px;font-size:14px;">Open the price check</a>
    </p>
  </div>
</div>
</body></html>"""


def _emailed_marker(day: date) -> Path:
    return SNAPSHOT_DIR / f"{day.isoformat()}.emailed"


def _already_emailed(day: date) -> bool:
    return _emailed_marker(day).exists()


def email_report(report: dict, before: dict | None) -> tuple[bool, str]:
    """Mail one report to NOTIFY_EMAIL. Returns (sent, why not)."""
    recipients = _notify_recipients()
    if not recipients:
        return False, "NOTIFY_EMAIL is empty in .env"
    settings = _smtp_settings()
    if not settings["user"] or not settings["password"] or settings["password"].startswith("PASTE-"):
        return False, "SMTP_USER and SMTP_PASSWORD are not set in .env"

    message = EmailMessage()
    message["Subject"] = _subject(report, before)
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Date"] = formatdate(localtime=True)
    message["X-Event"] = "price_check"
    message.set_content(_email_text(report, before))
    message.add_alternative(_email_html(report, before), subtype="html")

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=20)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=20)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001 - a failed email must not stop the check
        _log(f"EMAIL FAILED to {', '.join(recipients)}: {type(exc).__name__}: {exc}")
        return False, f"{type(exc).__name__}: {exc}"

    _log(f"Emailed the {report['day']} report to {', '.join(recipients)}")
    return True, "sent"


def send_daily_email(force: bool = False) -> tuple[bool, str]:
    """Take a fresh check and mail it, once per day unless forced."""
    day = date.today()
    if not force and _already_emailed(day):
        return False, "already emailed today"
    report = run(day)
    before = previous(day)
    sent, note = email_report(report, before)
    if sent:
        _emailed_marker(day).write_text(
            f"{datetime.now().isoformat(timespec='seconds')} {', '.join(_notify_recipients())}\n",
            encoding="utf-8",
        )
    return sent, note


def email_note() -> str:
    """One line for the admin page saying where the morning copy goes."""
    recipients = _notify_recipients()
    if not recipients:
        return "No morning email yet: set NOTIFY_EMAIL in .env to receive it."
    sent = _already_emailed(date.today())
    return (
        f"Emailed to {', '.join(recipients)} every morning at {EMAIL_HOUR:02d}:00"
        + (" — today's copy has gone out." if sent else " — today's copy is still to go.")
    )


def run(day: date | None = None) -> dict:
    """Take today's snapshot, compare it with the last one, and write the report."""
    day = day or date.today()
    entries, checks = collect()
    report = {
        "day": day.isoformat(),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "entries": entries,
        "checks": checks,
        "counts": {
            group: sum(1 for entry in entries.values() if entry["group"] == group)
            for group in GROUP_ORDER
        },
    }
    before = previous(day)
    report["compared_with"] = before["day"] if before else None
    report["changes"] = diff(before, report)

    # A rate that moved today means someone was in it today, so that source is
    # freshly confirmed and its stale warning resets by itself.
    changed_groups = {
        row["group"]
        for key in ("changed", "added", "removed")
        for row in report["changes"][key]
    }
    if before is not None:
        for item in RECHECK_SOURCES:
            if item["group"] in changed_groups:
                record_review(
                    item["source"], day, by="daily check (the rates changed)"
                )

    report["reviews"] = review_status(day)
    report["checks"].extend(_review_checks(report["reviews"]))

    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    (SNAPSHOT_DIR / f"{report['day']}.json").write_text(
        json.dumps(report, indent=1), encoding="utf-8"
    )
    path = write_report(report, before)

    change_count = sum(len(report["changes"][key]) for key in ("changed", "added", "removed"))
    errors = sum(1 for check in checks if check["level"] == "error")
    _log(
        f"{report['day']}: {len(entries)} prices checked, {change_count} change(s), "
        f"{errors} error(s) — {path.relative_to(BASE_DIR)}"
    )
    return report


def by_group(entries: dict) -> list[tuple[str, list[dict]]]:
    """Entries grouped in reading order, each group sorted by label."""
    groups = []
    for group in GROUP_ORDER:
        rows = sorted(
            (entry for entry in entries.values() if entry["group"] == group),
            key=lambda entry: (entry["label"], entry["currency"], entry["detail"]),
        )
        if rows:
            groups.append((group, rows))
    return groups


def start_loop(logger=None):
    """Keep today's check current, and mail the report once each morning."""

    def loop():
        retry_at = None
        warned_day = None
        while True:
            try:
                if not (SNAPSHOT_DIR / f"{date.today().isoformat()}.json").exists():
                    report = run()
                    if logger is not None:
                        logger.info("Daily price check written for %s", report["day"])
            except Exception as exc:  # noqa: BLE001
                _log(f"FAILED: {type(exc).__name__}: {exc}")
                if logger is not None:
                    logger.warning("Daily price check failed — see logs/price-check.log")

            try:
                now = datetime.now()
                if (
                    now.hour >= EMAIL_HOUR
                    and not _already_emailed(now.date())
                    and (retry_at is None or now >= retry_at)
                ):
                    sent, note = send_daily_email()
                    if sent:
                        retry_at = None
                        if logger is not None:
                            logger.info(
                                "Price check emailed to %s", ", ".join(_notify_recipients())
                            )
                    else:
                        retry_at = now + timedelta(minutes=EMAIL_RETRY_MINUTES)
                        if note != "already emailed today" and warned_day != now.date():
                            warned_day = now.date()
                            if logger is not None:
                                logger.warning("Price check could not be emailed — %s", note)
            except Exception as exc:  # noqa: BLE001
                retry_at = datetime.now() + timedelta(minutes=EMAIL_RETRY_MINUTES)
                _log(f"EMAIL FAILED: {type(exc).__name__}: {exc}")

            time.sleep(CHECK_EVERY_MINUTES * 60)

    thread = threading.Thread(target=loop, name="price-check", daemon=True)
    thread.start()
    return thread


if __name__ == "__main__":
    if "--email" in sys.argv:
        sent, note = send_daily_email(force=True)
        print(
            "Emailed the price check."
            if sent
            else f"Not emailed: {note}"
        )
        raise SystemExit(0 if sent else 1)
    report = run()
    print(f"Price check written for {report['day']} — logs/price-reports/{report['day']}.md")
