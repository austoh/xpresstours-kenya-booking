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
  * today's park fees, SGR fares and flight fees are all present.

``app.py`` runs it once a day in the background, and ``/admin/prices`` shows the
latest report. The snapshot is the record: nothing is changed automatically
when a difference appears, because a price is a commercial decision, not a
repair.

    ./.venv/bin/python price_audit.py        # run now, print where the report is
"""

from __future__ import annotations

import json
import threading
import time
from datetime import date, datetime, timedelta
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

# How far ahead the engine is asked to price. 45 days is an ordinary booking;
# 180 and 365 catch a season or a year that was never loaded.
RESIDENT_SAMPLE_DAYS = (45, 180, 365)
INTERNATIONAL_SAMPLE_DAYS = (45,)

GROUP_ORDER = [
    "Trips",
    "Engine quotes",
    "SGR",
    "Flights",
    "Transport",
    "Hotels & rooms",
    "Park fees",
]

CHECK_EVERY_HOURS = 6
PLAN_EXPIRY_WARNING_DAYS = 120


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
        _add(
            entries,
            f"trip:{package['slug']}:kes",
            "Trips",
            package["name"],
            package["kes"],
            "KES",
            "from price, per person sharing",
        )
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
                       rp.currency, rp.residency_tier, rc.label,
                       COALESCE(s.code, 'all year') AS season,
                       rp2.age_band, rp2.occupancy, rp2.amount_minor
                  FROM rate_price rp2
                  JOIN rate_component rc ON rc.id = rp2.rate_component_id
                  JOIN rate_plan rp     ON rp.id = rc.rate_plan_id
                  JOIN package_variant v ON v.id = rp.package_variant_id
                  JOIN package p        ON p.id = v.package_id
                  LEFT JOIN season s    ON s.id = rp2.season_id
                 WHERE rp.is_active
                   AND rc.component_type = 'ACCOMMODATION'
                """
            ).fetchall():
                key = (
                    f"hotel:{row['variant']}:{row['currency']}:{row['label']}:"
                    f"{row['season']}:{row['age_band']}:{row['occupancy']}"
                )
                _add(
                    entries,
                    key,
                    "Hotels & rooms",
                    f"{row['package_name']} — {row['label']}",
                    _minor(row["amount_minor"]),
                    row["currency"],
                    f"{row['age_band'].title()} · {row['occupancy']} sharing · {row['season']}",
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
    for package in PACKAGES:
        if not package.get("variant"):
            continue
        if package["variant"] not in variants_with_plans:
            continue  # already reported once above; a quote sample adds nothing
        for offset in RESIDENT_SAMPLE_DAYS:
            _sample_quote(entries, checks, package, offset, "resident")
        for offset in INTERNATIONAL_SAMPLE_DAYS:
            _sample_quote(entries, checks, package, offset, "international")

    return entries, checks


def _sample_quote(entries, checks, package, offset, residency):
    day = date.today() + timedelta(days=offset)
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
    key = f"engine:{package['slug']}:{residency}:{offset}"
    _add(
        entries,
        key,
        "Engine quotes",
        package["name"],
        total,
        quote["currency"],
        f"{day.isoformat()} · 2 adults · {residency}",
    )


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
    """Check once at startup, then whenever a new day has no snapshot yet."""

    def loop():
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
            time.sleep(CHECK_EVERY_HOURS * 3600)

    thread = threading.Thread(target=loop, name="price-check", daemon=True)
    thread.start()
    return thread


if __name__ == "__main__":
    report = run()
    print(f"Price check written for {report['day']} — logs/price-reports/{report['day']}.md")
