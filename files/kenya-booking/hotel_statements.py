"""Monday morning: close last week's hotel statements and email them out.

A hotel is paid after the stay, on the Monday following check-out. This job is
what makes that Monday happen: it closes every complete week that has not been
closed yet, writes the figures down in ``hotel_statement``, and emails each
hotel its statement plus a running total of what we still owe it.

How a week is decided:

* **Monday to Sunday.** ``date_trunc('week', check_out)`` — a stay belongs to
  the week its guest checked out, which is the week we pay it.
* **Only complete weeks.** A week is closed once its Sunday has gone by, so a
  late booking change on Sunday evening is still part of the statement.
* **Void stays are left out.** A cancelled or refunded booking is not a stay and
  is not charged (see ``hotel_portal.void_for_booking``); it is listed at the
  bottom of the email so the hotel can see why it is missing.
* **Closing is final, emailing is once.** The figures are copied into
  ``hotel_statement`` when the week closes, and ``emailed_at`` is set only after
  the mail server accepted the message. Running the job twice closes nothing
  twice and sends nothing twice; a week whose email failed is retried on the
  next run, still with the figures it was closed with.

Run it from cron on Monday morning (EAT)::

    0 6 * * 1  cd /path/to/site && .venv/bin/python hotel_statements.py

Useful switches::

    --dry-run          close nothing, send nothing, print what would happen
    --week 2026-12-07  close that Monday's week only
    --no-email         close the weeks but send nothing (for a backfill)
"""

from __future__ import annotations

import argparse
import os
import smtplib
import ssl
import sys
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any, Callable

import env_file
import site_db

env_file.load()   # cron passes no environment; DATABASE_URL comes from .env

try:
    from zoneinfo import ZoneInfo

    NAIROBI = ZoneInfo("Africa/Nairobi")
except Exception:  # pragma: no cover - no tzdata on the box
    NAIROBI = timezone(timedelta(hours=3))

LOOKBACK_WEEKS = 8
TIMEOUT_SECONDS = 20


class StatementError(RuntimeError):
    """The job could not close or send a statement."""


# ------------------------------------------------------------------- the week
def nairobi_today() -> date:
    return datetime.now(NAIROBI).date()


def monday_of(day: date) -> date:
    """The Monday of ``day``'s week — how a week is named everywhere here."""
    return day - timedelta(days=day.weekday())


def week_label(week_start: date) -> str:
    """'Monday 30 November – Sunday 6 December 2026'."""
    end = week_start + timedelta(days=6)
    return f"Monday {week_start.day} {week_start:%B} – Sunday {end.day} {end:%B %Y}"


def _money(currency: str, minor) -> str:
    return f"{currency} {int(minor or 0) / 100:,.0f}"


def _nights(stay) -> str:
    if stay["check_in"] and stay["check_out"]:
        return str((stay["check_out"] - stay["check_in"]).days)
    return "—"


# --------------------------------------------------------------- close a week
def _week_stays(conn, hotel_id, week_start: date) -> list[dict[str, Any]]:
    return (
        conn.execute(
            """
            SELECT *
              FROM hotel_stay
             WHERE hotel_id = ?
               AND date_trunc('week',
                     COALESCE(check_out, check_in, created_at::date))::date = ?
             ORDER BY check_in NULLS LAST, reference
            """,
            (hotel_id, week_start),
        ).fetchall()
        or []
    )


def close_statement(conn, hotel_id, week_start: date) -> list[dict[str, Any]]:
    """Write this hotel's closed week down, one row per currency.

    Returns the rows that exist afterwards for that week (new or already
    closed), so a retry picks up a week that was closed but never emailed.
    """
    live = [row for row in _week_stays(conn, hotel_id, week_start) if row["status"] != "void"]
    by_currency: dict[str, dict[str, int]] = {}
    for stay in live:
        bucket = by_currency.setdefault(
            stay["currency"], {"stays": 0, "gross": 0, "commission": 0, "net": 0}
        )
        bucket["stays"] += 1
        bucket["gross"] += int(stay["gross_minor"])
        bucket["commission"] += int(stay["commission_minor"])
        bucket["net"] += int(stay["net_minor"])

    written: list[dict[str, Any]] = []
    for currency, totals in sorted(by_currency.items()):
        row = conn.execute(
            """
            INSERT INTO hotel_statement
                (hotel_id, week_start, currency, stays, gross_minor,
                 commission_minor, net_minor)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (hotel_id, week_start, currency) DO NOTHING
            RETURNING *
            """,
            (
                hotel_id,
                week_start,
                currency,
                totals["stays"],
                totals["gross"],
                totals["commission"],
                totals["net"],
            ),
        ).fetchone()
        if row is None:  # already closed — read what is on record
            row = conn.execute(
                "SELECT * FROM hotel_statement "
                " WHERE hotel_id = ? AND week_start = ? AND currency = ?",
                (hotel_id, week_start, currency),
            ).fetchone()
        written.append(row)
    return written


# ---------------------------------------------------------------- what we owe
def outstanding(conn, hotel_id) -> list[dict[str, Any]]:
    """Every unpaid stay for this hotel, totalled per currency."""
    return (
        conn.execute(
            """
            SELECT currency,
                   count(*) AS stays,
                   COALESCE(sum(net_minor), 0) AS net_minor
              FROM hotel_stay
             WHERE hotel_id = ? AND status = 'due'
             GROUP BY currency
             ORDER BY currency
            """,
            (hotel_id,),
        ).fetchall()
        or []
    )


# ------------------------------------------------------------------- the email
def smtp_settings() -> dict[str, Any]:
    """The same settings the site's other mail uses (see app.smtp_settings)."""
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


def deliver(message: EmailMessage, sender: Callable[[EmailMessage], None] | None = None) -> None:
    """Hand the message to the mail server. Raises on anything that goes wrong."""
    if sender is not None:
        sender(message)
        return
    settings = smtp_settings()
    if settings["password"].startswith("PASTE-"):
        raise StatementError(
            "SMTP is not configured (SMTP_PASSWORD still holds a placeholder)"
        )
    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(
                settings["host"], settings["port"], timeout=TIMEOUT_SECONDS
            )
        else:
            server = smtplib.SMTP(
                settings["host"], settings["port"], timeout=TIMEOUT_SECONDS
            )
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise StatementError(f"The mail server refused the message: {exc}") from exc


def statement_message(
    hotel: dict[str, Any],
    week_start: date,
    statements: list[dict[str, Any]],
    stays: list[dict[str, Any]],
    owed: list[dict[str, Any]],
) -> EmailMessage:
    """The statement email: the week's stays, the money, and what we owe now."""
    live = [stay for stay in stays if stay["status"] != "void"]
    cancelled = [stay for stay in stays if stay["status"] == "void"]
    lines: list[str] = [
        f"Hello {hotel['contact_name'] or hotel['name']},",
        "",
        f"Your statement for the week of {week_label(week_start)} is closed.",
        "Guests pay XpressTours; we keep our commission and pay you the rest.",
        "",
        "YOUR STAYS THAT WEEK",
    ]

    if live:
        header = (
            f"{'Reference':<18} {'Guest':<20} {'In':<8} {'Out':<8} "
            f"{'Nights':>6} {'Accommodation':>16} {'Commission':>13} {'Net to you':>14}"
        )
        lines.append(header)
        lines.append("-" * len(header))
        for stay in live:
            guest = (stay["guest_name"] or "—")[:20]
            lines.append(
                f"{stay['reference']:<18} {guest:<20} "
                f"{stay['check_in'].strftime('%d %b') if stay['check_in'] else '—':<8} "
                f"{stay['check_out'].strftime('%d %b') if stay['check_out'] else '—':<8} "
                f"{_nights(stay):>6} "
                f"{_money(stay['currency'], stay['gross_minor']):>16} "
                f"{_money(stay['currency'], stay['commission_minor']):>13} "
                f"{_money(stay['currency'], stay['net_minor']):>14}"
            )
    else:
        lines.append("No stays to charge for that week.")

    for statement in statements:
        currency = statement["currency"]
        lines += [
            "",
            f"WHAT THAT WEEK IS WORTH ({currency})",
            f"  Accommodation, what the guest paid   {_money(currency, statement['gross_minor'])}",
            f"  Commission kept by XpressTours     − {_money(currency, statement['commission_minor'])}",
            f"  Due to you for the week             {_money(currency, statement['net_minor'])}",
        ]

    lines += ["", "WHAT WE OWE YOU NOW, ALL WEEKS NOT YET PAID"]
    if owed:
        for bucket in owed:
            lines.append(
                f"  {_money(bucket['currency'], bucket['net_minor'])} "
                f"({bucket['stays']} stay{'s' if int(bucket['stays']) != 1 else ''})"
            )
    else:
        lines.append("  Nothing outstanding.")

    if cancelled:
        lines += ["", "CANCELLED OR REFUNDED — NOT CHARGED"]
        for stay in cancelled:
            lines.append(f"  {stay['reference']}  {stay['guest_name'] or '—'}")
    else:
        lines += ["", "CANCELLED OR REFUNDED — NOT CHARGED", "  None that week."]

    site_url = os.environ.get("SITE_URL", "http://localhost:3000").rstrip("/")
    lines += [
        "",
        "You can see the same statement, with your other weeks, by signing in:",
        f"  {site_url}/partners/login",
        "",
        "We pay on the Monday following check-out, within three working days.",
        "This statement is also your commission invoice for the week.",
        "",
        "XpressTours",
    ]

    message = EmailMessage()
    message["Subject"] = (
        f"Your XpressTours statement — week of "
        f"{week_start.day} {week_start:%B %Y}"
    )
    message["From"] = smtp_settings()["sender"]
    message["To"] = hotel["contact_email"]
    message.set_content("\n".join(lines))
    return message


# ------------------------------------------------------------------ the runner
def _hotel(conn, hotel_id) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT * FROM hotel_partner WHERE id = ?", (hotel_id,)
    ).fetchone()


def pending_weeks(conn, *, today: date, weeks: int = LOOKBACK_WEEKS) -> list[dict[str, Any]]:
    """Complete weeks with payable stays that have not been closed yet."""
    earliest = today - timedelta(days=(weeks + 1) * 7)
    rows = (
        conn.execute(
            """
            SELECT DISTINCT s.hotel_id,
                   date_trunc('week',
                     COALESCE(s.check_out, s.check_in, s.created_at::date))::date
                     AS week_start
              FROM hotel_stay s
              JOIN hotel_partner h ON h.id = s.hotel_id
             WHERE s.status <> 'void'
               AND h.status <> 'suspended'
            """,
        ).fetchall()
        or []
    )
    pending = []
    for row in rows:
        week_start = row["week_start"]
        if week_start + timedelta(days=6) >= today:   # the week has not ended
            continue
        if week_start < earliest:
            continue
        closed = conn.execute(
            "SELECT 1 FROM hotel_statement WHERE hotel_id = ? AND week_start = ?",
            (row["hotel_id"], week_start),
        ).fetchone()
        if closed:
            continue
        pending.append({"hotel_id": row["hotel_id"], "week_start": week_start})
    return sorted(pending, key=lambda item: (item["week_start"], str(item["hotel_id"])))


def run(
    *,
    conn=None,
    today: date | None = None,
    week: date | None = None,
    weeks: int = LOOKBACK_WEEKS,
    send: bool = True,
    dry_run: bool = False,
    sender: Callable[[EmailMessage], None] | None = None,
) -> dict[str, Any]:
    """Close every unclosed week, then email what has not been emailed.

    ``week`` closes just that Monday's week. ``send=False`` closes without
    emailing. ``dry_run`` changes nothing. Pass ``conn`` to keep the caller's
    transaction (nothing is committed here); leave it None and the job commits.
    """
    day = today or nairobi_today()
    owns_connection = conn is None
    if owns_connection:
        # The statement table is part of the site's schema; make sure it is
        # there even if this job runs before the web app ever has.
        site_db.ensure_schema()
        conn = site_db.connect()

    summary: dict[str, Any] = {
        "today": day.isoformat(),
        "closed": [],
        "emailed": [],
        "failed": [],
        "dry_run": dry_run,
    }

    try:
        if week is not None:
            hotels = (
                conn.execute(
                    "SELECT DISTINCT hotel_id FROM hotel_stay WHERE status <> 'void'"
                ).fetchall()
                or []
            )
            targets = [{"hotel_id": row["hotel_id"], "week_start": week} for row in hotels]
        else:
            targets = pending_weeks(conn, today=day, weeks=weeks)

        for target in targets:
            hotel_id = target["hotel_id"]
            week_start = target["week_start"]
            hotel = _hotel(conn, hotel_id)
            if hotel is None:
                continue
            if dry_run:
                stays = _week_stays(conn, hotel_id, week_start)
                live = [s for s in stays if s["status"] != "void"]
                if not live:
                    continue
                summary["closed"].append(
                    {
                        "hotel": hotel["name"],
                        "week": week_start.isoformat(),
                        "stays": len(live),
                        "currencies": sorted({s["currency"] for s in live}),
                        "dry_run": True,
                    }
                )
                continue

            rows = close_statement(conn, hotel_id, week_start)
            if not rows:
                continue
            summary["closed"].append(
                {
                    "hotel": hotel["name"],
                    "week": week_start.isoformat(),
                    "stays": sum(int(row["stays"]) for row in rows),
                    "currencies": [row["currency"] for row in rows],
                }
            )

        if owns_connection and not dry_run:
            conn.commit()

        if dry_run or not send:
            return summary

        # Anything closed but never emailed — including a week whose email
        # failed on an earlier run — goes out now, oldest week first. This looks
        # at the statement table rather than at what this run closed, so a
        # failed send is retried even when nothing new closes.
        waiting = (
            conn.execute(
                "SELECT DISTINCT hotel_id FROM hotel_statement "
                " WHERE emailed_at IS NULL"
            ).fetchall()
            or []
        )
        for hotel_id in sorted({str(row["hotel_id"]) for row in waiting}):
            hotel = _hotel(conn, hotel_id)
            if hotel is None:
                continue
            pending = (
                conn.execute(
                    "SELECT DISTINCT week_start FROM hotel_statement "
                    " WHERE hotel_id = ? AND emailed_at IS NULL "
                    " ORDER BY week_start",
                    (hotel_id,),
                ).fetchall()
                or []
            )
            for row in pending:
                week_start = row["week_start"]
                statements = (
                    conn.execute(
                        "SELECT * FROM hotel_statement "
                        " WHERE hotel_id = ? AND week_start = ? ORDER BY currency",
                        (hotel_id, week_start),
                    ).fetchall()
                    or []
                )
                stays = _week_stays(conn, hotel_id, week_start)
                owed = outstanding(conn, hotel_id)
                message = statement_message(hotel, week_start, statements, stays, owed)
                try:
                    deliver(message, sender)
                except Exception as exc:  # noqa: BLE001 - one hotel must not stop the rest
                    conn.execute(
                        "UPDATE hotel_statement SET email_error = ? "
                        " WHERE hotel_id = ? AND week_start = ?",
                        (str(exc)[:500], hotel_id, week_start),
                    )
                    if owns_connection:
                        conn.commit()
                    summary["failed"].append(
                        {
                            "hotel": hotel["name"],
                            "week": week_start.isoformat(),
                            "error": str(exc),
                        }
                    )
                    continue
                conn.execute(
                    "UPDATE hotel_statement SET emailed_at = now(), email_error = '' "
                    " WHERE hotel_id = ? AND week_start = ?",
                    (hotel_id, week_start),
                )
                if owns_connection:
                    conn.commit()
                summary["emailed"].append(
                    {
                        "hotel": hotel["name"],
                        "to": hotel["contact_email"],
                        "week": week_start.isoformat(),
                        "net": [
                            {"currency": s["currency"], "minor": int(s["net_minor"])}
                            for s in statements
                        ],
                    }
                )
        return summary
    except Exception:
        if owns_connection:
            conn.rollback()
        raise
    finally:
        if owns_connection:
            conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Close last week's hotel statements and email them."
    )
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--no-email", action="store_true", help="close, but send nothing")
    parser.add_argument(
        "--week",
        metavar="YYYY-MM-DD",
        help="close only the week beginning on this Monday",
    )
    args = parser.parse_args(argv)

    week = None
    if args.week:
        try:
            week = date.fromisoformat(args.week)
        except ValueError:
            print("hotel_statements: --week must be YYYY-MM-DD", file=sys.stderr)
            return 2
        if week.weekday() != 0:
            print("hotel_statements: --week must be a Monday", file=sys.stderr)
            return 2

    try:
        summary = run(
            week=week, dry_run=args.dry_run, send=not args.no_email
        )
    except (site_db.StoreUnavailable, StatementError) as exc:
        print(f"hotel_statements: {exc}", file=sys.stderr)
        return 1

    for item in summary["closed"]:
        print(
            f"closed  {item['hotel']} — week of {item['week']}: "
            f"{item['stays']} stay(s)"
        )
    if summary["dry_run"]:
        print(f"dry run: {len(summary['closed'])} week(s) would close")
        return 0
    for item in summary["emailed"]:
        net = ", ".join(
            f"{bucket['currency']} {bucket['minor'] / 100:,.0f}"
            for bucket in item["net"]
        )
        print(f"emailed {item['hotel']} <{item['to']}> — week of {item['week']} ({net})")
    for item in summary["failed"]:
        print(
            f"FAILED  {item['hotel']} — week of {item['week']}: {item['error']}",
            file=sys.stderr,
        )
    print(
        f"{len(summary['closed'])} week(s) closed, {len(summary['emailed'])} emailed, "
        f"{len(summary['failed'])} to retry"
    )
    return 0 if not summary["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
