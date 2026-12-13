"""XpressTours — ticketing and tours booking site.

Run with:  python app.py   (http://127.0.0.1:3000)
"""

import base64
import csv
import gzip
import io
import hmac
import json
import os
import random
import re
import secrets
import smtplib
import ssl
import string
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.message import EmailMessage
from email.utils import formatdate
from html import escape

from flask import (
    Flask,
    Response,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask.sessions import SecureCookieSessionInterface
from werkzeug.middleware.proxy_fix import ProxyFix

import agreement_docs
import agreement_pdf
import air_routes
import data
import enquiries
import leave
import live_rates
import meal_plans
import search_hints
import trip_price
import audit
import countries
import backup
import ai_plan
import extras as extras_book
import fleet
import guide
import bnbs
import trip_builder
import booking
import briefings
import hotel_portal
import customers
import discounts
import drafts
import env_file
import fx
import fx_job
import photos
import places
import price_audit
import pricing
import quote_expiry
import quote_service
import flight_feed
import quote_store
import rate_enquiries
import reconciliation
import booking_costs
import company
import site_bookings
import site_db
import staff_records
import supplier_invoice
import suppliers
import team
import room_board
import ticket_desk
import tracking
import transport
from data import (
    CABINS,
    CABIN_NAMES,
    FAQS,
    FLIGHT_NOTE,
    INCLUDED,
    INTERNATIONAL_FLIGHTS,
    NOT_INCLUDED,
    PACKAGES,
    PACKAGE_BY_SLUG,
    PICKUP_POINTS,
    ROOM_TYPES,
    SERVICE_BY_SLUG,
    SERVICES,
    SHORT_ESCAPES,
    SGR_NOTES,
    SGR_SERVICES,
    SGR_SUSWA,
    SGR_TERMINI,
    STEPS,
    WHY_US,
    occasion_cards,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_env_file(path=None):
    """Read KEY=VALUE pairs from a local .env file (no extra dependency).

    The parser lives in env_file.py so the cron jobs can load .env too, without
    importing Flask.
    """
    env_file.load(path)


load_env_file()

ADMIN_KEY = os.environ.get("ADMIN_KEY", "kenya-admin")

# Sign-in finds an account from the password alone, so an account holding the
# owner's key would sign in as the owner. Tell the account forms to refuse it.
team.reserve_passwords(ADMIN_KEY)
CHILD_RATE = 0.6
BRAND = "XpressTours"
DEPOSIT_RATE = float(os.environ.get("DEPOSIT_RATE", "0.30"))
USD_KES_RATE = float(os.environ.get("USD_KES_RATE", "129"))
REMINDER_AFTER_HOURS = float(os.environ.get("REMINDER_AFTER_HOURS", "24"))
REMINDER_INTERVAL_MINUTES = int(os.environ.get("REMINDER_INTERVAL_MINUTES", "15"))
# Stop nudging after a fortnight: by then an unanswered request is a phone call
# for the team, not an automated email to a guest who has moved on.
REMINDER_MAX_AGE_DAYS = float(os.environ.get("REMINDER_MAX_AGE_DAYS", "14"))
# Nightly CBK USD→KES pull (§4.7). 01:15 EAT, as the spec's job runs.
FX_REFRESH_ENABLED = os.environ.get("FX_REFRESH_ENABLED", "1") == "1"
FX_REFRESH_HOUR = int(os.environ.get("FX_REFRESH_HOUR", "1"))
FX_REFRESH_MINUTE = int(os.environ.get("FX_REFRESH_MINUTE", "15"))
# The hotel portal opens in two stages. Until this is switched on, a hotel can
# sign in and set up its account and its rooms, but sees no arrivals, no money
# owed, no statements and no stay history — those blocks are off, and the
# statement pages redirect. Set HOTEL_PORTAL_BOOKINGS=1 to open them.
HOTEL_PORTAL_BOOKINGS_ENABLED = (
    os.environ.get("HOTEL_PORTAL_BOOKINGS", "0").strip().lower()
    in ("1", "true", "yes", "on")
)
# Retiring quotes nobody answered. A quote lives 40 minutes; sweep expired OPEN
# ones so the table stays the live shop window, not a graveyard of offers.
QUOTE_EXPIRY_ENABLED = os.environ.get("QUOTE_EXPIRY_ENABLED", "1") == "1"
QUOTE_EXPIRY_MINUTES = int(os.environ.get("QUOTE_EXPIRY_MINUTES", "10"))
SITE_URL = os.environ.get("SITE_URL", "http://localhost:3000").rstrip("/")

# Team-facing pipeline for a booking request.
STATUSES = [
    ("new", "New"),
    ("contacted", "Contacted"),
    ("quoted", "Quoted"),
    ("confirmed", "Confirmed"),
    ("no_response", "No response"),
    ("cancelled", "Cancelled"),
]
STATUS_LABELS = dict(STATUSES)

# How the guest wants to be reached. The form preselects WhatsApp, because that
# is what most guests here actually use; the desk gets a one-tap message button
# on a WhatsApp lead instead of dialling the number by hand.
CONTACT_CHANNELS = [
    ("whatsapp", "WhatsApp"),
    ("phone", "Phone call"),
    ("email", "Email"),
]
CONTACT_CHANNEL_LABELS = dict(CONTACT_CHANNELS)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-before-deploying")

# A tunnel or CDN sits in front of the site, so the visitor's address arrives in
# X-Forwarded-For and the scheme in X-Forwarded-Proto. Trust exactly one hop —
# the edge that proxy adds — so the team sign-in log names the visitor instead
# of the edge server, and https is recognised behind the proxy.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)


# The team signs in from an embedded preview panel as well as from a normal tab.
# A cookie named "session" can collide with the one the preview proxy sets on
# the same domain, and browsers drop a Lax cookie inside an embedded frame, so
# the team's cookie has its own name and is marked for embedded use.
app.config["SESSION_COOKIE_NAME"] = "calito_team"
app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 24 * 30

# ------------------------------------------------------ speed: gzip + caching
# Overseas visitors pay for every kilobyte, so text responses are compressed
# when the browser asks for it, and the files Flask serves itself are cached
# for a year. A year is only safe because every static URL carries a version
# taken from the files' own dates, so changing a stylesheet or a photo changes
# the URL and the visitor is never left looking at last month's copy.
COMPRESSIBLE = {
    "text/html",
    "text/css",
    "text/plain",
    "text/xml",
    "text/javascript",
    "application/javascript",
    "application/json",
    "application/xml",
    "application/xhtml+xml",
    "application/manifest+json",
    "image/svg+xml",
}
STATIC_MAX_AGE = int(os.environ.get("STATIC_MAX_AGE", 60 * 60 * 24 * 365))


def _static_version():
    """A stamp that only changes when something under static/ changes."""
    latest = 0
    for folder, _, names in os.walk(os.path.join(app.root_path, "static")):
        for name in names:
            try:
                latest = max(latest, int(os.path.getmtime(os.path.join(folder, name))))
            except OSError:
                pass
    return str(latest or 1)


STATIC_VERSION = _static_version()
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = STATIC_MAX_AGE


@app.url_defaults
def _version_static_urls(endpoint, values):
    """Add ?v=<stamp> to every url_for('static', …) so caches can be long."""
    if endpoint == "static" and "v" not in values:
        values["v"] = STATIC_VERSION


@app.after_request
def _gzip_text(response):
    """Compress text on the way out when the browser advertised gzip."""
    if response.mimetype not in COMPRESSIBLE:
        return response
    response.vary.add("Accept-Encoding")
    if "gzip" not in request.accept_encodings:
        return response
    if response.status_code < 200 or response.status_code >= 300:
        return response
    if response.headers.get("Content-Encoding"):
        return response
    # Byte ranges and HEADs must keep the length they promised.
    if request.method == "HEAD" or request.range:
        return response
    # send_file() streams straight from disk; read it so it can be squeezed.
    if response.direct_passthrough:
        response.direct_passthrough = False
    data = response.get_data()
    if len(data) < 700:
        return response
    etag, weak = response.get_etag()
    # The bytes differ from the file on disk, so the tag has to differ too.
    tagged = f"{etag}-gz" if etag else None
    if tagged and (request.if_none_match.contains_weak(tagged)):
        # A browser that already holds the compressed copy: nothing to send.
        response.status_code = 304
        response.set_etag(tagged, weak=weak)
        response.set_data(b"")
        response.headers.pop("Content-Length", None)
        return response
    packed = gzip.compress(data, compresslevel=6)
    if len(packed) >= len(data) * 0.92:
        return response
    response.set_data(packed)
    response.headers["Content-Encoding"] = "gzip"
    response.headers["Content-Length"] = str(len(packed))
    if tagged:
        response.set_etag(tagged, weak=weak)
    return response


@app.after_request
def _cache_headers(response):
    """A year for versioned static files; revalidate for the pages themselves."""
    if request.endpoint == "static" and response.status_code == 200:
        response.cache_control.public = True
        response.cache_control.max_age = STATIC_MAX_AGE
        response.cache_control.immutable = True
    elif response.mimetype == "text/html" and not response.cache_control.max_age:
        response.cache_control.no_cache = True
    return response


class _EmbeddableSessionInterface(SecureCookieSessionInterface):
    """Flask's signed-cookie session, plus the `Partitioned` flag.

    Browsers only keep a cookie inside a cross-site frame when it is Secure,
    SameSite=None and Partitioned. Flask 3.0 writes the first two from config
    but cannot emit the third, so this repeats its writer with that flag added.
    """

    def save_session(self, app, session, response):
        name = self.get_cookie_name(app)
        domain = self.get_cookie_domain(app)
        path = self.get_cookie_path(app)
        secure = self.get_cookie_secure(app)
        samesite = self.get_cookie_samesite(app)
        httponly = self.get_cookie_httponly(app)
        partitioned = bool(app.config.get("SESSION_COOKIE_PARTITIONED"))

        if session.accessed:
            response.vary.add("Cookie")

        if not session:
            if session.modified:
                response.delete_cookie(
                    name,
                    domain=domain,
                    path=path,
                    secure=secure,
                    samesite=samesite,
                    httponly=httponly,
                    partitioned=partitioned,
                )
                response.vary.add("Cookie")
            return

        if not self.should_set_cookie(app, session):
            return

        expires = self.get_expiration_time(app, session)
        val = self.get_signing_serializer(app).dumps(dict(session))
        response.set_cookie(
            name,
            val,
            expires=expires,
            httponly=httponly,
            domain=domain,
            path=path,
            secure=secure,
            samesite=samesite,
            partitioned=partitioned,
        )
        response.vary.add("Cookie")


app.session_interface = _EmbeddableSessionInterface()


@app.before_request
def _session_cookie_flags():
    """Follow how the request arrived when marking the sign-in cookie.

    Public traffic reaches us over HTTPS (the tunnel and the preview proxy send
    X-Forwarded-Proto), while local checks use plain HTTP, so the flags are set
    per request instead of being fixed for the whole app.
    """
    forwarded = (request.headers.get("X-Forwarded-Proto") or "")
    https = request.is_secure or forwarded.split(",")[0].strip().lower() == "https"
    app.config["SESSION_COOKIE_SECURE"] = https
    app.config["SESSION_COOKIE_SAMESITE"] = "None" if https else "Lax"
    app.config["SESSION_COOKIE_PARTITIONED"] = https
    return None
# Uploads are capped here so a huge request is refused before it is buffered;
# photos.py enforces the friendlier 8 MB limit inside that.
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024


@app.context_processor
def asset_version():
    """A stamp for the stylesheet link.

    Static files are served with a long cache, so a returning visitor would keep
    an old stylesheet for a year. The link carries the file's modification time
    instead, and the URL changes whenever the CSS does.
    """
    try:
        stamp = int(os.path.getmtime(os.path.join(BASE_DIR, "static", "css", "style.css")))
    except OSError:
        stamp = 0
    return {"style_version": stamp}


# --------------------------------------------------------------------------- db
def get_db():
    """The request's PostgreSQL connection (bookings, payments, quotes)."""
    if "db" not in g:
        g.db = site_db.connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# --------------------------------------------------------------- park fee cards
# The home and tickets cards say "park fees included". That is only true where
# the trip's own rate plan prices a PARK_FEE component — the same thing the
# booking quote looks at — so read it from the database rather than repeating
# the claim by hand in data.py.
_PARK_FEE_CODES = {"at": 0.0, "codes": frozenset()}


def variants_with_park_fees() -> frozenset:
    """Variant codes whose live rate plan charges a park fee.

    Cached for five minutes so a home page view stays one query, not one per
    card. If the database cannot be read we keep the last answer; on a cold
    start we claim nothing, because a missing note on a card is better than a
    promise the quote then breaks.
    """
    now = time.monotonic()
    if _PARK_FEE_CODES["at"] and now - _PARK_FEE_CODES["at"] < 300:
        return _PARK_FEE_CODES["codes"]
    try:
        rows = get_db().execute(
            "SELECT DISTINCT pv.code FROM package_variant pv "
            "JOIN rate_plan rp ON rp.package_variant_id = pv.id "
            "JOIN rate_component rc ON rc.rate_plan_id = rp.id "
            "WHERE rc.component_type = 'PARK_FEE' AND rp.is_active"
        ).fetchall()
        codes = frozenset(row["code"] for row in rows)
    except Exception as exc:  # noqa: BLE001 - a card note must never break the page
        # Wait the full five minutes before trying again, so a database outage
        # logs one line rather than one per card.
        _PARK_FEE_CODES["at"] = now
        app.logger.warning("Park fee lookup failed; card note left off: %s", exc)
        return _PARK_FEE_CODES["codes"]
    _PARK_FEE_CODES.update(at=now, codes=codes)
    return codes


@app.template_filter("park_fees_included")
def park_fees_included(package) -> bool:
    """True when this trip's rate plan prices a park fee."""
    if not package:
        return False
    return package.get("variant") in variants_with_park_fees()


def init_db():
    """Create/upgrade the site's tables in PostgreSQL. Never fatal at startup."""
    try:
        site_db.ensure_schema()
    except Exception:  # noqa: BLE001 - a missing database must not stop the site
        # Every worker upgrades the schema as it boots. Started together they
        # can collide (a deadlock, or a row the other one just inserted), so the
        # loser of that race waits a moment and tries once more.
        time.sleep(1)
        try:
            site_db.ensure_schema()
        except Exception as exc:  # noqa: BLE001 - still not fatal
            app.logger.error("Booking database unavailable at startup — %s", exc)
    # The live map's three tables are the tracking module's own, so they are
    # added here rather than in the site schema.
    try:
        db = site_db.connect()
    except Exception as exc:  # noqa: BLE001 - same rule: never fatal
        app.logger.error("Live map tables not added — %s", exc)
        return
    try:
        tracking.ensure_schema(db)
        db.commit()
    except Exception as exc:  # noqa: BLE001
        app.logger.error("Live map tables not added — %s", exc)
    finally:
        db.close()
    # A price the office set for a trip is put on the package list here, so the
    # guest pages, the quote and the booking form all read the same figure.
    try:
        db = site_db.connect()
        try:
            trip_price.apply(db)
            db.commit()
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - the list in code is the fallback
        app.logger.error("Office trip prices not applied — %s", exc)


init_db()


# ------------------------------------------------------------------- utilities
def make_reference():
    stamp = datetime.now().strftime("%y%m%d")
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"SSK-{stamp}-{suffix}"


def package_closed_on(package, day):
    """The closure window covering ``day``, or None.

    A camp that shuts for the long rains must not be sold for those dates. The
    quote engine prices any date the season calendar covers, so the closure is
    checked here, where the booking form validates what a guest typed.
    """
    if package is None or day is None:
        return None
    for first, last in package.get("closed_ranges") or ():
        if date.fromisoformat(first) <= day <= date.fromisoformat(last):
            return first, last
    return None


def quote(package, adults, children):
    """Return (total_kes, total_usd) for a package, or (None, None).

    This is the flat "from" price, now only a fallback: when the quote engine is
    reachable the booking form shows its itemisation instead.
    """
    if not package:
        return None, None
    # A trip can be published before it is priced (the card says "quote on
    # request"); there is nothing to fall back to until the cost is agreed.
    if package.get("kes") is None or package.get("usd") is None:
        return None, None
    adults = max(adults, 1)
    children = max(children, 0)
    kes = round(package["kes"] * adults + package["kes"] * CHILD_RATE * children)
    usd = round(package["usd"] * adults + package["usd"] * CHILD_RATE * children)
    return kes, usd


def engine_quote_for(package, travel_date, adults, children, residency, promo_code=None):
    """The engine's itemised quote for the form's inputs, or None.

    Returns ``{"lines": [...], "totals": {...}}`` on success, with the raw
    engine quote under ``"raw"`` so the booking step can redeem a promo code;
    ``{"error": {...}}`` when the engine can name a problem; and ``None`` when
    the engine is not configured or has no rate plan for the trip.
    """
    if package is None:
        return None
    day = quote_service.parse_date(travel_date)
    if day is None:
        return None
    try:
        adults = max(int(adults), 1)
        children = max(int(children), 0)
    except (TypeError, ValueError):
        return None
    if residency not in ("resident", "international"):
        residency = "resident"
    return quote_service.build(
        package, day, adults, children, residency, promo_code or None
    )


def engine_totals(package, travel_date, adults, children, residency, promo_code=None):
    """(total_kes, total_usd, resident_quote, international_quote).

    Both currencies are priced from their own rate plan, so a KES booking still
    shows a real USD figure beside it rather than an FX conversion. The promo
    code applies to the currency the customer is booking in, because that is the
    quote they are answering. Anything the engine cannot price falls back to the
    flat "from" price.
    """
    flat_kes, flat_usd = quote(package, adults, children)
    resident = engine_quote_for(
        package, travel_date, adults, children, "resident",
        promo_code if residency != "international" else None,
    )
    international = engine_quote_for(
        package, travel_date, adults, children, "international",
        promo_code if residency == "international" else None,
    )

    def total(view):
        # quote_service.view() already reports major units.
        if view and view.get("lines"):
            return int(round(view["totals"]["total"]))
        return None

    kes = total(resident) or flat_kes
    usd = total(international) or flat_usd
    return kes, usd, resident, international


def save_engine_quote(conn, raw_quote, fx_snapshot=None):
    """Write the quoted price into PostgreSQL ``quote``/``quote_line``.

    The booking form prices a trip and the shop window is gone once the
    response is sent, so the quote the customer answered has to be durable:
    ``quote.reference`` is what the booking row points at. It runs inside the
    booking's engine transaction (with the promo redemption) under a savepoint,
    so a quote that cannot be stored logs and leaves the enquiry — and any
    claimed discount — untouched.

    Returns ``save_quote``'s ``{id, reference, …}``, or None when there is
    nothing to store or the store refused.
    """
    if conn is None or not raw_quote:
        return None
    cursor = conn.cursor()
    try:
        cursor.execute("SAVEPOINT quote_store")
        stored = quote_store.save_quote(
            conn,
            raw_quote,
            fx_rate_id=fx_snapshot["id"] if fx_snapshot else None,
            status="CONVERTED",
        )
        cursor.execute("RELEASE SAVEPOINT quote_store")
        return stored
    except Exception as exc:  # a rejected quote, a failed insert, a lost connection
        try:
            cursor.execute("ROLLBACK TO SAVEPOINT quote_store")
        except Exception:
            pass
        app.logger.warning("Booking quote not stored in PostgreSQL: %s", exc)
        return None


# ------------------------------------------------------------- notifications
def notify_recipients():
    raw = os.environ.get("NOTIFY_EMAIL", "")
    return [address.strip() for address in raw.split(",") if address.strip()]


def smtp_settings():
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


def send_supplier_enquiry(to, cc, subject, body):
    """Send one supplier enquiry. Returns (ok, message); never raises.

    The page shows the real reason a send failed, because a rate enquiry that
    quietly did not go out costs a week of the season.
    """
    if not (to or "").strip():
        return False, "That draft has no address on it, so nothing was sent."
    settings = smtp_settings()
    if not settings["user"] or not settings["password"]:
        return False, "SMTP_USER or SMTP_PASSWORD is empty in .env, so nothing was sent."
    if settings["password"].startswith("PASTE-"):
        return False, (
            "SMTP_PASSWORD is still the placeholder in .env, so nothing was sent. "
            "Paste the 16-character Gmail App Password and try again."
        )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = to
    if (cc or "").strip():
        message["Cc"] = cc.strip()
    message["Date"] = formatdate(localtime=True)
    message.set_content(body)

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
    except Exception as exc:  # noqa: BLE001 - the office has to read the reason
        return False, f"Could not send via {settings['host']}:{settings['port']} — {exc}"

    where = to if not (cc or "").strip() else f"{to}, copy {cc.strip()}"
    return True, f"Sent to {where}."


def _money(amount, currency):
    if amount in (None, ""):
        return "On request"
    return f"{currency} {amount:,.0f}"


def _esc(value):
    """HTML-escape anything a customer typed before it goes into an email."""
    return escape(str(value)) if value not in (None, "") else "&mdash;"


def _pretty_date(text):
    """'2026-12-10' -> 'Thursday 10 December 2026'; anything else left alone."""
    try:
        day = datetime.strptime((text or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return (text or "").strip()
    return f"{day:%A} {day.day} {day:%B %Y}"


def _short_date(text):
    """'2026-12-10' -> '10 Dec 2026', for the subject line and headers."""
    try:
        day = datetime.strptime((text or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return (text or "").strip() or "Flexible"
    return f"{day.day} {day:%b %Y}"


def _guest_words(adults, children):
    """'2 adults + 1 child' — every email describes a party the same way."""
    adults = max(int(adults or 0), 0)
    children = max(int(children or 0), 0)
    parts = [f"{adults} adult" + ("" if adults == 1 else "s")]
    if children:
        parts.append(f"{children} child" + ("" if children == 1 else "ren"))
    return " + ".join(parts)


def _kv_text(rows, width=None):
    """Aligned 'Label: value' lines; the column sizes itself to the longest label."""
    width = width or max(len(label) + 1 for label, _ in rows) + 2
    return "\n".join(f"{(label + ':'):<{width}}{value}" for label, value in rows)


_URL = re.compile(r"https?://[^\s<>\"]+")


def _linkify(escaped_html):
    """Make the bare URLs in an already-escaped email body tappable.

    Map pins travel as plain links so the text version stays readable; without
    this they would arrive as a long string nobody can click on a phone.
    """
    return _URL.sub(
        lambda m: f'<a href="{m.group(0)}" style="color:#c0562a;">{m.group(0)}</a>',
        escaped_html,
    )


def _kv_html(rows):
    """The same rows as a quiet two-column table."""
    cells = "".join(
        f'<tr><td style="padding:6px 18px 6px 0;color:#7d8a83;font-size:13px;'
        f'vertical-align:top;white-space:nowrap;">{escape(label)}</td>'
        f'<td style="padding:6px 0;font-size:14px;color:#16211c;line-height:1.5;">'
        f"<strong>{_linkify(escape(str(value)))}</strong></td></tr>"
        for label, value in rows
    )
    return f'<table style="width:100%;border-collapse:collapse;">{cells}</table>'


def _h2(text):
    return (
        '<h2 style="font-size:11px;letter-spacing:1.5px;text-transform:uppercase;'
        f'color:#7d8a83;margin:24px 0 8px;">{escape(text)}</h2>'
    )


def _note_box(body_html):
    return (
        '<div style="margin:22px 0 0;padding:14px 16px;background:#fdf3e9;'
        "border:1px solid #ecd9c4;border-radius:10px;font-size:13px;color:#3d4a43;"
        f'line-height:1.7;">{body_html}</div>'
    )


def _button(url, text, colour="#c0562a"):
    return (
        '<p style="margin:22px 0 0;"><a href="'
        f'{escape(url, quote=True)}" style="background:{colour};color:#ffffff;'
        "text-decoration:none;padding:12px 22px;border-radius:999px;font-size:14px;"
        f'font-weight:bold;display:inline-block;">{escape(text)}</a></p>'
    )


def _email_shell(kicker, headline, subline, body):
    """One card, one header, one footer — so every email looks like the brand."""
    sub = (
        '<p style="margin:6px 0 0;color:rgba(255,255,255,0.78);font-size:13px;">'
        f"{subline}</p>"
        if subline
        else ""
    )
    return f"""\
<div style="font-family:Helvetica,Arial,sans-serif;background:#f4efe6;padding:24px 12px;">
  <div style="max-width:600px;margin:0 auto;background:#ffffff;border:1px solid #e3d9c9;border-radius:14px;overflow:hidden;">
    <div style="background:#1f4634;padding:22px 26px;">
      <p style="margin:0;color:#d9a441;font-size:11px;letter-spacing:2px;text-transform:uppercase;">{kicker}</p>
      <h1 style="margin:8px 0 0;color:#ffffff;font-size:22px;line-height:1.3;font-weight:600;">{headline}</h1>
      {sub}
    </div>
    <div style="padding:24px 26px;">
      {body}
    </div>
    <div style="padding:16px 26px 20px;border-top:1px solid #efe6d8;background:#fdfbf6;">
      <p style="margin:0;font-size:12px;color:#8a968f;line-height:1.7;">
        <strong style="color:#5d6a63;">{BRAND}</strong> &middot; Langata Carnivore, Nairobi, Kenya<br>
        +254 793 847 917 &middot; WhatsApp welcome &middot; calitoshots@gmail.com
      </p>
    </div>
  </div>
</div>"""


def build_booking_email(values, reference, url_root):
    """Return (subject, plain text, html) for a new booking request."""
    service_label = SERVICE_BY_SLUG.get(values["service"], {}).get("label", values["service"])
    guests = _guest_words(values["adults"], values["children"])
    package = PACKAGE_BY_SLUG.get(values.get("package_slug") or "")
    nights = int(package.get("nights") or 0) if package else 0
    trip = values["package_name"] + (
        f" · {nights + 1} days / {nights} nights" if nights else ""
    )
    rates = (
        "International (USD)"
        if values["residency"] == "international"
        else "Kenya resident (KES)"
    )
    totals = []
    if values["total_kes"]:
        totals.append(_money(values["total_kes"], "KES"))
    if values["total_usd"]:
        totals.append(_money(values["total_usd"], "USD"))
    estimate = " ≈ ".join(totals) if totals else "On request"
    deposit_share = int(round(DEPOSIT_RATE * 100))
    admin_url = f"{url_root}admin"
    notes = (values.get("notes") or "").strip()
    # The ticket's fare breakdown is for the team only; the guest's own copy of
    # the request never carries it, which is why it arrives here as a team note.
    ticket = (values.get("team_notes") or "").strip()

    subject = f"New booking {reference} — {values['package_name']}, {guests}"

    trip_rows = [
        ("Reference", reference),
        ("Received", datetime.now().strftime("%d %b %Y, %H:%M")),
        ("Service", service_label),
        ("Trip", trip),
        ("Travel date", _pretty_date(values["travel_date"]) or "Not given yet"),
        ("Travellers", guests),
        ("Rates", rates),
    ]
    if values.get("promo_code"):
        # A returning guest or a friend's reward is not a code they were given,
        # so the office email says what it is for rather than naming RETURN10.
        auto_reason = discounts.reason_for_code(values["promo_code"])
        if auto_reason:
            trip_rows.append(("Discount", discounts.AUTO_LABELS[auto_reason]))
        else:
            trip_rows.append(("Promo code", values["promo_code"]))
    trip_rows += [
        ("Estimate", estimate),
        ("Deposit", f"{deposit_share}% due to confirm"),
        ("Pickup", values.get("pickup_point") or "Not chosen"),
    ]
    if values.get("room_type"):
        trip_rows.append(("Room", values["room_type"]))
    if values.get("cabin"):
        trip_rows.append(("Cabin", values["cabin"]))
    customer_rows = [
        ("Name", values["full_name"]),
        ("Email", values["email"]),
        ("Phone", values["phone"]),
        ("Travelling from", values.get("country") or "Not given"),
    ]

    text = "\n".join(
        [
            "NEW BOOKING REQUEST",
            "-" * 52,
            _kv_text(trip_rows),
            "",
            "CUSTOMER",
            _kv_text(customer_rows),
            "",
        ]
        + (["TICKET", ticket, ""] if ticket else [])
        + [
            "NOTES",
            notes or "No special requests.",
            "",
            "WHAT TO DO NOW",
            "1. Confirm lodge and vehicle availability for these dates.",
            "2. Reply to this email — it goes straight to the customer.",
            f"3. Take the {deposit_share}% deposit, then send the itinerary.",
            "",
            f"Team page: {admin_url}",
        ]
    )

    html = _email_shell(
        "New booking request",
        _esc(values["package_name"]),
        f"{_esc(_short_date(values['travel_date']))} &middot; {_esc(guests)} &middot; awaiting deposit",
        f"""
      {_kv_html(trip_rows)}
      {_h2("Customer")}
      {_kv_html(customer_rows)}
      {_h2("Ticket") + f'<p style="margin:0 0 14px;font-size:14px;color:#3d4a43;line-height:1.7;white-space:pre-wrap;">{_esc(ticket)}</p>' if ticket else ""}
      {_h2("Notes")}
      <p style="margin:0;font-size:14px;color:#3d4a43;line-height:1.7;white-space:pre-wrap;">{_esc(notes) if notes else "No special requests."}</p>
      {_note_box(
          "<strong>What to do now:</strong> confirm lodge and vehicle availability, "
          "reply to this email to reach the customer directly, then take the "
          f"{deposit_share}% deposit and send the itinerary."
      )}
      {_button(admin_url, "Open the team page")}
      <p style="margin:16px 0 0;font-size:12px;color:#8a968f;line-height:1.6;">Replying to this email answers {_esc(values['full_name'])} at {_esc(values['email'])}.</p>
        """,
    )
    return subject, text, html


def balance_after_deposit(booking, deposit_kes):
    """What's still owed, in the customer's quoted currency."""
    deposit_kes = deposit_kes or 0
    extras_usd = extras_amounts(booking)[3]
    if booking["residency"] == "international" and booking["total_usd"]:
        snap = booked_fx(booking)
        rate = snap["rate"] if snap else Decimal(str(USD_KES_RATE))
        remaining = (
            Decimal(booking["total_usd"] + extras_usd) - Decimal(deposit_kes) / rate
        )
        return f"USD {max(remaining, 0):,.0f}"
    total_kes = payable_total_kes(booking)
    if total_kes:
        return f"KES {max(total_kes - deposit_kes, 0):,.0f}"
    return "To be quoted"


def send_deposit_email(reference, amount, receipt, phone, purpose="deposit"):
    """Tell the team money has arrived. Never raises."""
    label = "Deposit" if purpose == "deposit" else "Balance"
    recipients = notify_recipients()
    if not recipients:
        app.logger.info(
            "Deposit for %s received, no email sent (NOTIFY_EMAIL not set)", reference
        )
        return False

    if smtp_settings()["password"].startswith("PASTE-"):
        app.logger.info(
            "Deposit for %s received, no email sent (Gmail settings incomplete)",
            reference,
        )
        return False

    booking = site_bookings.find(get_db(), reference)
    if booking is None:
        return False

    try:
        base = request.url_root
    except RuntimeError:
        base = "http://localhost:3000/"
    admin_url = f"{base}admin"

    guests = _guest_words(booking["adults"], booking["children"])
    paid_amount = f"KES {amount:,.0f}"
    balance = balance_after_deposit(booking, amount)
    still_owed = (balance or "—") if purpose == "deposit" else "Nothing — paid in full"
    total_kes = payable_total_kes(booking)
    trip_total = _money(total_kes, "KES") if total_kes else "On request"
    if booking["residency"] == "international" and booking["total_usd"]:
        total_usd = booking["total_usd"] + extras_amounts(booking)[3]
        trip_total = f"{trip_total} (≈ {_money(total_usd, 'USD')})"
    receipt_display = receipt or "Not returned yet — check the M-Pesa statement"
    due_text = balance_due_phrase(booking)

    subject = f"{label} paid {paid_amount} — {booking['full_name']} · {reference}"

    rows = [
        ("Reference", reference),
        ("Received", datetime.now().strftime("%d %b %Y, %H:%M")),
        ("Package", booking["package_name"]),
        ("Travel date", _pretty_date(booking["travel_date"]) or "Flexible"),
        ("Travellers", guests),
        ("Trip total", trip_total),
        (f"{label} received", paid_amount),
        ("Payment receipt", receipt_display),
        ("Paid from", phone or "—"),
        ("Still owed", still_owed),
        ("Customer", booking["full_name"]),
        ("Email", booking["email"]),
        ("Phone", booking["phone"]),
    ]

    text = "\n".join(
        [
            f"{label.upper()} PAID — {paid_amount}",
            "-" * 52,
            _kv_text(rows),
            "",
            (
                f"Balance due {due_text}."
                if purpose == "deposit"
                else "Nothing further to collect — the trip is paid in full."
            ),
            f"Team page: {admin_url}",
        ]
    )

    next_line = (
        f"<strong>Still to collect:</strong> {_esc(still_owed)}, due {_esc(due_text)}."
        if purpose == "deposit"
        else "<strong>Paid in full:</strong> nothing further to collect."
    )
    html = _email_shell(
        f"{label} received",
        _esc(paid_amount),
        f"{_esc(booking['package_name'])} &middot; {_esc(booking['full_name'])} &middot; {_esc(reference)}",
        f"""
      {_kv_html(rows)}
      {_note_box(next_line)}
      {_button(admin_url, "Open the team page")}
      <p style="margin:16px 0 0;font-size:12px;color:#8a968f;line-height:1.6;">Replying to this email answers {_esc(booking['full_name'])} at {_esc(booking['email'])}.</p>
        """,
    )

    settings = smtp_settings()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Reply-To"] = f"{booking['full_name']} <{booking['email']}>"
    message["Date"] = formatdate(localtime=True)
    message["X-Booking-Reference"] = reference
    message["X-Event"] = "deposit_paid" if purpose == "deposit" else "balance_paid"
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001
        app.logger.error(
            "Deposit %s: email to %s failed — %s", reference, recipients, exc
        )
        return False

    app.logger.info("Deposit for %s emailed to %s", reference, ", ".join(recipients))
    return True


def _travel_day(booking):
    """The trip's start date, or None when it is flexible or unreadable."""
    raw = booking.get("travel_date")
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def balance_due_now(booking):
    """True when the trip is inside the 30-day window, so the balance is due now."""
    travel = _travel_day(booking)
    if travel is None:
        return False
    return travel - timedelta(days=30) <= date.today()


def balance_due_date(booking):
    """The day the balance falls due: 30 days before travel, when known.

    A trip already inside that window owes the balance straight away, so this
    returns None: there is no future day to wait for, and printing a past one
    only confuses the guest.
    """
    travel = _travel_day(booking)
    if travel is None:
        return None
    due = travel - timedelta(days=30)
    return due if due > date.today() else None


def balance_due_phrase(booking):
    """ 'now', 'by 10 November 2026' or '30 days before travel', for any copy."""
    if balance_due_now(booking):
        return "now"
    due = balance_due_date(booking)
    return f"by {due.day} {due:%B %Y}" if due else "30 days before travel"


def send_customer_receipt(
    reference, amount, receipt, phone, purpose="deposit", notes=None
):
    """Email the customer their own proof of payment. Never raises.

    ``notes``, when given, collects the reason a receipt did not go out: the
    retry job writes that onto the payment so the dashboard can say why a
    receipt is still waiting.
    """
    label = "Deposit" if purpose == "deposit" else "Balance"
    booking = site_bookings.find(get_db(), reference)
    if booking is None:
        if notes is not None:
            notes.append("the booking could not be found")
        return False
    if not booking["email"]:
        if notes is not None:
            notes.append("the booking has no email address")
        return False

    settings = smtp_settings()
    if settings["password"].startswith("PASTE-"):
        app.logger.info(
            "Receipt %s not emailed: Gmail settings in .env are still incomplete",
            reference,
        )
        if notes is not None:
            notes.append("the Gmail app password in .env is still a placeholder")
        return False

    try:
        base = request.url_root.rstrip("/")
    except RuntimeError:
        base = "http://localhost:3000"

    first_name = (booking["full_name"] or "there").split(" ")[0]
    paid_amount = f"KES {amount:,.0f}"
    balance = balance_after_deposit(booking, amount)
    due_now = balance_due_now(booking)
    due = balance_due_date(booking)
    due_text = f" by {due.day} {due:%B %Y}" if due else " before you travel"
    guests = _guest_words(booking["adults"], booking["children"])
    travel_display = _pretty_date(booking["travel_date"]) or "To be confirmed"
    receipt_display = receipt or "Pending — we'll confirm your M-Pesa code shortly"
    total_kes = payable_total_kes(booking)
    trip_total = _money(total_kes, "KES") if total_kes else "On request"
    if booking["residency"] == "international" and booking["total_usd"]:
        trip_total = _money(booking["total_usd"] + extras_amounts(booking)[3], "USD")

    if purpose == "deposit":
        if due_now:
            remaining = f"{balance or '—'} — due now"
            next_step = (
                f"The balance of {balance or 'the remaining amount'} is due now. "
                "Your trip is close, so you can settle it any time by M-Pesa before "
                "you travel."
            )
        else:
            remaining = f"{balance or '—'}{due_text}"
            next_step = (
                f"The balance of {balance or 'the remaining amount'} is due{due_text}. "
                "We'll remind you a few days before."
            )
        lead = (
            f"We've received your {paid_amount} deposit for {booking['package_name']}. "
            "Your places are held while we confirm the lodge and vehicle."
        )
    else:
        remaining = "Paid in full"
        lead = (
            f"We've received your {paid_amount} balance for {booking['package_name']}. "
            "Your trip is now paid in full."
        )
        next_step = "Look out for your travel pack and driver details before you fly."

    subject = f"Your {label.lower()} receipt — {paid_amount} · {reference}"

    rows = [
        ("Payment receipt", receipt_display),
        ("Amount paid", paid_amount),
        ("Paid on", datetime.now().strftime("%d %B %Y")),
        ("Paid from", phone or "—"),
        ("Trip total", trip_total),
        ("Balance remaining", remaining),
        ("Booking reference", reference),
        ("Package", booking["package_name"]),
        ("Travel date", travel_display),
        ("Travellers", guests),
    ]

    booking_url = f"{base}/booking/{reference}"

    text = "\n".join(
        [
            f"Jambo {first_name},",
            "",
            lead,
            "This email is your receipt — please keep it.",
            "",
            "YOUR RECEIPT",
            "-" * 52,
            _kv_text(rows, 20),
            "",
            "WHAT HAPPENS NEXT",
            next_step,
            "Need anything changed? Just reply to this email.",
            "",
            f"Your booking: {booking_url}",
            "",
            f"Asante sana,\nThe {BRAND} team\n+254 793 847 917 · WhatsApp welcome",
            "",
            "Paying by M-Pesa is safest through the prompt we send to your phone. "
            "We never ask you to send money to a personal number.",
        ]
    )

    html = _email_shell(
        f"{BRAND} Kenya &middot; {label.lower()} receipt",
        _esc(paid_amount),
        f"{_esc(booking['package_name'])} &middot; {_esc(reference)}",
        f"""
      <p style="margin:0 0 18px;font-size:15px;color:#16211c;line-height:1.7;">Jambo {_esc(first_name)},<br>{_esc(lead)}</p>
      {_kv_html(rows)}
      {_note_box(f"<strong>What happens next:</strong> {_esc(next_step)} Reply to this email for anything at all.")}
      {_button(booking_url, "View your booking", "#1f4634")}
      <p style="margin:22px 0 0;font-size:14px;color:#16211c;line-height:1.7;">Asante sana,<br><strong>The {BRAND} team</strong><br>
      <span style="font-size:12px;color:#7d8a83;">+254 793 847 917 &middot; WhatsApp welcome</span></p>
      <p style="margin:18px 0 0;font-size:11px;color:#8a968f;line-height:1.6;">Paying by M-Pesa is safest through the prompt we send to your phone. We never ask you to send money to a personal number.</p>
        """,
    )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = booking["email"]
    reply_to = (notify_recipients() or [settings["sender"]])[0]
    message["Reply-To"] = reply_to
    message["Date"] = formatdate(localtime=True)
    message["X-Booking-Reference"] = reference
    message["X-Event"] = "deposit_receipt" if purpose == "deposit" else "balance_receipt"
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001
        app.logger.error(
            "Receipt %s: email to %s failed — %s", reference, booking["email"], exc
        )
        if notes is not None:
            notes.append(str(exc)[:200])
        return False

    app.logger.info("Receipt for %s emailed to %s", reference, booking["email"])
    return True


def send_extras_email(booking, chosen, note):
    """Tell the team which optional services a guest asked for. Never raises."""
    reference = booking["reference"]
    recipients = notify_recipients()
    if not recipients:
        app.logger.info(
            "Extras for %s saved, no email sent (NOTIFY_EMAIL not set)", reference
        )
        return False

    settings = smtp_settings()
    if settings["password"].startswith("PASTE-"):
        app.logger.info(
            "Extras for %s saved, no email sent (Gmail settings incomplete)", reference
        )
        return False

    picked = [EXTRAS_BY_SLUG[slug] for slug in chosen] or ["Nothing ticked"]
    try:
        base = request.url_root
    except RuntimeError:
        base = "http://localhost:3000/"

    # The team should not have to open the site to see the money: every ticked
    # service is listed with the per-day price the guest saw, in both currencies,
    # plus one line for the day rate of the whole selection.
    day_kes = 0
    day_usd = 0
    priced_rows = []
    for slug in chosen:
        price = EXTRA_PRICES.get(slug) or {}
        day_kes += price.get("kes") or 0
        day_usd += price.get("usd") or 0
        priced_rows.append(
            (
                EXTRAS_BY_SLUG[slug],
                f"{_money(price.get('kes'), 'KES')} · "
                f"{_money(price.get('usd'), 'USD')} per day",
            )
        )
    residency = (booking.get("residency") or "").strip().lower()

    if chosen:
        subline = (
            f"{_esc(booking['package_name'])} &middot; {_esc(reference)}"
            " &middot; priced per day"
        )
        todo_text = (
            "1. Multiply the day rate above by the number of days and confirm it "
            "with the guest."
        )
        todo_html = (
            "<strong>What to do now:</strong> multiply the day rate above by the "
            "number of days, reply to this email to reach the guest, and only add "
            "it to the invoice once they approve the price."
        )
    else:
        subline = (
            f"{_esc(booking['package_name'])} &middot; {_esc(reference)}"
            " &middot; nothing ticked"
        )
        todo_text = "1. Read the note below and answer the guest's question."
        todo_html = (
            "<strong>What to do now:</strong> read the note below, answer the "
            "guest, and only add anything to the invoice once they approve the price."
        )

    rows = [
        ("Reference", reference),
        ("Guest", booking["full_name"]),
        ("Phone", booking["phone"]),
        ("Email", booking["email"]),
        ("Trip", booking["package_name"]),
        ("Travel date", _pretty_date(booking["travel_date"]) or "Flexible"),
        ("Asked for", ", ".join(picked)),
    ]
    if chosen:
        rows += priced_rows
        rows += [
            (
                "Per day, all ticked",
                f"{_money(day_kes, 'KES')} · {_money(day_usd, 'USD')}",
            ),
            (
                "Guest pays in",
                "USD (international visitor)"
                if residency == "international"
                else "KES (Kenya resident)",
            ),
            ("How it is billed", "Per day, whole crew, added to the invoice once approved"),
        ]
    subject = f"Extras requested: {', '.join(picked)} — {booking['full_name']} · {reference}"
    text = "\n".join(
        [
            "OPTIONAL EXTRAS REQUESTED",
            "-" * 52,
            _kv_text(rows),
            "",
            "NOTE FROM THE GUEST",
            note or "No note.",
            "",
            "WHAT TO DO NOW",
            todo_text,
            "2. Reply to this email — it goes straight to the guest.",
            "3. Only add it to the invoice once they approve the price.",
            "",
            f"Team page: {base}admin",
        ]
    )
    html = _email_shell(
        "Optional extras",
        _esc(", ".join(picked)),
        subline,
        f"""
      {_kv_html(rows)}
      {_h2("Note from the guest")}
      <p style="margin:0;font-size:14px;color:#3d4a43;line-height:1.7;white-space:pre-wrap;">{_esc(note) if note else "No note."}</p>
      {_note_box(todo_html)}
      {_button(f"{base}admin", "Open the team page")}
        """,
    )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Reply-To"] = f"{booking['full_name']} <{booking['email']}>"
    message["Date"] = formatdate(localtime=True)
    message["X-Booking-Reference"] = reference
    message["X-Event"] = "extras_request"
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001 - a failed email must not lose the request
        app.logger.error(
            "Extras for %s: email to %s failed — %s",
            reference, ", ".join(recipients), exc,
        )
        return False

    app.logger.info("Extras for %s emailed to %s", reference, ", ".join(recipients))
    return True


def send_test_email():
    """One-off SMTP check: ``python app.py --test-email``.

    Returns (ok, message). Unlike the booking emails this reports the real error,
    so a wrong App Password shows up as Gmail's own "535 ... Username and
    Password not accepted" instead of a booking silently going out unannounced.
    """
    settings = smtp_settings()
    recipients = notify_recipients()
    if not recipients:
        return False, "NOTIFY_EMAIL is empty — set the inbox that should get booking alerts."
    if not settings["user"] or not settings["password"]:
        return False, "SMTP_USER or SMTP_PASSWORD is empty in .env."
    if settings["password"].startswith("PASTE-"):
        return False, (
            "SMTP_PASSWORD is still the placeholder in .env — paste the 16-character "
            "Gmail App Password there, then run this again."
        )

    message = EmailMessage()
    message["Subject"] = "XpressTours — test email"
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Date"] = formatdate(localtime=True)
    message.set_content(
        "This is a test from the XpressTours booking site.\n\n"
        "If you are reading it, booking alerts will reach this inbox.\n"
        f"Sending as: {settings['user'] or settings['sender']}\n"
        f"Server: {settings['host']}:{settings['port']} ({settings['tls']})\n"
    )

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001 - this one is meant to be read by a human
        return False, f"Could not send via {settings['host']}:{settings['port']} — {exc}"

    return True, (
        f"Test email sent from {settings['sender']} to {', '.join(recipients)}. "
        "Check that inbox (and Spam) — you can now make a real booking to confirm."
    )


def send_booking_email(values, reference, url_root):
    """Email the team about a new booking. Never raises — a failed email must not
    lose the booking itself."""
    recipients = notify_recipients()
    if not recipients:
        app.logger.info(
            "Booking %s saved, no email sent (NOTIFY_EMAIL not set)", reference
        )
        return False

    settings = smtp_settings()
    if settings["password"].startswith("PASTE-"):
        app.logger.info(
            "Booking %s saved, no email sent (Gmail settings incomplete)", reference
        )
        return False

    subject, text, html = build_booking_email(values, reference, url_root)

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Reply-To"] = f"{values['full_name']} <{values['email']}>"
    message["Date"] = formatdate(localtime=True)
    message["X-Booking-Reference"] = reference
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001 - never break a booking over an email
        app.logger.error("Booking %s: email to %s failed — %s", reference, recipients, exc)
        return False

    app.logger.info("Booking %s emailed to %s", reference, ", ".join(recipients))
    return True


def build_customer_acknowledgement(
    values, reference, url_root, deposit_kes=None, share_code="", friend_credits=0,
    map_url="",
):
    """Return (subject, plain text, html) — "we've got it, here's what next"."""
    guests = _guest_words(values["adults"], values["children"])
    package = PACKAGE_BY_SLUG.get(values.get("package_slug") or "")
    nights = int(package.get("nights") or 0) if package else 0
    trip = values["package_name"] + (
        f" · {nights + 1} days / {nights} nights" if nights else ""
    )
    rates = (
        "International (USD)"
        if values["residency"] == "international"
        else "Kenya resident (KES)"
    )
    totals = []
    if values["total_kes"]:
        totals.append(_money(values["total_kes"], "KES"))
    if values["total_usd"]:
        totals.append(_money(values["total_usd"], "USD"))
    estimate = " ≈ ".join(totals) if totals else "On request"
    deposit_share = int(round(DEPOSIT_RATE * 100))
    if deposit_kes:
        deposit_line = f"To hold your places, pay the {deposit_share}% deposit — KES {deposit_kes:,.0f}."
        deposit_note = f"pay the {deposit_share}% deposit of KES {deposit_kes:,.0f}."
    else:
        deposit_line = f"To hold your places, pay the {deposit_share}% deposit."
        deposit_note = f"pay the {deposit_share}% deposit."
    first_name = (values["full_name"] or "there").split(" ")[0]
    base = url_root.rstrip("/")
    pay_url = f"{base}/pay/{reference}"
    notes = (values.get("notes") or "").strip()

    subject = f"We've got your booking request — {reference}"

    # The same offer as the confirmation page: a code to pass on, and how many
    # friend discounts are already waiting. A guest who only reads the email
    # should not miss it.
    friend_lines = []
    if share_code:
        friend_lines = [
            "YOUR 10% FOR A FRIEND",
            "-" * 52,
            f"Your code: {share_code}",
            "When a friend books their first trip and gives this code, you get 10%",
            "off your next trip — applied automatically, nothing to type.",
        ]
        if friend_credits:
            friend_lines.append(
                f"You have {friend_credits} friend discount"
                f"{'s' if friend_credits != 1 else ''} waiting."
            )
        friend_lines.append("")

    friend_box = ""
    if share_code:
        friend_box = _note_box(
            "<strong>Your 10% for a friend:</strong> give a friend the code "
            '<span style="font-family:monospace;font-size:15px;letter-spacing:1px;'
            f'color:#16211c;">{escape(share_code)}</span> — when they book their '
            "first trip with it, you get 10% off your next trip, applied automatically."
            + (
                f"<br>You have <strong>{friend_credits}</strong> friend discount"
                f"{'s' if friend_credits != 1 else ''} waiting."
                if friend_credits
                else ""
            )
        )

    rows = [
        ("Reference", reference),
        ("Trip", trip),
        ("Travel date", _pretty_date(values["travel_date"]) or "To be confirmed"),
        ("Travellers", guests),
        ("Rates", rates),
        ("Estimate", estimate),
        ("Pickup", values.get("pickup_point") or "Not chosen"),
    ]
    # Only a stay has a room; a flight or train booking names its class in the
    # ticket instead, so an empty room adds nothing to the guest's copy.
    if values.get("room_type"):
        rows.append(("Room", values["room_type"]))
    if values.get("cabin"):
        rows.append(("Cabin", values["cabin"]))
    if notes:
        rows.append(("Notes", notes))

    # The pin, not just the name: a guest who has never been to Nairobi airport
    # needs the door they are collected from, on the phone in their hand.
    trip_map = places.trip_maps(values)
    if trip_map["pickup"]:
        rows.append(("Your pickup in Maps", trip_map["pickup"]))
    if trip_map["destination"]:
        rows.append(("Your destination in Maps", trip_map["destination"]))

    # The guest's own live map. It is opened with the booking, so the link is
    # already in this email and nobody has to copy it out later.
    map_lines = []
    if map_url:
        map_lines = [
            "YOUR DRIVER, LIVE ON THE DAY",
            "-" * 52,
            "On the travel day, open this link to see your driver on a map:",
            map_url,
            "It shows how far away the driver is and which way they are coming.",
            "The driver has their own link and confirms when they have picked you up.",
            "",
        ]

    text = "\n".join(
        [
            f"Jambo {first_name},",
            "",
            f"Thanks for your booking request for {values['package_name']} — it's with our team now.",
            "Nothing has been charged yet.",
            "",
            "YOUR REQUEST",
            "-" * 52,
            _kv_text(rows),
            "",
            "WHAT HAPPENS NEXT",
            "1. We check lodge and vehicle availability for your dates.",
            "2. We reply as soon as availability is confirmed, with your itinerary and a firm price.",
            f"3. {deposit_line}",
            "",
            f"Pay your deposit: {pay_url}",
            "",
            *map_lines,
            *friend_lines,
            "Want to change a detail? Just reply to this email, or call",
            "+254 793 847 917 (WhatsApp welcome).",
            "",
            f"Asante sana,\nThe {BRAND} team",
            "",
            "Paying by M-Pesa is safest through the prompt we send to your phone. "
            "We never ask you to send money to a personal number.",
        ]
    )

    html = _email_shell(
        "Booking request received",
        _esc(values["package_name"]),
        f"{_esc(_short_date(values['travel_date']))} &middot; {_esc(guests)} &middot; {_esc(reference)}",
        f"""
      <p style="margin:0 0 18px;font-size:15px;color:#16211c;line-height:1.7;">Jambo {_esc(first_name)},<br>
      Thanks for your booking request — it's with our team now. <strong>Nothing has been charged yet.</strong></p>
      {_kv_html(rows)}
      {_note_box(
          "<strong>What happens next:</strong> we check lodge and vehicle availability, "
          "then reply as soon as availability is confirmed, with your itinerary and a firm price. "
          f"To hold your places, {_esc(deposit_note)}"
      )}
      {_button(pay_url, "Pay your deposit")}
      {_note_box(
          "<strong>On the travel day:</strong> open your live map to see your driver "
          "and how far away they are. The driver has their own link and confirms "
          "when they have picked you up."
      ) if map_url else ""}
      {_button(map_url, "Open your live map") if map_url else ""}
      {friend_box}
      <p style="margin:18px 0 0;font-size:13px;color:#3d4a43;line-height:1.7;">Want to change a detail? Reply to this email or call
      <strong>+254 793 847 917</strong> — WhatsApp welcome.</p>
      <p style="margin:20px 0 0;font-size:14px;color:#16211c;line-height:1.7;">Asante sana,<br><strong>The {BRAND} team</strong></p>
      <p style="margin:18px 0 0;font-size:11px;color:#8a968f;line-height:1.6;">Paying by M-Pesa is safest through the prompt we send to your phone. We never ask you to send money to a personal number.</p>
        """,
    )
    return subject, text, html


def send_customer_acknowledgement(values, reference, url_root, map_url=""):
    """Thank the customer for the enquiry. Never raises — the booking stands."""
    if not (values.get("email") or "").strip():
        return False

    settings = smtp_settings()
    if settings["password"].startswith("PASTE-"):
        app.logger.info(
            "Booking %s: guest acknowledgement skipped (Gmail settings incomplete)",
            reference,
        )
        return False

    deposit_kes = None
    try:
        booking = site_bookings.find(get_db(), reference)
        if booking is not None:
            deposit_kes = deposit_due(booking)
    except Exception as exc:  # noqa: BLE001 - the amount is nice to have, not vital
        app.logger.warning("Booking %s: could not read deposit for the email — %s", reference, exc)

    # The friend code is made here if the guest has none yet, because the
    # booking's own bookkeeping only runs after this email has gone out.
    share_code = ""
    friend_credits = 0
    try:
        conn = standalone_db()
        try:
            share_code = discounts.share_code(conn, values["email"])
            friend_credits = discounts.credits(conn, values["email"])
            if values.get("promo_code") == discounts.AUTO_CODES["referral"]:
                # This booking is the one spending a friend discount.
                friend_credits = max(friend_credits - 1, 0)
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - a missing code is not worth a lost email
        app.logger.warning(
            "Booking %s: could not read the friend code for the email — %s",
            reference,
            exc,
        )

    subject, text, html = build_customer_acknowledgement(
        values, reference, url_root, deposit_kes, share_code, friend_credits,
        map_url=map_url,
    )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = values["email"]
    message["Reply-To"] = (notify_recipients() or [settings["sender"]])[0]
    message["Date"] = formatdate(localtime=True)
    message["X-Booking-Reference"] = reference
    message["X-Event"] = "booking_acknowledgement"
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001 - never break a booking over an email
        app.logger.error(
            "Booking %s: acknowledgement to %s failed — %s",
            reference,
            values["email"],
            exc,
        )
        return False

    app.logger.info("Booking %s acknowledged to %s", reference, values["email"])
    return True


# -------------------------------------------------------------------- m-pesa
def mpesa_config():
    return {
        "env": os.environ.get("MPESA_ENV", "sandbox").strip().lower(),
        "key": os.environ.get("MPESA_CONSUMER_KEY", "").strip(),
        "secret": os.environ.get("MPESA_CONSUMER_SECRET", "").strip(),
        "shortcode": os.environ.get("MPESA_SHORTCODE", "").strip(),
        "passkey": os.environ.get("MPESA_PASSKEY", "").strip(),
        "callback": os.environ.get("MPESA_CALLBACK_URL", "").strip(),
        "txn_type": os.environ.get(
            "MPESA_TRANSACTION_TYPE", "CustomerPayBillOnline"
        ).strip(),
    }


def mpesa_ready():
    """True only when real Daraja credentials are configured."""
    config = mpesa_config()
    return all(
        [config["key"], config["secret"], config["shortcode"], config["passkey"]]
    )


def mpesa_base_url():
    if mpesa_config()["env"] == "production":
        return "https://api.safaricom.co.ke"
    return "https://sandbox.safaricom.co.ke"


# ------------------------------------------------------------- card payments
# Paystack runs a hosted checkout for cards (Visa, Mastercard, Amex) and settles
# in shillings to a Kenyan business. Every guest can use it — international
# visitors have no Safaricom line, and a Kenyan may be paying from a company
# card — so the card option is never hidden. We never touch card details: the
# guest types them on Paystack's page, and we only ever see a reference and the
# result.
PAYSTACK_SECRET_KEY = os.environ.get("PAYSTACK_SECRET_KEY", "").strip()
PAYSTACK_API = "https://api.paystack.co"


def paystack_ready():
    """True only when a real Paystack secret key is configured."""
    return bool(PAYSTACK_SECRET_KEY) and not PAYSTACK_SECRET_KEY.startswith("PASTE-")


def public_url(path):
    """An absolute URL for a provider to call us back on.

    SITE_URL wins when set (it is the public https address); otherwise the
    current request's root is the best guess we have.
    """
    base = (os.environ.get("SITE_URL") or "").strip()
    if not base:
        try:
            base = request.url_root
        except RuntimeError:
            base = "http://localhost:3000/"
    return f"{base.rstrip('/')}{path}"


def _paystack_request(path, payload=None):
    """One call to Paystack. Raises RuntimeError carrying their own message."""
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{PAYSTACK_API}{path}",
        data=body,
        headers={
            "Authorization": f"Bearer {PAYSTACK_SECRET_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            # Paystack sits behind Cloudflare, which answers Python's default
            # User-Agent ("Python-urllib/3.12") with 403 "error code: 1010"
            # before it ever looks at the key. Naming ourselves gets through.
            "User-Agent": "XpressTours-Booking/1.0",
        },
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise RuntimeError(f"Paystack {exc.code}: {detail}") from exc


def start_card_payment(booking, amount, purpose, callback_url):
    """Open a Paystack checkout for one payment. Returns (ok, url or error)."""
    reference = booking["reference"]
    provider_ref = f"{reference}-{purpose[:1].upper()}-{secrets.token_hex(4).upper()}"
    try:
        result = _paystack_request(
            "/transaction/initialize",
            {
                "email": booking["email"],
                "amount": int(round(float(amount) * 100)),  # Paystack counts cents
                "currency": "KES",
                "reference": provider_ref,
                "callback_url": callback_url,
                "metadata": {
                    "booking": reference,
                    "purpose": purpose,
                    "guest": booking["full_name"],
                },
            },
        )
    except Exception as exc:  # noqa: BLE001 - never lose the guest on a provider fault
        app.logger.error("Paystack init failed for %s: %s", reference, exc)
        return False, "We couldn't open the card page just now. Please try again, or pay by M-Pesa."

    data = result.get("data") or {}
    url = data.get("authorization_url")
    if not result.get("status") or not url:
        app.logger.error("Paystack init refused %s: %s", reference, result)
        return False, "The card page didn't open. Please try again in a moment."

    now = datetime.now().isoformat(timespec="seconds")
    snap = booked_fx(booking)
    db = get_db()
    db.execute(
        """
        INSERT INTO site_payment (booking_id, reference, checkout_request_id,
            merchant_request_id, phone, amount, status, mode, purpose,
            fx_rate_id, fx_rate, created_at, updated_at)
        VALUES ((SELECT id FROM booking WHERE reference = ?), ?,?,?,?,?,'pending',?,?,?,?,?,?)
        """,
        (
            reference,
            reference,
            provider_ref,
            "PAYSTACK",
            "",
            int(amount),
            "card",
            purpose,
            snap["id"] if snap else None,
            str(snap["rate"]) if snap else None,
            now,
            now,
        ),
    )
    db.commit()
    return True, url


def settle_card_payment(provider_ref):
    """Ask Paystack what really happened, then book the money if it went through.

    We always re-verify with Paystack rather than trusting the browser's return
    URL or a webhook body: the redirect can be replayed and a webhook can be
    forged unless the signature check upstream already passed. Verifying here
    means the worst a forged call can do is make us ask Paystack a question.
    """
    if not provider_ref:
        return None
    db = get_db()
    attempt = db.execute(
        "SELECT * FROM site_payment WHERE checkout_request_id = ? ORDER BY id DESC LIMIT 1",
        (provider_ref,),
    ).fetchone()
    if attempt is None:
        return None
    if attempt["status"] == "paid":
        return attempt

    try:
        result = _paystack_request(f"/transaction/verify/{provider_ref}")
    except Exception as exc:  # noqa: BLE001
        app.logger.error("Paystack verify failed for %s: %s", provider_ref, exc)
        return attempt

    data = result.get("data") or {}
    state = (data.get("status") or "").lower()
    if result.get("status") and state == "success":
        amount_minor = data.get("amount")
        receipt = str(data.get("reference") or provider_ref)
        mark_paid(
            attempt["reference"],
            attempt["id"],
            receipt,
            paid_amount=(amount_minor / 100) if amount_minor is not None else None,
        )
    elif state in ("failed", "reversed"):
        db.execute(
            "UPDATE site_payment SET status = 'failed', result_code = ?, result_desc = ?, "
            "updated_at = ? WHERE id = ?",
            (state, data.get("gateway_response") or state,
             datetime.now().isoformat(timespec="seconds"), attempt["id"]),
        )
        db.commit()
    return attempt


# The one phone rule, shared with customer linking so app_user and M-Pesa agree.
normalise_phone = customers.normalise_phone


def valid_mpesa_phone(phone):
    return bool(re.fullmatch(r"254(7|1)\d{8}", phone or ""))


def _http_json(url, payload=None, headers=None):
    body = json.dumps(payload).encode() if payload is not None else None
    request_obj = urllib.request.Request(url, data=body, headers=headers or {})
    with urllib.request.urlopen(request_obj, timeout=30) as response:
        return json.loads(response.read().decode())


def mpesa_token():
    config = mpesa_config()
    credentials = base64.b64encode(
        f"{config['key']}:{config['secret']}".encode()
    ).decode()
    data = _http_json(
        f"{mpesa_base_url()}/oauth/v1/generate?grant_type=client_credentials",
        headers={"Authorization": f"Basic {credentials}"},
    )
    return data["access_token"]


def mpesa_stk_push(phone, amount, reference, description, callback_url):
    """Ask Safaricom to send the payment prompt to the customer's phone."""
    config = mpesa_config()
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{config['shortcode']}{config['passkey']}{timestamp}".encode()
    ).decode()
    payload = {
        "BusinessShortCode": config["shortcode"],
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": config["txn_type"],
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": config["shortcode"],
        "PhoneNumber": phone,
        "CallBackURL": callback_url,
        "AccountReference": reference[:12],
        "TransactionDesc": description[:60],
    }
    token = mpesa_token()
    return _http_json(
        f"{mpesa_base_url()}/mpesa/stkpush/v1/processrequest",
        payload=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )


def mpesa_query(checkout_request_id):
    config = mpesa_config()
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{config['shortcode']}{config['passkey']}{timestamp}".encode()
    ).decode()
    payload = {
        "BusinessShortCode": config["shortcode"],
        "Password": password,
        "Timestamp": timestamp,
        "CheckoutRequestID": checkout_request_id,
    }
    token = mpesa_token()
    return _http_json(
        f"{mpesa_base_url()}/mpesa/stkpushquery/v1/query",
        payload=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )


def booked_fx(booking):
    """The USD→KES rate this booking is paid at, snapshotted once.

    A USD quote is collected over M-Pesa in shillings, and the rate is fixed the
    first time it is needed, so the deposit quoted at booking is still the
    deposit charged when the customer pays. The row is re-read here because a
    booking object can predate its own snapshot within one request.

    Returns None for a shilling-priced booking. If the pricing database (and so
    the CBK row) cannot be reached, the configured ``USD_KES_RATE`` is used and
    recorded with source ``ENV``, so the booking still states which rate it used.
    """
    if booking["residency"] != "international" or not booking["total_usd"]:
        return None

    stored = site_bookings.find(get_db(), booking["reference"])
    if stored and stored["fx_rate"]:
        return {
            "id": stored["fx_rate_id"],
            "rate": Decimal(stored["fx_rate"]),
            "source": stored["fx_rate_source"],
            "fetched_at": stored["fx_rate_fetched_at"],
        }

    try:
        snap = fx.current_rate()
    except fx.FxRateUnavailable as exc:
        app.logger.warning("No CBK rate for %s: %s", booking["reference"], exc)
        snap = {
            "id": None,
            "rate": Decimal(str(USD_KES_RATE)),
            "source": "ENV",
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    db = get_db()
    site_bookings.update(
        db,
        booking["reference"],
        fx_rate_id=snap["id"],
        fx_rate=str(snap["rate"]),
        fx_rate_source=snap["source"],
        fx_rate_fetched_at=snap["fetched_at"],
    )
    db.commit()
    return snap


def deposit_usd(booking):
    """The deposit in the quote's own currency (USD), for a USD quote."""
    if not booking["total_usd"]:
        return None
    extras_usd = extras_amounts(booking)[3]
    return int(round((booking["total_usd"] + extras_usd) * DEPOSIT_RATE))


def payable_total_kes(booking):
    """The trip total in shillings, as it will actually be collected.

    For a KES quote that is the quoted KES total. For a USD quote it is that
    total converted at the booking's snapshotted rate — not the resident price
    the marketing pages show beside it. Extras the guest has asked for are
    included, so the invoice, the deposit and the balance always agree.
    """
    extras_kes, extras_usd = extras_amounts(booking)[2:]
    if booking["residency"] == "international" and booking["total_usd"]:
        snap = booked_fx(booking)
        if snap is None:
            return None
        return fx.shillings(
            booking["total_usd"] + extras_usd, snap["rate"], round_to=10
        )
    if not booking["total_kes"]:
        return None
    return int(booking["total_kes"]) + extras_kes


def deposit_due(booking):
    """30% of the trip total, extras included, in whole shillings (10-KES steps)."""
    extras_kes = extras_amounts(booking)[2]
    if booking["residency"] == "international" and booking["total_usd"]:
        snap = booked_fx(booking)
        if snap is None:
            return None
        return max(fx.shillings(deposit_usd(booking), snap["rate"], round_to=10), 10)
    if booking["total_kes"]:
        total = int(booking["total_kes"]) + extras_kes
        return max(int(round(total * DEPOSIT_RATE / 10.0) * 10), 1)
    return None


# One rule for tidy addresses, shared with the team accounts in team.py.
EMAIL_RE = team.EMAIL_RE
tidy_email = team.tidy_email
PHONE_RE = re.compile(r"^[0-9+()\-\s]{7,20}$")


def clean(form):
    return {k: (form.get(k) or "").strip() for k in form.keys()}


def ticket_note(service, origin, ticket, cabin=""):
    """The desk's line, plus the cabin when the guest asked for one.

    Economy is the only cabin we hold a fare for, so a business or first request
    is recorded as asked and quoted by the airline for those dates rather than
    our guess at a number.
    """
    note = _ticket_note(service, origin, ticket)
    if not note or service != "flight" or not cabin:
        return note
    if cabin == "Economy":
        return f"{note} Cabin: economy."
    return (
        f"{note} Cabin: {cabin.lower()} asked for — we hold no {cabin.lower()} "
        "fare, so the airline quotes it for these dates and we send the guest "
        "that fare for approval before anything is booked."
    )


def _ticket_note(service, origin, ticket):
    """One plain line for the desk: the airport, the carrier, the fare, our fee.

    The guest sees the same numbers in the panel before sending, so the desk
    reads back exactly what was chosen rather than a description of it.
    """
    spot = ticket_desk.place(origin)
    if spot is None:
        return ""

    if service == "sgr":
        train = ticket_desk.sgr_for(origin)
        row = ticket_desk.sgr_ticket(ticket) if ticket else None
        if row:
            return (
                f"Ticket request — Madaraka Express, {train['direction']}. "
                f"{row['name']}: face fare KES {row['face']:,} + our seat fee "
                f"KES {row['fee']:,} = KES {row['total']:,} per person "
                f"(fares checked {ticket_desk.UPDATED}; reconfirmed when we hold the seat)."
            )
        return (
            f"Ticket request — Madaraka Express, {train['direction']}. "
            "Class not chosen yet; our seat fee is KES 300–1,000 a ticket."
        )

    live = ticket_desk.live_ticket(ticket) if (ticket or "").startswith("LIVE|") else None
    if live:
        seats = f", {live['seats']} seat{'' if live['seats'] == '1' else 's'} left" if live["seats"] else ""
        expiry = f", held until {live['expires']}" if live["expires"] else ""
        fee_line = (
            f" + our booking fee KES {live['fee']:,} = KES {live['total']:,} per person"
            if live["fee"]
            else " (our fee is added when we ticket, as the airline quotes in "
            f"{live['currency']})"
        )
        return (
            f"Live flight request — {live['airline']} {live['flight']}, "
            f"{live['origin']} → {live['destination']}, departs {live['dep']}{seats}{expiry}. "
            f"Airline fare {live['currency']} {live['fare']:,.0f}{fee_line}. "
            f"Offer {live['id']}."
        )

    view = ticket_desk.flights_for(origin)
    port = view["gateway"]
    row = ticket_desk.flight_ticket(ticket) if ticket else None
    if row is None:
        return (
            f"Flight request — nearest airport {port['short']} ({port['name']}). "
            "No flight chosen yet."
        )
    hop = f"{ticket_desk.airport(row['from'])['short']} → {ticket_desk.airport(row['to'])['short']}"
    if row["total"] is None:
        return (
            f"Flight request — {row['airline']}, {hop}, one way. Fare confirmed "
            f"with the airline when we ticket; our booking fee is "
            f"KES {row['fee']:,} per person."
        )
    return (
        f"Flight request — {row['airline']}, {hop}, one way. Airline fare "
        f"KES {row['fare']:,} + our booking fee KES {row['fee']:,} = "
        f"KES {row['total']:,} per person (fare checked {ticket_desk.UPDATED}; "
        "reconfirmed before we issue the ticket)."
    )


# A train guest says where they are going, not which airport they start at. The
# coast words below put them on the Mombasa side of the line; everything else
# starts in Nairobi.
COAST_WORDS = (
    "mombasa", "nyali", "bamburi", "shanzu", "mtwapa", "diani", "ukunda",
    "msambweni", "malindi", "watamu", "kilifi", "lamu", "shela", "manda",
    "voi", "taita",
)


def sgr_origin(place):
    """The side of the line a guest is leaving from, read from where they go."""
    text = (place or "").lower()
    if any(word in text for word in COAST_WORDS):
        return "mombasa"
    return "nairobi-cbd"


def sgr_bill(ticket, origin, adults):
    """The train bill: our all-in price per seat in each cabin, and for the party."""
    try:
        party = max(int(adults or 1), 1)
    except (TypeError, ValueError):
        party = 1
    train = ticket_desk.sgr_for(origin)
    rows = [{**row, "party_total": row["total"] * party} for row in train["rows"]]
    chosen = next((row for row in rows if row["name"] == ticket), None)
    return {
        "direction": train["direction"],
        "adults": party,
        "rows": rows,
        "chosen": chosen,
        "total": chosen["party_total"] if chosen else None,
        "checked": train["checked"],
    }


def ticket_panel(values):
    """What the booking form's flight/train panel should show for these values.

    With a route and a date in hand, and a feed configured, the airline is asked
    for live offers at the moment the guest asks — not when the page was built.
    """
    service = values.get("service") or "package"
    origin = values.get("origin") or ""
    panel = {"service": service, "origin": origin, "flights": None, "train": None,
             "bill": None, "updated": ticket_desk.UPDATED, "live": None,
             "live_error": "", "live_ready": flight_feed.configured(),
             "destinations": [],
             "destination": (values.get("destination") or "").upper()}
    if service == "sgr":
        # The train asks where the guest is going, so the direction, the cabins
        # and the bill all come from that one answer.
        origin = origin or sgr_origin(values.get("place"))
        panel["origin"] = origin
        panel["train"] = ticket_desk.sgr_for(origin)
        panel["bill"] = sgr_bill(values.get("ticket"), origin, values.get("adults"))
        return panel
    if service != "flight" or not origin:
        return panel

    view = ticket_desk.flights_for(origin)
    panel["flights"] = view
    if view is None:
        return panel
    panel["destinations"] = ticket_desk.destinations_for(
        view["gateway_code"], view["nearest_code"]
    )
    # The guest picked where they are going, so show that route and nothing else.
    # Twenty-one legs they never asked for is not a price list, it is noise.
    destination = panel["destination"]
    if destination:
        chosen = [row for row in view["rows"] if row["to"] == destination]
        if chosen:
            view = {**view, "rows": chosen}
            panel["flights"] = view
    # The fee the unpriced rows have to name, so the guest knows what is added.
    panel["fee"] = ticket_desk.FLIGHT_FEE

    day = (values.get("travel_date") or "")[:10]
    destination = panel["destination"]
    if not (destination and day and flight_feed.configured()):
        return panel
    try:
        adults = int(values.get("adults") or 1)
    except (TypeError, ValueError):
        adults = 1
    try:
        panel["live"] = flight_feed.search(
            view["gateway_code"], destination, day, adults
        )
        panel["live"]["fee"] = ticket_desk.FLIGHT_FEE
    except flight_feed.FeedUnavailable as exc:
        app.logger.warning(
            "Live fares %s -> %s on %s unavailable: %s",
            view["gateway_code"], destination, day, exc,
        )
        panel["live_error"] = (
            "We couldn't pull the airline's live fares just now — "
            "the last prices we checked are below."
        )
    return panel


# The words a property uses for its rooms, and the choice on the form that
# matches each one. A hotel writes "Double room, garden view"; the form offers
# "Double — one big bed", so the guest's pick is carried across and can then be
# changed to single, twin or anything else.
ROOM_WORDS = (
    ("suite", "Suite"),
    ("family", "Family room (2 adults + children)"),
    ("triple", "Triple room"),
    ("twin", "Twin — two beds"),
    ("double", "Double — one big bed"),
    ("single", "Single room"),
)


def room_type_for(name: str) -> str:
    """The form's room choice that matches the room a property named."""
    text = (name or "").lower()
    for word, label in ROOM_WORDS:
        if word in text:
            return label
    return ""


def validate(data):
    """Return (values, errors)."""
    errors = {}

    full_name = data.get("full_name", "")
    if len(full_name) < 3:
        errors["full_name"] = "Please tell us your full name."

    email = tidy_email(data.get("email", ""))
    if not EMAIL_RE.match(email) or ".." in email:
        errors["email"] = (
            "Please check the email address — it needs an @ and a dot in the "
            "domain, like wanjiru@example.co.ke."
        )

    phone = data.get("phone", "")
    if not PHONE_RE.match(phone) or len(re.sub(r"\D", "", phone)) < 7:
        errors["phone"] = "Please add a phone or WhatsApp number we can reach you on."

    service = data.get("service", "package")
    if service not in SERVICE_BY_SLUG:
        errors["service"] = "Choose what you'd like us to book."

    residency = data.get("residency", "resident")
    if residency not in ("resident", "international"):
        residency = "resident"

    # A flight or train request starts with where the guest is: that decides the
    # airport, and it is the one question they cannot answer from our pages.
    origin = (data.get("origin") or "").strip()
    going_to = " ".join(str(data.get("place") or "").split())[:120]
    if service == "sgr":
        # Where the guest is going decides which way the train runs, so the
        # starting town is not a question on a train request.
        origin = sgr_origin(going_to)
        if not going_to:
            errors["place"] = "Tell us where you're going, so we price the right train."
    elif service == "flight":
        if origin not in ticket_desk.PLACE_BY_SLUG:
            errors["origin"] = (
                "Tell us where you're travelling from so we can name the nearest airport."
            )
            origin = ""
    else:
        origin = ""

    # The seat they picked. A code we do not recognise is dropped rather than
    # guessed at; the desk still gets the airport from the line above.
    destination = (data.get("destination") or "").strip().upper()
    if service != "flight":
        destination = ""

    ticket = (data.get("ticket") or "").strip()
    if service == "flight" and ticket.startswith("LIVE|"):
        if ticket_desk.live_ticket(ticket) is None:
            errors["ticket"] = "That live fare could not be read — search again."
            ticket = ""
    elif service == "flight" and ticket and ticket_desk.flight_ticket(ticket) is None:
        errors["ticket"] = "Choose one of the listed flights, or leave it and we'll advise."
        ticket = ""
    if service == "sgr" and ticket and ticket_desk.sgr_ticket(ticket) is None:
        errors["ticket"] = "Choose one of the three classes, or leave it and we'll advise."
        ticket = ""
    if service not in ("flight", "sgr"):
        ticket = ""

    # The cabin on a jet. Only economy has a fare we can stand behind, so
    # business or first is stored as asked and quoted by the airline; a cabin we
    # don't sell is dropped rather than guessed at.
    cabin = (data.get("cabin") or "").strip()
    if service != "flight" or cabin not in CABIN_NAMES:
        cabin = ""

    package = None
    if service == "package":
        package = PACKAGE_BY_SLUG.get(data.get("package_slug", ""))
        if package is None:
            errors["package_slug"] = "Choose a package, or pick another service above."

    try:
        adults = int(data.get("adults") or 1)
    except ValueError:
        adults = 1
    if adults < 1 or adults > 40:
        errors["adults"] = "Between 1 and 40 travellers, please."

    try:
        children = int(data.get("children") or 0)
    except ValueError:
        children = 0
    if children < 0 or children > 20:
        errors["children"] = "That number of children looks unusual."

    travel_date = data.get("travel_date", "")
    parsed_date = None
    if travel_date:
        try:
            parsed = datetime.strptime(travel_date, "%Y-%m-%d").date()
            parsed_date = parsed
            if parsed < date.today():
                errors["travel_date"] = "Please choose a date in the future."
        except ValueError:
            errors["travel_date"] = "Please use a valid date."
    elif service in ("package", "sgr", "flight"):
        errors["travel_date"] = "We need a travel date to check availability."

    # A closed property cannot be booked for the dates it shuts, even though the
    # season calendar covers them.
    closed = package_closed_on(package, parsed_date) if service == "package" else None
    if closed:
        errors["travel_date"] = (
            f"{package['name']} is closed from {_pretty_date(closed[0])} to "
            f"{_pretty_date(closed[1])}. Please choose a date outside that window."
        )

    pickup_point = data.get("pickup_point", "").strip()
    if service == "sgr":
        # A train seat needs no pickup: the guest is at the terminus.
        pickup_point = ""
    elif pickup_point not in PICKUP_POINTS:
        errors["pickup_point"] = "Choose where we should collect you — 'not sure yet' is fine."
        pickup_point = ""

    # A room belongs to a stay. On a ticket the seat is chosen by class in the
    # flight or train list, so no room is recorded rather than a fake
    # "No preference" being carried into the briefings and the paperwork.
    room_type = data.get("room_type", "").strip()
    if service not in ("package", "custom"):
        room_type = ""
    elif room_type not in ROOM_TYPES:
        room_type = "No preference"

    # Where the guest is going. A stay booked from a hotel card arrives with the
    # property's own area filled in, and the guest can change it.
    place = " ".join(str(data.get("place") or "").split())[:120]

    # How to reach them. Anything unrecognised is left blank rather than guessed,
    # so the desk never reads "WhatsApp" off a form the guest never answered.
    contact_channel = (data.get("contact_channel") or "").strip().lower()
    if contact_channel not in CONTACT_CHANNEL_LABELS:
        contact_channel = ""

    # Promo codes are matched case-insensitively on the server; the engine
    # validates the code properly, this only rejects nonsense early.
    promo_code = (data.get("promo_code") or "").strip().upper()
    if promo_code and (len(promo_code) > 32 or not re.match(r"^[A-Z0-9_-]+$", promo_code)):
        errors["promo_code"] = "That promo code doesn't look right."
        promo_code = ""
    elif promo_code and service != "package":
        errors["promo_code"] = "Promo codes apply to package bookings."
        promo_code = ""

    # A friend's code: their share code, which earns them 10% off their next
    # trip once this booking is in. Only ever a code-shaped string.
    friend_code = (data.get("ref") or "").strip().upper()
    if friend_code and (len(friend_code) > 12 or not re.match(r"^[A-Z0-9]+$", friend_code)):
        errors["ref"] = "That friend's code doesn't look right — check it and try again."
        friend_code = ""

    total_kes, total_usd = quote(package, adults, children)

    values = {
        "service": service,
        "package_slug": package["slug"] if package else "",
        "package_name": package["name"] if package else SERVICE_BY_SLUG[service]["label"],
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "contact_channel": contact_channel,
        "country": data.get("country", ""),
        "pickup_point": pickup_point,
        "room_type": room_type,
        "cabin": cabin,
        "travel_date": travel_date,
        "adults": adults,
        "children": children,
        "residency": residency,
        "total_kes": total_kes,
        "total_usd": total_usd,
        "promo_code": promo_code,
        "ref": friend_code,
        "origin": origin,
        "destination": destination,
        "ticket": ticket,
        "place": place,
        "notes": data.get("notes", ""),
    }
    if place and place.lower() not in values["notes"].lower():
        values["notes"] = (
            f"{values['notes']} · Going to: {place}" if values["notes"] else f"Going to: {place}"
        )

    # The chosen seat goes to the desk, priced, so it reads the airline, the fare
    # and our fee instead of a note saying "flight please". It is a team note,
    # not the guest's: the guest is shown one all-in price and nothing about how
    # it is split.
    values["team_notes"] = ticket_note(service, origin, ticket, cabin)
    return values, errors


# ------------------------------------------------- unpaid booking reminders
def standalone_db():
    """A connection that does not depend on a web request (used by the loop)."""
    return site_db.connect()


def unpaid_bookings(hours=None):
    """Bookings still genuinely waiting on a deposit, with how long they waited."""
    hours = REMINDER_AFTER_HOURS if hours is None else hours
    conn = standalone_db()
    try:
        return site_bookings.due(conn, hours, REMINDER_MAX_AGE_DAYS)
    finally:
        conn.close()


def build_unpaid_email(booking, hours_waiting):
    """(subject, text, html) chasing a deposit that hasn't been paid."""
    deposit = booking["deposit_kes"] or deposit_due(booking)
    deposit_display = f"KES {deposit:,.0f}" if deposit else "To be quoted"
    guests = f"{booking['adults']} adult" + (
        "" if booking["adults"] == 1 else "s"
    )
    if booking["children"]:
        guests += f" + {booking['children']} child" + (
            "" if booking["children"] == 1 else "ren"
        )
    waiting = f"{hours_waiting:.0f} hours"
    admin_url = f"{SITE_URL}/admin"
    booking_url = f"{SITE_URL}/pay/{booking['reference']}"
    whatsapp = f"https://wa.me/{normalise_phone(booking['phone'])}"

    subject = (
        f"Still unpaid after {waiting} — {booking['package_name']} "
        f"({booking['reference']})"
    )

    rows = [
        ("Reference", booking["reference"]),
        ("Package", booking["package_name"]),
        ("Travel date", booking["travel_date"] or "Flexible"),
        ("Travellers", guests),
        ("Deposit due", deposit_display),
        ("Waiting", waiting),
        ("Customer", booking["full_name"]),
        ("Email", booking["email"]),
        ("Phone", booking["phone"]),
    ]

    text = "\n".join(
        [
            "DEPOSIT STILL UNPAID",
            "=" * 44,
            f"This booking has been waiting {waiting} without a deposit.",
            "Dates can be taken by another guest, so a quick nudge is worth it.",
            "",
            *(f"{label + ':':<16}{value}" for label, value in rows),
            "",
            f"Payments page: {booking_url}",
            f"WhatsApp them: {whatsapp}",
            f"Team page:     {admin_url}",
            "",
            "If they've paid but the payment didn't show, check the M-Pesa statement",
            "against the reference before chasing.",
        ]
    )

    table = "".join(
        f'<tr><td style="padding:6px 14px 6px 0;color:#7d8a83;font-size:13px;">{label}</td>'
        f'<td style="padding:6px 0;font-size:14px;color:#16211c;"><strong>{value}</strong></td></tr>'
        for label, value in rows
    )
    html = f"""\
<div style="font-family:Helvetica,Arial,sans-serif;background:#fbf8f1;padding:24px;">
  <div style="max-width:600px;margin:0 auto;background:#ffffff;border:1px solid #e3d9c9;border-radius:12px;overflow:hidden;">
    <div style="background:#b07a1e;padding:20px 24px;">
      <p style="margin:0;color:#fdf1d4;font-size:11px;letter-spacing:2px;text-transform:uppercase;">Deposit still unpaid</p>
      <h1 style="margin:6px 0 0;color:#ffffff;font-size:20px;">{booking['package_name']}</h1>
      <p style="margin:6px 0 0;color:#fdf1d4;font-size:13px;">Waiting {waiting} · {booking['reference']}</p>
    </div>
    <div style="padding:22px 24px;">
      <p style="margin:0 0 16px;font-size:14px;color:#3d4a43;">No deposit yet on this booking. Dates can be taken by another guest, so a quick nudge is worth it.</p>
      <table style="width:100%;border-collapse:collapse;">{table}</table>
      <p style="margin:22px 0 0;">
        <a href="{whatsapp}" style="background:#c0562a;color:#ffffff;text-decoration:none;padding:11px 20px;border-radius:999px;font-size:14px;font-weight:bold;">WhatsApp {booking['full_name'].split(' ')[0]}</a>
      </p>
      <p style="margin:16px 0 0;font-size:12px;color:#8a968f;">Payment page: <a href="{booking_url}" style="color:#8a968f;">{booking_url}</a></p>
      <p style="margin:10px 0 0;font-size:12px;color:#8a968f;">If they have paid but it isn't showing, check the M-Pesa statement before chasing.</p>
    </div>
  </div>
</div>"""
    return subject, text, html


def send_unpaid_reminder(booking, hours_waiting):
    """Email the team about one unpaid booking. Never raises."""
    recipients = notify_recipients()
    if not recipients:
        return False

    settings = smtp_settings()
    if settings["password"].startswith("PASTE-"):
        return False

    subject, text, html = build_unpaid_email(booking, hours_waiting)
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Reply-To"] = f"{booking['full_name']} <{booking['email']}>"
    message["Date"] = formatdate(localtime=True)
    message["X-Booking-Reference"] = booking["reference"]
    message["X-Event"] = "unpaid_reminder"
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001
        app.logger.error(
            "Reminder for %s failed to send — %s", booking["reference"], exc
        )
        return False

    return True


# How far ahead of its end date a contract is emailed about (staff_records.py).
CONTRACT_WARNING_DAYS = staff_records.WARNING_DAYS


# The last day the contract check ran, so a 15-minute loop does not repeat an
# email it has already sent or keep retrying a server that is not answering.
_contract_checked_on = None
_leave_checked_on = None


def _contract_when(days_left: int) -> str:
    """"ended 3 days ago", "ends today", "ends in 12 days" — in plain words."""
    if days_left < 0:
        gone = -days_left
        return f"ended {gone} day{'' if gone == 1 else 's'} ago"
    if days_left == 0:
        return "ends today"
    return f"ends in {days_left} day{'' if days_left == 1 else 's'}"


def build_contract_email(docs):
    """(subject, text, html) telling the office a contract is running out."""
    # A link only when it would actually open: on a machine with no public
    # address yet, SITE_URL is still a localhost guess and a dead link in an
    # email is worse than none.
    at_home = "localhost" in SITE_URL or "127.0.0.1" in SITE_URL
    page_url = "" if at_home else f"{SITE_URL}/admin/staff-records"
    where = (
        f"Agreements page: {page_url}"
        if page_url
        else "Agreements page: open the team area, then Agreements & contracts."
    )
    rows = [
        (
            doc["person_name"],
            doc["title"],
            doc["kind_label"],
            f"{_contract_when(doc['days_left'])} · {doc['ends_on']}",
        )
        for doc in docs
    ]
    count = len(docs)
    # A hotel agreement is chased the same way, so the subject covers both.
    subject = f"{count} contract{'s' if count != 1 else ''} or agreement{'s' if count != 1 else ''} running out"

    text = "\n".join(
        [
            "CONTRACTS RUNNING OUT",
            "=" * 44,
            f"{count} on file need a look, so nobody is left working without a",
            "current contract, and no hotel agreement lapses unnoticed.",
            "",
            *(f"{person} — {title} ({kind})\n    {when}" for person, title, kind, when in rows),
            "",
            where,
            "",
            "Record the renewal there once it is signed, and the warning stops.",
        ]
    )

    table = "".join(
        f'<tr><td style="padding:8px 14px 8px 0;font-size:14px;color:#16211c;">'
        f'<strong>{person}</strong><br><span style="color:#7d8a83;font-size:12px;">{kind}</span></td>'
        f'<td style="padding:8px 0;font-size:14px;color:#16211c;">{title}<br>'
        f'<span style="color:#b07a1e;font-size:12px;">{when}</span></td></tr>'
        for person, title, kind, when in rows
    )
    button = (
        f'<p style="margin:22px 0 0;">'
        f'<a href="{page_url}" style="background:#c0562a;color:#ffffff;text-decoration:none;'
        f'padding:11px 20px;border-radius:999px;font-size:14px;font-weight:bold;">'
        f'Open the agreements page</a></p>'
        if page_url
        else ""
    )
    html = f"""\
<div style="font-family:Helvetica,Arial,sans-serif;background:#fbf8f1;padding:24px;">
  <div style="max-width:600px;margin:0 auto;background:#ffffff;border:1px solid #e3d9c9;border-radius:12px;overflow:hidden;">
    <div style="background:#1f4634;padding:20px 24px;">
      <p style="margin:0;color:#cfe0d6;font-size:11px;letter-spacing:2px;text-transform:uppercase;">Staff paperwork</p>
      <h1 style="margin:6px 0 0;color:#ffffff;font-size:20px;">{count} contract{'s' if count != 1 else ''} running out</h1>
    </div>
    <div style="padding:22px 24px;">
      <p style="margin:0 0 16px;font-size:14px;color:#3d4a43;">So nobody is left working without a current contract. Each one is mentioned once, on the day it comes within {CONTRACT_WARNING_DAYS} days of its end date.</p>
      <table style="width:100%;border-collapse:collapse;">{table}</table>
      {button}
      <p style="margin:16px 0 0;font-size:12px;color:#7d8a83;">Record the renewal there once it is signed, and the warning stops.</p>
    </div>
  </div>
</div>"""
    return subject, text, html


def send_contract_reminder(docs):
    """Email the office about the contracts running out. Never raises."""
    recipients = notify_recipients()
    if not recipients:
        app.logger.warning(
            "Contract warning not sent: set NOTIFY_EMAIL to be told about them"
        )
        return False

    settings = smtp_settings()
    if settings["password"].startswith("PASTE-"):
        return False

    subject, text, html = build_contract_email(docs)
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Date"] = formatdate(localtime=True)
    message["X-Event"] = "contract_expiry"
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001
        app.logger.error("Contract warning failed to send — %s", exc)
        return False

    return True


def run_contract_check(today=None):
    """Email once about any contract near its end date. Returns how many."""
    global _contract_checked_on
    today = today or date.today()
    if _contract_checked_on == today:
        return 0
    _contract_checked_on = today

    conn = standalone_db()
    try:
        docs = staff_records.expiring(conn, today, CONTRACT_WARNING_DAYS)
        if not docs:
            return 0
        if not send_contract_reminder(docs):
            # Leave the day open so the next pass tries again once the mail
            # settings are sorted out.
            _contract_checked_on = None
            return 0
        staff_records.mark_reminded(conn, [doc["id"] for doc in docs], today)
        conn.commit()
    except Exception as exc:  # noqa: BLE001 - a failed check must not stop the site
        app.logger.error("Contract expiry check failed — %s", exc)
        _contract_checked_on = None
        return 0
    finally:
        conn.close()

    app.logger.info("Contract warning emailed for %s document(s)", len(docs))
    print(
        f"Contract warning sent for {len(docs)} document"
        f"{'s' if len(docs) != 1 else ''}.",
        flush=True,
    )
    return len(docs)


def run_reminder_check():
    """Chase every overdue unpaid booking once. Returns how many were sent."""
    sent = 0
    for booking, hours_waiting in unpaid_bookings():
        if not send_unpaid_reminder(booking, hours_waiting):
            continue
        conn = standalone_db()
        try:
            site_bookings.update(conn, booking["reference"], reminder_sent=True)
            conn.commit()
        finally:
            conn.close()
        sent += 1
        print(
            f"Reminder sent for {booking['reference']} "
            f"({hours_waiting:.0f}h unpaid)",
            flush=True,
        )
    return sent


def start_reminder_loop():
    """Background check every few minutes, so nobody has to remember."""
    if os.environ.get("REMINDERS_ENABLED", "1") != "1":
        return None

    def loop():
        while True:
            try:
                run_reminder_check()
            except Exception as exc:  # noqa: BLE001
                app.logger.error("Unpaid reminder check failed — %s", exc)
            try:
                run_contract_check()
            except Exception as exc:  # noqa: BLE001
                app.logger.error("Contract reminder check failed — %s", exc)
            time.sleep(max(REMINDER_INTERVAL_MINUTES, 1) * 60)

    thread = threading.Thread(target=loop, name="unpaid-reminders", daemon=True)
    thread.start()
    return thread


def refresh_fx_once():
    """Read the CBK mean into fx_rate. Never raises; logs what happened."""
    try:
        summary = fx_job.refresh()
        app.logger.info(
            "CBK rate refresh: %s day(s) read, %s stored, latest %s at %s",
            summary["seen"],
            len(summary["inserted"]),
            summary["latest"]["date"],
            summary["latest"]["rate"],
        )
        return summary
    except Exception as exc:  # noqa: BLE001 - a feed outage must not stop the site
        app.logger.error("CBK rate refresh failed — %s", exc)
        return None


def start_fx_loop():
    """Pull the CBK USD→KES mean nightly, and once at startup.

    Disabled when the quote engine is off: without DATABASE_URL there is nowhere
    to store a rate, and the site is serving flat "from" prices anyway.
    """
    if not FX_REFRESH_ENABLED or not quote_service.enabled():
        return None

    def loop():
        # Rates may be days old after downtime, so catch up before the first
        # sleep. The unique key makes this a no-op when they are current.
        refresh_fx_once()
        while True:
            time.sleep(
                fx_job.next_run_delay(
                    hour=FX_REFRESH_HOUR, minute=FX_REFRESH_MINUTE
                )
            )
            refresh_fx_once()

    thread = threading.Thread(target=loop, name="cbk-fx-refresh", daemon=True)
    thread.start()
    return thread


def expire_quotes_once():
    """Mark OPEN quotes past their expiry as EXPIRED. Never raises."""
    try:
        summary = quote_expiry.expire()
        if summary["expired"]:
            app.logger.info(
                "Quote expiry: %s quote(s) marked EXPIRED", summary["expired"]
            )
        return summary
    except Exception as exc:  # noqa: BLE001 - a sweep failure must not stop the site
        app.logger.error("Quote expiry run failed — %s", exc)
        return None


def start_expiry_loop():
    """Retire expired quotes every few minutes, and once at startup.

    Disabled when the quote engine is off: without DATABASE_URL there are no
    stored quotes to retire.
    """
    if not QUOTE_EXPIRY_ENABLED or not quote_service.enabled():
        return None

    def loop():
        # Quotes may have expired while the site was down, so sweep before the
        # first sleep. The WHERE clause makes a second sweep a no-op.
        expire_quotes_once()
        while True:
            time.sleep(max(QUOTE_EXPIRY_MINUTES, 1) * 60)
            expire_quotes_once()

    thread = threading.Thread(target=loop, name="quote-expiry", daemon=True)
    thread.start()
    return thread


# ---------------------------------------------------------------------- views
@app.context_processor
def inject_globals():
    return {
        "brand": BRAND,
        "packages": PACKAGES,
        "services": SERVICES,
        "year": datetime.now().year,
        "notify_configured": bool(notify_recipients()),
        "mpesa_live": mpesa_ready(),
        "deposit_percent": int(round(DEPOSIT_RATE * 100)),
        "pickup_points": PICKUP_POINTS,
        "contact_channels": CONTACT_CHANNELS,
        "room_types": ROOM_TYPES,
        "cabins": CABINS,
        "ticket_places": ticket_desk.county_groups(),
        # Every country, so "where are you travelling from" is a list rather
        # than a box each guest spells their own way.
        "countries": countries.COUNTRIES,
        "country_names": countries.NAMES,
    }


@app.template_global()
def live_code(offer, origin, destination):
    """The form value for one live offer in the booking panel."""
    return ticket_desk.live_code(offer, origin, destination)


@app.template_global()
def tickets_airport(code):
    """Airport name and short code for the fare table."""
    return ticket_desk.airport(code) or {"name": code, "short": code, "city": "", "note": ""}


@app.template_filter("discount_label")
def discount_label(label):
    """Name our own 10% discounts in plain words instead of a promo code."""
    return discounts.pretty_label(label)


@app.template_filter("kes")
def format_kes(value):
    return f"KES {value:,.0f}" if value else "—"


@app.template_filter("usd")
def format_usd(value):
    return f"USD {value:,.0f}" if value else "—"


@app.template_filter("due_when")
def format_due_when(value):
    """'2026-11-10' -> 'by 10 November 2026', or 'now' once that day has passed.

    Quotes always carry a balance date 30 days before travel; for a trip booked
    inside that window the date is already behind us, and printing it reads like
    a mistake. Say when it is due in plain words instead.
    """
    try:
        day = datetime.strptime(str(value or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return value or "30 days before travel"
    if day <= date.today():
        return "now"
    return f"by {day.day} {day:%B %Y}"


@app.route("/")
def home():
    # The menu's Staycations link lands here with ?short=1 so the grid opens
    # already filtered to the one-day and one-night trips.
    short_only = request.args.get("short") in ("1", "true", "yes")
    return render_template(
        "index.html",
        packages=PACKAGES,
        steps=STEPS,
        why_us=WHY_US,
        featured=PACKAGES[0],
        short_escapes=SHORT_ESCAPES,
        short_only=short_only,
        occasions=occasion_cards(),
        trending=trending_packages(),
    )


@app.route("/packages/<slug>")
def package_detail(slug):
    package = PACKAGE_BY_SLUG.get(slug)
    if package is None:
        abort(404)
    others = [p for p in PACKAGES if p["slug"] != slug][:3]
    try:
        uploaded = photos.for_package(get_db(), slug)
    except Exception:  # noqa: BLE001 - photos are decoration, never a 500
        app.logger.warning("Uploaded photos unavailable for %s", slug)
        uploaded = []
    try:
        meal_plan = meal_plans.for_trip(get_db(), package["variant"])
    except Exception:  # noqa: BLE001 - the menu is never a reason to lose the page
        app.logger.warning("Meal plan unavailable for %s", slug)
        meal_plan = None
    return render_template(
        "package.html",
        package=package,
        others=others,
        included=INCLUDED,
        not_included=NOT_INCLUDED,
        uploaded_photos=uploaded,
        hero=next((photo for photo in uploaded if photo["is_hero"]), None),
        meal_plan=meal_plan,
    )


@app.route("/tickets")
def tickets():
    return render_template(
        "tickets.html",
        services=SERVICES,
        short_escapes=SHORT_ESCAPES,
        included=INCLUDED,
        faqs=FAQS,
        park_fees=any(park_fees_included(p) for p in SHORT_ESCAPES),
    )


@app.route("/transport")
def transport_page():
    """What we sell for the getting-around legs, at the price the guest pays."""
    return render_template(
        "transport.html",
        groups=transport.grouped(include_customer_only=True),
        updated=transport.UPDATED,
    )


@app.route("/flights")
def flights():
    """International departures from Nairobi, with arrival times."""
    by_region = {}
    for route in INTERNATIONAL_FLIGHTS:
        by_region.setdefault(route["region"], []).append(route)
    return render_template(
        "flights.html",
        regions=list(by_region.items()),
        flight_note=FLIGHT_NOTE,
        fees=transport.international_fees(),
        updated=transport.UPDATED,
        occasions=occasion_cards(),
    )


@app.route("/sgr")
def sgr():
    """Every Madaraka Express departure, both directions, with station times."""
    directions = {}
    for service in SGR_SERVICES:
        directions.setdefault(service["direction"], []).append(service)
    return render_template(
        "sgr.html",
        directions=list(directions.items()),
        termini=SGR_TERMINI,
        suswa=SGR_SUSWA,
        notes=SGR_NOTES,
        fares=transport.sgr_fares(),
        updated=transport.UPDATED,
        occasions=occasion_cards(),
    )


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/refund")
def refund_policy():
    return render_template("refund.html")


@app.route("/terms")
def terms():
    return render_template("terms.html")


def render_booking_form(values, errors, package, status=200, engine_quote=None):
    """Re-render the enquiry form with its errors, keeping the itemised quote."""
    return (
        render_template(
            "book.html",
            values=values,
            errors=errors,
            selected_package=package,
            quote_kes=None,
            quote_usd=None,
            engine_quote=engine_quote,
            ticket=ticket_panel(values),
        ),
        status,
    )


def guest_discount_reason(email):
    """Why this guest is due the automatic 10%: 'referral', 'returning' or ''.

    Read on its own connection so a check that fails can only ever cost the
    guest a discount, never the enquiry itself.
    """
    try:
        conn = standalone_db()
        try:
            return discounts.reason(conn, email)
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        app.logger.warning("Discount check failed for %s", email)
        return ""


@app.route("/book", methods=["GET", "POST"])
def book():
    if request.method == "POST":
        data = clean(request.form)
        values, errors = validate(data)
        if errors:
            invalid_package = PACKAGE_BY_SLUG.get(data.get("package_slug", ""))
            return (
                render_template(
                    "book.html",
                    values={**data, "email": values["email"]},
                    errors=errors,
                    selected_package=invalid_package,
                    quote_kes=None,
                    quote_usd=None,
                    engine_quote=engine_quote_for(
                        invalid_package,
                        data.get("travel_date"),
                        values["adults"],
                        values["children"],
                        values["residency"],
                        values.get("promo_code"),
                    ),
                    ticket=ticket_panel({**data, "email": values["email"]}),
                ),
                400,
            )

        # Price the trip with the engine, in both currencies, and keep the quote
        # the customer is answering. If the engine is down the flat "from" price
        # from validate() stands, so an enquiry is never lost.
        booking_package = (
            PACKAGE_BY_SLUG.get(values["package_slug"])
            if values["service"] == "package"
            else None
        )
        raw_quote = None
        chosen = None
        applied_code = values["promo_code"]
        guest_reason = ""
        if booking_package is not None:
            # A repeat guest, or one with a friend discount waiting, is quoted
            # with the 10% code without typing anything (discounts.py). Only
            # one discount rides a booking: if a code was typed as well, the
            # cheaper of the two wins.
            guest_reason = guest_discount_reason(values["email"])
            auto_code = discounts.AUTO_CODES.get(guest_reason, "")

            def price_with(code):
                kes, usd, resident_quote, international_quote = engine_totals(
                    booking_package,
                    values["travel_date"],
                    values["adults"],
                    values["children"],
                    values["residency"],
                    code,
                )
                picked = (
                    international_quote
                    if values["residency"] == "international"
                    else resident_quote
                )
                return kes, usd, picked

            if auto_code and not applied_code:
                applied_code = auto_code
            total_kes, total_usd, picked = price_with(applied_code)
            working = bool(picked and picked.get("lines"))
            if applied_code and not working:
                # An automatic discount the engine will not take must never
                # cost us a booking: fall back to the typed code, then to none.
                applied_code = "" if applied_code == values["promo_code"] else values["promo_code"]
                total_kes, total_usd, picked = price_with(applied_code)
                working = bool(picked and picked.get("lines"))
            if auto_code and values["promo_code"] and working:
                auto_kes, auto_usd, auto_pick = price_with(auto_code)
                if (
                    auto_pick
                    and auto_pick.get("lines")
                    and float(auto_pick["totals"]["total"])
                    < float(picked["totals"]["total"])
                ):
                    applied_code = auto_code
                    total_kes, total_usd, picked = auto_kes, auto_usd, auto_pick
            values["promo_code"] = applied_code
            values["total_kes"] = total_kes
            values["total_usd"] = total_usd
            chosen = picked
            if chosen and chosen.get("lines"):
                engine_quote = chosen
                raw_quote = chosen.get("raw")
            else:
                engine_quote = None
        else:
            engine_quote = None

        # A code the engine refused is the customer's problem to fix, not
        # something to drop silently: they typed it expecting a discount.
        if values["promo_code"] and booking_package is not None and chosen:
            failure = chosen.get("error") or {}
            if str(failure.get("code", "")).startswith("PROMO_"):
                return render_booking_form(
                    values,
                    {"promo_code": failure.get("detail") or "That promo code could not be applied."},
                    booking_package,
                    status=409,
                    engine_quote=engine_quote_for(
                        booking_package,
                        values["travel_date"],
                        values["adults"],
                        values["children"],
                        values["residency"],
                    ),
                )

        # A USD quote is collected in shillings, so pin the CBK rate now: the
        # deposit on the confirmation is the one charged when the customer pays.
        fx_snapshot = None
        if engine_quote and engine_quote.get("currency") == "USD":
            try:
                fx_snapshot = fx.current_rate()
            except fx.FxRateUnavailable as exc:
                app.logger.warning("USD booking priced without a CBK rate: %s", exc)

        reference = make_reference()
        needs_redeem = bool(raw_quote and raw_quote.get("promo"))
        db = None
        try:
            # Everything a booking writes — the promo claim, the quote and the
            # booking row itself — is one PostgreSQL transaction. §6.6: if the
            # code has just run out, PROMO_EXHAUSTED aborts the booking; if any
            # insert fails nothing commits, so no discount is consumed by an
            # enquiry that was never stored. The booking points at the quote
            # through quote_id because both rows are written here, together.
            db = get_db()

            engine_rows = site_db.TupleRows(db.conn)
            if raw_quote:
                if needs_redeem:
                    booking.redeem_promo(engine_rows, raw_quote)
                stored_quote = save_engine_quote(engine_rows, raw_quote, fx_snapshot)
                if stored_quote and engine_quote:
                    # Link the booking to the row that was actually written: on
                    # a reference collision save_quote mints a new one.
                    engine_quote["reference"] = stored_quote["reference"]
                    engine_quote["quote_id"] = stored_quote["id"]

            # One customer record per email, so a repeat guest's bookings hang
            # off the same person (per-customer promo limits need that).
            customer_id = customers.link(
                db,
                email=values["email"],
                phone=normalise_phone(values["phone"]),
                full_name=values["full_name"],
            )

            site_bookings.create(
                db,
                values,
                reference=reference,
                customer_id=customer_id,
                quote_id=engine_quote.get("quote_id") if engine_quote else None,
                engine_quote=engine_quote,
                fx_snapshot=fx_snapshot,
                variant_code=booking_package.get("variant") if booking_package else None,
                nights=booking_package.get("nights") if booking_package else None,
                deposit_rate=DEPOSIT_RATE,
            )
            # A ticket enquiry carries its fare breakdown as a team note only, so
            # the guest's copy of the booking never shows the margin.
            if values.get("team_notes"):
                site_bookings.update(db, reference, team_notes=values["team_notes"])
            # A hotel booking writes its commission now, with today's percentage
            # copied onto the row, so a later change cannot rewrite this stay.
            try:
                hotel_portal.record_booking(
                    db,
                    reference=reference,
                    variant_code=booking_package.get("variant") if booking_package else None,
                    engine_quote=engine_quote,
                    check_in=values["travel_date"] or None,
                    check_out=(engine_quote or {}).get("stay", {}).get("check_out"),
                    guest_name=values["full_name"],
                    guest_phone=values["phone"],
                )
            except Exception as exc:  # noqa: BLE001 - never lose a booking over this
                app.logger.error("Hotel ledger row for %s failed: %s", reference, exc)
            db.commit()
        except pricing.PricingError as exc:
            if db is not None:
                db.rollback()
            return render_booking_form(
                values,
                {"promo_code": exc.message},
                booking_package,
                status=409,
                engine_quote=engine_quote_for(
                    booking_package,
                    values["travel_date"],
                    values["adults"],
                    values["children"],
                    values["residency"],
                ),
            )
        except (site_db.StoreUnavailable, site_db.DatabaseError) as exc:
            if db is not None:
                try:
                    db.rollback()
                except Exception:  # noqa: BLE001 - the connection may be gone
                    pass
            app.logger.error("Booking %s could not be stored: %s", reference, exc)
            if needs_redeem:
                return render_booking_form(
                    values,
                    {
                        "promo_code": "We couldn't confirm that promo code just now. "
                        "Nothing has been charged — please send the request again."
                    },
                    booking_package,
                    status=503,
                    engine_quote=None,
                )
            return render_booking_form(
                values,
                {
                    "_form": "We couldn't save your request just now. "
                    "Nothing has been charged — please send it once more in a moment."
                },
                booking_package,
                status=503,
                engine_quote=None,
            )

        if send_booking_email(values, reference, request.url_root):
            db.execute(
                "UPDATE booking SET notified = TRUE WHERE reference = ?", (reference,)
            )
            db.commit()

        # The guest's live map is opened with the booking, so the link can go in
        # their own email instead of the office copying it out later. A map
        # problem must never lose a booking, so it is caught here.
        map_url = ""
        try:
            saved = site_bookings.find(db, reference)
            if saved is not None:
                track = tracking.start(db, saved, by="booking form")
                db.commit()
                map_url = url_for(
                    "track_map", token=track["guest_token"], _external=True
                )
        except Exception:  # noqa: BLE001 - the booking stands without a map
            db.rollback()
            app.logger.exception("Booking %s: live map not opened", reference)

        # The guest gets a copy of what they asked for and what happens next.
        # A mail problem never blocks the booking: both senders swallow errors.
        send_customer_acknowledgement(
            values, reference, request.url_root, map_url=map_url
        )

        # What the discounts did: use up a friend credit, award one to whoever
        # shared their code, and make sure the guest has a code of their own.
        # On its own connection because the booking is already saved, and a
        # problem here must never lose an enquiry.
        try:
            discount_conn = standalone_db()
            try:
                if (
                    guest_reason == "referral"
                    and applied_code == discounts.AUTO_CODES["referral"]
                ):
                    discounts.spend(discount_conn, values["email"])
                if values.get("ref") and discounts.award(
                    discount_conn, values["ref"], values["email"]
                ):
                    app.logger.info(
                        "Friend code %s used by %s", values["ref"], values["email"]
                    )
                discounts.share_code(discount_conn, values["email"])
                discount_conn.commit()
            finally:
                discount_conn.close()
        except Exception:  # noqa: BLE001
            app.logger.exception("Discount bookkeeping failed for %s", reference)

        return redirect(url_for("booking_confirmation", reference=reference), code=303)

    # GET — prefill from query string. The form's own dropdown is named
    # "package_slug"; the home page's quick search links in as "package".
    package_slug = request.args.get("package_slug") or request.args.get("package", "")
    service = request.args.get("service", "package" if package_slug else "package")
    if service not in SERVICE_BY_SLUG:
        service = "package"
    values = {
        "service": service,
        "package_slug": package_slug,
        "adults": request.args.get("adults", "2"),
        "children": request.args.get("children", "0"),
        "residency": request.args.get("residency", "resident"),
        "travel_date": request.args.get("travel_date", ""),
        "full_name": request.args.get("full_name", ""),
        "email": request.args.get("email", ""),
        "phone": request.args.get("phone", ""),
        "contact_channel": request.args.get("contact_channel", "whatsapp"),
        "country": request.args.get("country", ""),
        "pickup_point": request.args.get("pickup_point", ""),
        "room_type": request.args.get("room_type", ""),
        "cabin": request.args.get("cabin", ""),
        "promo_code": request.args.get("promo_code", "").strip().upper(),
        "origin": request.args.get("origin", ""),
        "destination": request.args.get("destination", ""),
        "ticket": request.args.get("ticket", ""),
        "notes": request.args.get("notes", ""),
        # A guest who pressed "Ask us to book it" on a hotel card arrives with
        # the property and the room already named, so the desk is not left to
        # guess which one the guest meant.
        "hotel": request.args.get("hotel", "").strip()[:120],
        "room": request.args.get("room", "").strip()[:120],
        "place": request.args.get("place", "").strip()[:120],
    }
    # The room the guest picked on the hotel card becomes the room on this form,
    # matched to the list the form offers so it can be changed to single, double,
    # twin or anything else without retyping.
    if values["room"]:
        matched = room_type_for(values["room"])
        if matched:
            values["room_type"] = matched
    if values["hotel"] and not values["notes"]:
        where = values["hotel"] + (f", {values['place']}" if values["place"] else "")
        values["notes"] = (
            f"Room: {values['room']} at {where}" if values["room"] else f"Stay at {where}"
        )
    selected = PACKAGE_BY_SLUG.get(package_slug)
    try:
        adults = max(int(values["adults"]), 1)
    except ValueError:
        adults = 1
    try:
        children = max(int(values["children"]), 0)
    except ValueError:
        children = 0
    quote_kes, quote_usd = quote(selected, adults, children)
    return render_template(
        "book.html",
        values=values,
        errors={},
        selected_package=selected,
        quote_kes=quote_kes,
        quote_usd=quote_usd,
        engine_quote=engine_quote_for(
            selected,
            values["travel_date"],
            adults,
            children,
            values["residency"],
            values["promo_code"],
        ),
        ticket=ticket_panel(values),
    )


@app.route("/plan", methods=["GET", "POST"])
def plan_trip():
    """The trip builder: a budget in, a day by day plan with the deposit on it.

    The guest says where, when, how many and what they can spend. Every trip we
    sell is priced for those dates by the same engine the booking form uses, so
    the plan can only offer trips we hold a real rate for.
    """
    given = request.form if request.method == "POST" else request.args
    values = {
        "place": (given.get("place") or "").strip(),
        "travel_date": (given.get("travel_date") or "").strip(),
        "adults": (given.get("adults") or "2").strip(),
        "budget": (given.get("budget") or "").strip(),
    }
    errors = {}
    result = None
    asked = any(given.get(name) for name in ("budget", "travel_date", "place"))

    day = None
    if values["travel_date"]:
        try:
            day = datetime.strptime(values["travel_date"], "%Y-%m-%d").date()
            if day < date.today():
                errors["travel_date"] = "Please choose a date in the future."
        except ValueError:
            errors["travel_date"] = "Please use a valid date."
    elif asked:
        errors["travel_date"] = "Tell us the day you want to travel."

    try:
        adults = int(values["adults"] or 2)
    except ValueError:
        adults = 2
    if not 1 <= adults <= 40:
        errors["adults"] = "Between 1 and 40 travellers, please."

    budget = 0.0
    if values["budget"]:
        cleaned = values["budget"].replace(",", "").replace(" ", "")
        try:
            budget = float(cleaned)
            if budget <= 0:
                raise ValueError
        except ValueError:
            errors["budget"] = "Give the budget as a number, like 150000."
    elif asked:
        errors["budget"] = "Tell us what you can spend, so we can fit the trip to it."

    if asked and not errors:
        result = trip_builder.plan(
            packages=PACKAGES,
            price=lambda package, check_in, party, children: engine_quote_for(
                package, check_in.isoformat(), party, children, "resident"
            ),
            day=day,
            adults=adults,
            budget=budget,
            place=values["place"],
            deposit_rate=DEPOSIT_RATE,
        )
        # The plan is complete before this line: the model only puts it into
        # words, and an empty answer leaves our own wording in place.
        if result and result.get("chosen"):
            try:
                result["story"] = ai_plan.write_plan(result)
            except Exception:  # noqa: BLE001 - a plan without prose still sells
                app.logger.exception("The model could not write this plan")
                result["story"] = ""

    return render_template(
        "plan.html",
        values=values,
        errors=errors,
        result=result,
        destinations=[(p["name"], p["slug"]) for p in PACKAGES],
        deposit_share=int(round(DEPOSIT_RATE * 100)),
    )


@app.route("/build", methods=["GET", "POST"])
def build_trip():
    """The step-by-step planner: a few questions, then a checked bill.

    No model is called and nothing is guessed. Every figure comes from a rule in
    ``guide.py`` or from what the site already holds: the trip and the price our
    engine puts on it for the guest's dates, the train class and our seat fee,
    and the distance from Nairobi to the place they chose. A part the site cannot
    price is left off the bill and said so in plain words.
    """
    given = request.form if request.method == "POST" else request.args
    values = {
        "adults": (given.get("adults") or "2").strip(),
        "children": (given.get("children") or "0").strip(),
        "destination": (given.get("destination") or "").strip(),
        "room": (given.get("room") or "double").strip(),
        "board": (given.get("board") or "bed-breakfast").strip(),
        "vehicle": (given.get("vehicle") or "land-cruiser-70").strip(),
        "stay": (given.get("stay") or "").strip(),
        "residency": (
            "international" if (given.get("residency") or "").strip() == "international" else "resident"
        ),
        "how": (given.get("how") or "").strip(),
        "cabin": (given.get("cabin") or "").strip(),
        "flight": (given.get("flight") or "").strip(),
        "intl": (given.get("intl") or "").strip(),
        "travel_date": (given.get("travel_date") or "").strip(),
    }
    values["extra_list"] = [slug.strip() for slug in given.getlist("extras") if slug.strip()]
    errors = {}
    result = None

    def whole(name, low, high, fallback):
        try:
            number = int(values[name] or fallback)
        except ValueError:
            return fallback
        return number if low <= number <= high else fallback

    adults = whole("adults", 1, 40, 2)
    children = whole("children", 0, 20, 0)
    party = adults + children

    day = quote_service.parse_date(values["travel_date"])
    if values["travel_date"] and day is None:
        errors["travel_date"] = "Please use a valid date."
    if day and day < date.today():
        errors["travel_date"] = "Please choose a date in the future."
    if day is None and not errors and request.method == "POST":
        errors["travel_date"] = "Tell us the day you want to travel."
    if day is None:
        # The page promises that an empty date is priced for the coming week.
        day = date.today() + timedelta(days=7)

    # The places in this area that sell the room the guest asked for, cheapest
    # first. Read before the pricing block so the step and the bill agree.
    stay_options = []
    if values["destination"]:
        try:
            store = site_db.connect()
            stay_options = room_board.stay_options(
                store, values["destination"], values["room"], values["board"]
            )
        except Exception:  # noqa: BLE001 - no list beats an error page
            app.logger.exception("The stay list could not be read")
            stay_options = []

    package = PACKAGE_BY_SLUG.get(values["destination"])
    if values["destination"] and package is None:
        errors["destination"] = "Pick one of the trips we sell."

    asked = request.method == "POST" or any(
        given.get(name) for name in ("destination", "how", "travel_date")
    )

    if asked and not errors and package:
        nights = int(package.get("nights") or 0)
        days = nights + 1 if nights else 1
        bill = []
        notes = []

        # 1. The trip itself, priced by the same engine the booking form uses.
        # A visitor's trip is set in dollars by the engine, so it is changed to
        # shillings at the rate the site holds, and the bill names that rate.
        engine = engine_quote_for(
            package, day.isoformat(), adults, children, values["residency"]
        )
        fx, fx_day = (1.0, "")
        if engine and not engine.get("error") and engine.get("currency") == "USD":
            fx, fx_day = air_routes.fx_rate()
        trip_total = 0.0
        if engine and not engine.get("error"):
            trip_total = float(engine["totals"]["total"]) * fx
            bill.append({
                "label": package["name"],
                "detail": (
                    f"{package['duration']} · {party} travelling · "
                    f"{values['room']} room, {room_board.BOARD_LABELS.get(values['board'], values['board']).lower()}"
                ),
                "amount": trip_total,
            })
            notes.append(
                f"Priced by our rate book for {day.strftime('%d %B %Y')} "
                f"(reference {engine['reference']})."
            )
            if fx != 1.0:
                notes.append(
                    f"Visitor prices are set in dollars. They are changed to shillings "
                    f"at KES {fx:,.2f} to the dollar, the rate the site holds for {fx_day}."
                )
        else:
            trip_total = float(package.get("kes") or 0) * party
            bill.append({
                "label": package["name"],
                "detail": f"{package['duration']} · {party} travelling · room: {values['room']}",
                "amount": trip_total,
            })
            detail = ((engine or {}).get("error") or {}).get("detail") or "no rate held for those dates"
            notes.append(
                f"Our engine had no rate for {day.strftime('%d %B %Y')} ({detail}). "
                "The figure on this line is the published price, which the desk will confirm."
            )

        # 1b. The room the guest picked from the list. The room inside the trip
        # price comes out, the chosen room goes on at its own rate, and our
        # booking service is already in that rate.
        stay = next(
            (row for row in stay_options if row["property"] == values["stay"]), None
        )
        if stay:
            nights = max(int(package.get("nights") or 1), 1)
            rooms = max(1, (party + 1) // 2)
            room_cost = float(round(stay["guest_kes"] * nights * rooms))
            included = room_board.stays_in_price((engine or {}).get("lines")) * fx
            if included:
                for line in bill:
                    if line["label"] == package["name"]:
                        line["amount"] = max(0.0, line["amount"] - included)
                        line["detail"] += f" · the room it includes is taken out ({included:,.0f})"
                notes.append(
                    "The room inside the trip price is taken out, and the room you "
                    "picked is added at its own rate with our booking service in it."
                )
            else:
                notes.append(
                    "The trip price is a from-price that already allows for a room. "
                    "The desk takes that room out before you pay; this line is the room you picked."
                )
            bill.append({
                "label": f"Room at {stay['property']}",
                "detail": (
                    f"{nights} night{'s' if nights > 1 else ''} × {rooms} room"
                    f"{'s' if rooms > 1 else ''} · {stay['room']} · "
                    f"KES {stay['guest_kes']:,.0f} a room a night, our booking service included"
                ),
                "amount": room_cost,
            })

        # 2. Getting there. The train goes to the coast only.
        coast = values["destination"] in ("mombasa", "diani-mombasa", "lamu")
        if values["how"] == "sgr":
            cabins = {row["name"]: row for row in ticket_desk.SGR_CLASSES}
            cabin = cabins.get(values["cabin"])
            if not coast:
                notes.append(
                    "The SGR train runs between Nairobi and Mombasa. "
                    f"For {package['name']} the desk will book a road or air transfer instead."
                )
            elif not cabin:
                notes.append("Choose a cabin and we will add the train to the bill.")
            else:
                fee = ticket_desk.SGR_FEES[cabin["name"]]
                seat = cabin["face"] + fee
                amount = seat * party
                bill.append({
                    "label": f"SGR {cabin['name']} · Nairobi → Mombasa",
                    "detail": f"{party} seats · KES {seat:,} each (face fare KES {cabin['face']:,} + our seat fee KES {fee:,})",
                    "amount": amount,
                })

        # 2b. A seat on a plane, domestic or international, priced the same way
        # the train is: the carrier's fare plus our named fee, per seat.
        if values["how"] in ("flight", "international"):
            code = values["flight"] if values["how"] == "flight" else values["intl"]
            seat = ticket_desk.route_ticket(code) if code else None
            if seat is None:
                notes.append(
                    "Choose a flight and we will add the seat to the bill, with our fee named on the line."
                )
            elif seat["total"] is None:
                bill.append({
                    "label": f"Flight · {seat['from_name']} → {seat['to_name']} · {seat['airline']}",
                    "detail": (
                        f"{party} seats · fare confirmed when we ticket · "
                        f"our fee KES {seat['fee']:,} a seat"
                    ),
                    "amount": float(seat["fee"] * party),
                })
                notes.append(
                    f"{seat['airline']} publishes a timetable but no fare for this route. "
                    "The desk confirms the fare before any money is taken; only our fee is on the bill."
                )
            else:
                bill.append({
                    "label": f"Flight · {seat['from_name']} → {seat['to_name']} · {seat['airline']}",
                    "detail": (
                        f"{party} seats · KES {seat['total']:,} each "
                        f"(fare KES {seat['fare']:,} + our fee KES {seat['fee']:,})"
                    ),
                    "amount": float(seat["total"] * party),
                })
                if guide.trip_has_road((engine or {}).get("lines")):
                    notes.append(
                        "The trip price also pays for the 4x4 and the driver on the ground "
                        "(the game drives), so flying is added on top of that, not instead of it."
                    )
                if seat.get("usd"):
                    notes.append(
                        f"The carrier publishes this fare in dollars (USD {seat['usd']:,.0f}); "
                        f"it is converted at KES {seat['rate']:,.2f} to the dollar, the rate the site holds for {seat['checked']}."
                    )

        # 3. A driven trip, when the price above does not already pay for the car.
        spot = None
        try:
            store = site_db.connect()
            spot = store.execute(
                "SELECT name, latitude, longitude FROM destination WHERE slug = ?",
                (values["destination"],),
            ).fetchone()
        except Exception:  # noqa: BLE001 - no map data is not a reason to stop
            spot = None

        road = guide.road_bill(spot, days, values["vehicle"])
        if values["how"] == "road" and road and road["km_one_way"] < 40:
            notes.append(
                "This trip is inside Nairobi, so there is no road journey to add: "
                "the pickup and the game drive are already in the price."
            )
        elif values["how"] == "road" and road and not guide.trip_has_road((engine or {}).get("lines")):
            bill.append({
                "label": f"Fuel · {road['km_journey']:,} km round trip",
                "detail": (
                    f"{road['vehicle']['name']} · {road['litres']} litres of "
                    f"{road['rates']['fuel']} at KES {road['rates']['fuel_per_litre']:,.2f} a litre "
                    f"({road['rates']['litres_per_100km']:g} L per 100 km)"
                ),
                "amount": road["fuel"],
            })
            if road["driver"] is not None:
                bill.append({
                    "label": f"Driver · {road['days']} day{'s' if road['days'] > 1 else ''}",
                    "detail": f"KES {road['driver_rate']:,.0f} a day",
                    "amount": road["driver"],
                })
            else:
                notes.append(
                    "A driver is not on this bill yet: we have no day rate of our own for one. "
                    "Tell us if you want one and the desk quotes it with the car."
                )
            bill.append({
                "label": f"Car hire · {road['days']} day{'s' if road['days'] > 1 else ''}",
                "detail": f"{road['vehicle']['name']} · KES {road['rates']['hire_per_day']:,.0f} a day",
                "amount": road["hire"],
            })
        elif values["how"] == "road":
            notes.append(
                "The price on this trip already pays for the vehicle, the driver and the fuel, "
                "so a road figure is not added a second time."
            )

        # 4. Optional extras, priced from our own rate book. An extra the camp
        # prices itself is named and left off the total, not guessed at.
        wanted_extras = extras_book.chosen(values["extra_list"], values["destination"])
        priced_extras, to_confirm = [], []
        for extra in wanted_extras:
            amount = extras_book.price(extra, adults, children, values["residency"])
            if amount is None:
                to_confirm.append(extra)
                continue
            priced_extras.append(extra)
            bill.append({
                "label": extra["name"],
                "detail": extras_book.label(extra, adults, children, values["residency"]),
                "amount": amount,
            })

        # Whole shillings, so the three figures at the foot of the bill add up.
        for line in bill:
            line["amount"] = float(round(line["amount"]))
        total = float(sum(line["amount"] for line in bill))
        deposit = float(round(total * DEPOSIT_RATE))
        result = {
            "package": package,
            "day": day,
            "party": party,
            "bill": bill,
            "total": total,
            "deposit": deposit,
            "balance": total - deposit,
            "notes": notes,
            "days": days,
            "itinerary": package.get("highlights") or [],
            "room": values["room"],
            "board": room_board.BOARD_LABELS.get(values["board"], values["board"]).lower(),
            "how": values["how"],
            "extras": priced_extras,
            "to_confirm": to_confirm,
            "stay": stay["property"] if stay else "",
            "residency": values["residency"],
        }

    return render_template(
        "build.html",
        values=values,
        errors=errors,
        result=result,
        destinations=[(p["name"], p["slug"]) for p in PACKAGES],
        cabins=[(row["name"], row["face"] + ticket_desk.SGR_FEES[row["name"]]) for row in ticket_desk.SGR_CLASSES],
        flights=(ticket_desk.flights_to(values["destination"]) if values["destination"] else []),
        intl=ticket_desk.international_rows(),
        vehicles=[(car["slug"], car["name"], car["use"]) for car in fleet.VEHICLES],
        stay_options=stay_options,
        stay_checked=values["stay"],
        residency=values["residency"],
        extras_offered=[
            dict(
                extra,
                adult=extras_book.figures(extra, values["residency"])["adult"],
                child=extras_book.figures(extra, values["residency"])["child"],
            )
            for extra in extras_book.for_place(values["destination"])
        ],
        extras_checked=values["extra_list"],
        rooms=[(slug, label) for slug, label, _w in room_board.ROOM_TYPES],
        boards=[(slug, label) for slug, label, _w in room_board.BOARDS],
        deposit_share=int(round(DEPOSIT_RATE * 100)),
    )


@app.route("/build/stays")
def build_stays():
    """The places to sleep in one area, as HTML, for the builder's stay step.

    Same read as the page's own render, so the list the guest picks from is the
    list the bill is built from.
    """
    slug = (request.args.get("destination") or "").strip()
    room = (request.args.get("room") or "").strip()
    board = (request.args.get("board") or "").strip()
    rows = []
    if slug:
        try:
            rows = room_board.stay_options(site_db.connect(), slug, room, board)
        except Exception:  # noqa: BLE001 - an empty list beats an error page
            app.logger.exception("The stay list could not be read")
    html = app.jinja_env.get_template("_stay_rows.html").render(
        stay_options=rows, stay_checked=""
    )
    return {"html": html}


@app.route("/build/flights")
def build_flights():
    """The flights into one place, as HTML, for the builder's flight step.

    Same reads as the page's own render, so choosing a place can never show a
    different list from the one the bill is built from.
    """
    slug = (request.args.get("destination") or "").strip()
    rows = ticket_desk.flights_to(slug) if slug else []
    render = app.jinja_env.get_template("_flight_rows.html").render
    return {
        "domestic": render(rows=rows, field="flight"),
        "international": render(rows=ticket_desk.international_rows(), field="intl"),
    }


@app.route("/book/estimate")
def book_estimate():
    """The booking form's summary on its own, for the package picker.

    Choosing a trip should move the estimate at once, not only after the guest
    presses "Update the itemised quote". The price comes from the engine, so it
    is asked for here rather than guessed at in the browser: this runs exactly
    the same reads as the form's own GET, which is why the two cannot disagree.
    """
    package_slug = request.args.get("package_slug") or request.args.get("package", "")
    selected = PACKAGE_BY_SLUG.get(package_slug)
    try:
        adults = max(int(request.args.get("adults", "2")), 1)
    except (TypeError, ValueError):
        adults = 1
    try:
        children = max(int(request.args.get("children", "0")), 0)
    except (TypeError, ValueError):
        children = 0
    residency = request.args.get("residency", "resident")
    if residency not in ("resident", "international"):
        residency = "resident"
    values = {
        "adults": request.args.get("adults", "2"),
        "children": request.args.get("children", "0"),
        "residency": residency,
    }
    travel_date = request.args.get("travel_date", "")
    promo_code = request.args.get("promo_code", "").strip().upper()
    quote_kes, quote_usd = quote(selected, adults, children)
    return render_template(
        "_quote_summary.html",
        values=values,
        selected_package=selected,
        quote_kes=quote_kes,
        quote_usd=quote_usd,
        engine_quote=engine_quote_for(
            selected, travel_date, adults, children, residency, promo_code
        ),
    )


def quote_summary_html(view):
    """The itemisation as a small HTML table, for emails and admin views."""
    if not view or not view.get("lines"):
        return ""
    rows = "".join(
        f"<tr><td>{line['label']}</td><td>{line['quantity']}</td>"
        f"<td>{line['amount']:,.2f}</td></tr>"
        for line in view["lines"]
    )
    totals = view["totals"]
    return (
        f"<table><tr><th>Line</th><th>Qty</th><th>{view['currency']}</th></tr>"
        f"{rows}"
        f"<tr><th colspan='2'>Total</th><th>{totals['total']:,.2f}</th></tr>"
        f"<tr><th colspan='2'>Deposit (30%)</th><th>{totals['deposit']:,.2f}</th></tr>"
        "</table>"
    )


# ------------------------------------------------------- optional extras
# Our own crew: a drone pilot, a photographer and a videographer travel with
# the trips. Each is priced per day and shown on the booking page, so a guest
# knows the number before asking. Nothing is charged automatically: the crew is
# added to the invoice once the guest confirms on the page.
EXTRA_SERVICES = (
    (
        "drone-pilot",
        "Drone pilot",
        "Licensed aerials of the parks, camps and your group, with the permits handled.",
    ),
    (
        "photographer",
        "Photographer",
        "A photographer on the game drives, with the edited photos yours to keep.",
    ),
    (
        "videographer",
        "Videographer",
        "A videographer filming the trip, delivered as a short film for sharing.",
    ),
)
EXTRAS_BY_SLUG = {slug: name for slug, name, _ in EXTRA_SERVICES}

# Per day, for the whole crew member. Residents see shillings, everyone else
# sees the dollar figure we quote in, so nobody has to convert in their head.
# The dollar figures are the shilling rate at about KES 128 = USD 1, rounded to
# the nearest 5, so the two columns stay in step when a shilling price moves.
EXTRA_PRICES = {
    "drone-pilot": {"kes": 35000, "usd": 275},
    "photographer": {"kes": 4500, "usd": 35},
    "videographer": {"kes": 15000, "usd": 120},
}


def extras_on(booking):
    """Saved extra slugs on a booking, in the order the page lists them."""
    saved = {
        part.strip() for part in (booking.get("addons_requested") or "").split(",")
    }
    return [slug for slug, _, _ in EXTRA_SERVICES if slug in saved]


def extras_days(booking):
    """How many days the extras are billed for: the days on the trip, else 1.

    A 3-day / 2-night safari is three days of crew; a one-day service is one.
    """
    raw = booking.get("quote_json")
    if raw:
        try:
            quote = json.loads(raw)
        except (TypeError, ValueError):
            quote = None
        nights = ((quote or {}).get("stay") or {}).get("nights")
        if isinstance(nights, int) and nights >= 0:
            return nights + 1
    package = PACKAGE_BY_SLUG.get(booking.get("package_slug") or "") or {}
    nights = int(package.get("nights") or 0)
    return nights + 1 if nights else 1


def extras_amounts(booking):
    """(items, days, kes_total, usd_total) for the extras asked for so far.

    Each item carries the per-day price in the guest's own currency, so an
    invoice can say "KES 35,000 per day × 3 days" instead of one unexplained
    number. ``kes_total`` is what gets added to the shilling total.
    """
    days = extras_days(booking)
    currency = (
        "usd"
        if (booking.get("residency") or "").strip().lower() == "international"
        else "kes"
    )
    items = []
    kes_total = 0
    usd_total = 0
    for slug in extras_on(booking):
        price = EXTRA_PRICES.get(slug) or {}
        kes_total += (price.get("kes") or 0) * days
        usd_total += (price.get("usd") or 0) * days
        per_day = price.get(currency) or 0
        items.append(
            {
                "slug": slug,
                "name": EXTRAS_BY_SLUG[slug],
                "per_day": per_day,
                "per_day_display": _money(per_day, currency.upper()),
                "amount": per_day * days,
            }
        )
    return items, days, kes_total, usd_total


def priced_extras(booking):
    """Chosen extras with the price the guest saw, plus the day rate for all.

    Returns (items, day_total) where items are {slug, name, price} and the
    total is in the guest's currency: shillings for residents, dollars for
    international visitors.
    """
    currency = (
        "usd"
        if (booking.get("residency") or "").strip().lower() == "international"
        else "kes"
    )
    items = []
    for slug in extras_on(booking):
        price = (EXTRA_PRICES.get(slug) or {}).get(currency)
        items.append(
            {
                "slug": slug,
                "name": EXTRAS_BY_SLUG[slug],
                "price": _money(price, currency.upper()),
            }
        )
    total = sum(
        (EXTRA_PRICES.get(item["slug"]) or {}).get(currency) or 0 for item in items
    )
    return items, (_money(total, currency.upper()) if items else None)


def other_currency_total(booking, total_kes, total_usd, payable_kes=None):
    """``(label, amount, rate)``: the trip total converted at today's CBK rate.

    A dollar quote converts to the very shilling total it is collected at
    (``payable_kes``), not a second rounding of the same sum, so the figure
    beside the total, the deposit and the balance all add up.

    Returns None when there is nothing to convert or no rate can be read and the
    configured fallback is missing, so the page simply leaves the line out
    rather than printing a number nobody can stand behind.
    """
    try:
        rate = fx.current_rate()["rate"]
    except Exception:  # noqa: BLE001 - the page works without this line
        rate = Decimal(str(USD_KES_RATE)) if USD_KES_RATE else None
    if not rate:
        return None
    if (booking.get("residency") or "").lower() == "international" and total_usd:
        charged = payable_kes or fx.shillings(total_usd, rate, round_to=10)
        return ("KES", int(charged), rate)
    if total_kes:
        amount = Decimal(total_kes) / Decimal(str(rate))
        return ("USD", int(amount.quantize(Decimal("1"))), rate)
    return None


def fetch_booking(reference):
    row = site_bookings.find(get_db(), reference)
    if row is None:
        abort(404)
    return row


@app.route("/booking/<reference>")
def booking_confirmation(reference):
    booking = fetch_booking(reference)
    engine_quote = json.loads(booking["quote_json"]) if booking["quote_json"] else None
    chosen = extras_on(booking)
    extras_items, extras_day_count, extras_kes, extras_usd = extras_amounts(booking)
    paid_deposit = (
        booking["deposit_kes"] if booking["deposit_status"] == "paid" else None
    )
    deposit_amount = paid_deposit or deposit_due(booking) or booking["deposit_kes"]
    total_kes = (
        int(booking["total_kes"]) + extras_kes if booking["total_kes"] else None
    )
    total_usd = (
        int(booking["total_usd"]) + extras_usd if booking["total_usd"] else None
    )
    # What is still owed, in the shillings the balance will be collected in.
    payable_kes = payable_total_kes(booking)
    balance_kes = (
        max(payable_kes - int(deposit_amount), 0)
        if payable_kes and deposit_amount
        else None
    )
    # The figure beside the total in the other currency is a real conversion at
    # today's USD→KES rate, never the other rate card: a resident paying
    # KES 27,000 is about USD 209 here, not the USD 500 an international guest
    # would be quoted for the same trip.
    others = other_currency_total(booking, total_kes, total_usd, payable_kes)
    return render_template(
        "confirmation.html",
        booking=booking,
        driver=team.driver_card(get_db(), booking["driver_user_id"]),
        trip_map=places.trip_maps(booking),
        deposit=deposit_amount,
        balance_kes=balance_kes,
        other_total=others,
        total_kes=total_kes,
        total_usd=total_usd,
        balance_phrase=balance_due_phrase(booking),
        engine_quote=engine_quote,
        priced=engine_quote is not None,
        # Offered on the confirmation page too, so a guest who books straight
        # after choosing "international" is not pushed towards M-Pesa alone.
        card_ready=paystack_ready(),
        extra_services=EXTRA_SERVICES,
        extra_prices=EXTRA_PRICES,
        extras_chosen=chosen,
        extras_chosen_names=[EXTRAS_BY_SLUG[slug] for slug in chosen],
        extras_items=extras_items,
        extras_days_count=extras_day_count,
        extras_total_kes=extras_kes,
        extras_total_usd=extras_usd,
        extras_saved=request.args.get("extras") == "saved",
        share_code=guest_share_code(booking["email"]),
        friend_credits=guest_credits(booking["email"]),
    )


def guest_share_code(email):
    """This guest's code to pass on, or '' if it cannot be read just now."""
    try:
        conn = get_db()
        code = discounts.share_code(conn, email)
        conn.commit()
        return code
    except Exception:  # noqa: BLE001 - a missing code is not worth a broken page
        app.logger.warning("Could not read a share code for %s", email)
        return ""


def guest_credits(email):
    """Friend discounts waiting for this guest, or 0."""
    try:
        return discounts.credits(get_db(), email)
    except Exception:  # noqa: BLE001
        return 0


@app.route("/booking/<reference>/extras", methods=["POST"])
def booking_extras(reference):
    """Optional add-ons chosen after booking: drone, photographer, videographer."""
    booking = fetch_booking(reference)
    ticked = set(request.form.getlist("extra"))
    chosen = [slug for slug, _, _ in EXTRA_SERVICES if slug in ticked]
    note = (request.form.get("extras_note") or "").strip()[:500]

    db = get_db()
    site_bookings.update(
        db,
        reference,
        addons_requested=",".join(chosen),
        addons_note=note or None,
    )
    db.commit()

    # The deposit has to match what the guest has asked for: recomputing it now
    # keeps the invoice, the pay page and the M-Pesa prompt in step. A deposit
    # already paid is left alone — the extra simply moves into the balance.
    booking = fetch_booking(reference)
    if booking["deposit_status"] != "paid":
        new_deposit = deposit_due(booking)
        if new_deposit and new_deposit != booking["deposit_kes"]:
            site_bookings.update(db, reference, deposit_kes=new_deposit)
            db.commit()
            booking = fetch_booking(reference)

    # A note alone is worth passing on too, so "nothing ticked, but asking about
    # a drone in December" does not disappear.
    if chosen or note:
        send_extras_email(booking, chosen, note)
    return redirect(
        url_for("booking_confirmation", reference=reference, extras="saved")
    )


# ------------------------------------------------------------ payment views
def balance_due_kes(booking):
    """Shillings still owed after the deposit, or None when the trip is unpriced."""
    total = payable_total_kes(booking)
    if not total:
        return None
    deposit = booking["deposit_kes"] or deposit_due(booking) or 0
    return max(int(total - deposit), 0)


def payment_context(booking):
    # Recompute while unpaid: extras ticked after the pay page was first opened
    # must be in the amount the guest is asked for, not left out of it.
    deposit = (
        booking["deposit_kes"]
        if booking["deposit_status"] == "paid"
        else (deposit_due(booking) or booking["deposit_kes"])
    )
    return {
        "deposit": deposit,
        "balance": balance_due_kes(booking),
        "deposit_paid": booking["deposit_status"] == "paid",
        "balance_paid": booking["balance_status"] == "paid",
    }


def start_payment(booking, amount, phone, purpose, description):
    """Send the M-Pesa prompt and record the attempt. Returns (ok, error)."""
    reference = booking["reference"]
    callback_url = mpesa_config()["callback"] or url_for(
        "mpesa_callback", _external=True
    )
    try:
        if mpesa_ready():
            push = mpesa_stk_push(phone, amount, reference, description, callback_url)
            mode = "live"
        else:
            push = {
                "CheckoutRequestID": "DEMO-" + secrets.token_hex(8),
                "MerchantRequestID": "DEMO",
                "CustomerMessage": "Test mode: no real prompt was sent.",
            }
            mode = "demo"
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        app.logger.error("M-Pesa push failed for %s: %s %s", reference, exc, detail)
        return False, "M-Pesa rejected the request. Please check the number and try again."
    except Exception as exc:  # noqa: BLE001
        app.logger.error("M-Pesa push error for %s: %s", reference, exc)
        return False, "We couldn't reach M-Pesa. Please try again in a moment."

    snap = booked_fx(booking)
    now = datetime.now().isoformat(timespec="seconds")
    db = get_db()
    db.execute(
        """
        INSERT INTO site_payment (booking_id, reference, checkout_request_id,
            merchant_request_id, phone, amount, status, mode, purpose,
            fx_rate_id, fx_rate, created_at, updated_at)
        VALUES ((SELECT id FROM booking WHERE reference = ?), ?,?,?,?,?,'pending',?,?,?,?,?,?)
        """,
        (
            reference,
            reference,
            push.get("CheckoutRequestID", ""),
            push.get("MerchantRequestID", ""),
            phone,
            amount,
            mode,
            purpose,
            snap["id"] if snap else None,
            str(snap["rate"]) if snap else None,
            now,
            now,
        ),
    )
    db.commit()
    return True, None


def render_pay_page(booking, error=None, code=200, phone_default=None):
    context = payment_context(booking)
    rate_used = booked_fx(booking)
    paid_payment = get_db().execute(
        "SELECT receipt_sent FROM site_payment WHERE reference = ? AND status = 'paid' "
        "ORDER BY id DESC LIMIT 1",
        (booking["reference"],),
    ).fetchone()
    extras_items, _, _, extras_usd = extras_amounts(booking)
    html = render_template(
        "pay.html",
        booking=booking,
        amount=context["deposit"],
        balance=context["balance"],
        total_kes=payable_total_kes(booking),
        total_usd=(
            int(booking["total_usd"]) + extras_usd if booking["total_usd"] else None
        ),
        balance_phrase=balance_due_phrase(booking),
        extras_included=bool(extras_items),
        # Card is offered to every guest, not only international ones: a Kenyan
        # without a Safaricom line, or paying from a company card, needs it too.
        card_available=True,
        card_ready=paystack_ready(),
        balance_paid=context["balance_paid"],
        paid=context["deposit_paid"],
        receipt_sent=bool(paid_payment and paid_payment["receipt_sent"]),
        demo=not mpesa_ready(),
        error=error,
        fx_rate=rate_used,
        deposit_usd=deposit_usd(booking),
        phone_default=phone_default or booking["phone"],
    )
    return html if code == 200 else (html, code)


@app.route("/pay/<reference>")
def pay(reference):
    booking = fetch_booking(reference)
    # A trip with no engine quote is priced by hand, so there is no agreed
    # amount to collect yet. Send the guest back to the confirmation instead
    # of inviting a deposit against a marketing estimate.
    if not booking["quote_json"]:
        return redirect(url_for("booking_confirmation", reference=reference))
    if booking["deposit_kes"] is None:
        amount = deposit_due(booking)
        if amount:
            db = get_db()
            site_bookings.update(db, reference, deposit_kes=amount)
            db.commit()
            booking = fetch_booking(reference)
    return render_pay_page(booking)


@app.route("/pay/<reference>/mpesa", methods=["POST"])
def pay_mpesa(reference):
    booking = fetch_booking(reference)
    context = payment_context(booking)
    if context["deposit_paid"]:
        return redirect(url_for("pay", reference=reference))

    amount = context["deposit"]
    phone = normalise_phone(request.form.get("phone", ""))
    error = None
    if amount is None:
        error = (
            "This booking needs a written quote before a deposit can be paid. "
            "We'll email it to you shortly."
        )
    elif not valid_mpesa_phone(phone):
        error = "Enter a Safaricom number, for example 0712 345 678."

    if error:
        return render_pay_page(
            booking, error=error, code=400,
            phone_default=request.form.get("phone", booking["phone"]),
        )

    if booking["deposit_kes"] is None:
        db = get_db()
        site_bookings.update(db, reference, deposit_kes=amount)
        db.commit()

    ok, failure = start_payment(
        booking, amount, phone, "deposit", f"{BRAND} deposit {reference}"
    )
    if not ok:
        return render_pay_page(
            booking, error=failure, code=502,
            phone_default=request.form.get("phone", booking["phone"]),
        )
    return redirect(url_for("pay_waiting", reference=reference), code=303)


def render_balance_page(booking, amount=None, error=None, code=200, phone_default=None):
    """The balance page, with the same card rule the deposit page uses."""
    context = payment_context(booking)
    html = render_template(
        "pay_balance.html",
        booking=booking,
        amount=context["balance"] if amount is None else amount,
        total_kes=payable_total_kes(booking),
        fx_rate=booked_fx(booking),
        demo=not mpesa_ready(),
        card_available=True,
        card_ready=paystack_ready(),
        error=error,
        phone_default=phone_default or booking["phone"],
    )
    return html if code == 200 else (html, code)


@app.route("/pay/<reference>/balance")
def pay_balance(reference):
    booking = fetch_booking(reference)
    context = payment_context(booking)
    # A balance only exists once the deposit is in and the trip is priced.
    if not context["deposit_paid"] or context["balance_paid"] or not context["balance"]:
        return redirect(url_for("pay", reference=reference))
    return render_balance_page(booking)


@app.route("/pay/<reference>/balance/mpesa", methods=["POST"])
def pay_balance_mpesa(reference):
    booking = fetch_booking(reference)
    context = payment_context(booking)
    if not context["deposit_paid"] or context["balance_paid"]:
        return redirect(url_for("pay", reference=reference))

    amount = context["balance"]
    phone = normalise_phone(request.form.get("phone", ""))
    error = None
    if not amount:
        error = "There's no balance left to pay on this booking."
    elif not valid_mpesa_phone(phone):
        error = "Enter a Safaricom number, for example 0712 345 678."

    if error:
        return render_balance_page(
            booking,
            amount=amount,
            error=error,
            code=400,
            phone_default=request.form.get("phone", booking["phone"]),
        )

    ok, failure = start_payment(
        booking, amount, phone, "balance", f"{BRAND} balance {reference}"
    )
    if not ok:
        return render_balance_page(
            booking,
            amount=amount,
            error=failure,
            code=502,
            phone_default=request.form.get("phone", booking["phone"]),
        )
    return redirect(url_for("pay_waiting", reference=reference), code=303)


@app.route("/pay/<reference>/balance/card", methods=["POST"])
def pay_balance_card(reference):
    """Send the guest to Paystack for the rest of the trip."""
    booking = fetch_booking(reference)
    context = payment_context(booking)
    if not context["deposit_paid"] or context["balance_paid"]:
        return redirect(url_for("pay", reference=reference))

    amount = context["balance"]
    if not amount:
        return render_balance_page(
            booking, error="There's no balance left to pay on this booking.", code=400
        )
    if not paystack_ready():
        return render_balance_page(
            booking, error="Card payment isn't switched on yet.", code=400
        )

    ok, result = start_card_payment(
        booking,
        amount,
        "balance",
        public_url(url_for("pay_card_return", reference=reference)),
    )
    if not ok:
        return render_balance_page(booking, error=result, code=502)
    return redirect(result, code=303)


@app.route("/pay/<reference>/waiting")
def pay_waiting(reference):
    booking = fetch_booking(reference)
    attempt = get_db().execute(
        "SELECT * FROM site_payment WHERE reference = ? ORDER BY id DESC LIMIT 1",
        (reference,),
    ).fetchone()
    if attempt is None:
        return redirect(url_for("pay", reference=reference))
    return render_template(
        "pay_wait.html",
        booking=booking,
        attempt=attempt,
        demo=attempt["mode"] == "demo",
    )


def _minor_from_mpesa(amount):
    """A callback ``Amount`` in shillings → integer cents, or None if unusable."""
    if amount is None or amount == "":
        return None
    try:
        return int((Decimal(str(amount)) * 100).quantize(Decimal("1")))
    except (ArithmeticError, TypeError, ValueError):
        return None


def record_reconciliation_item(
    *, reference, payment_id, provider_txn_id, amount_minor, expected_minor,
    fx_rate_id=None, fx_rate=None, reason="AMOUNT_MISMATCH", notes=None,
):
    """Keep money that arrived but does not match the ask, for a human to settle.

    Idempotent on (provider, provider_txn_id): a Daraja callback retried three
    times produces one item, not three.
    """
    db = get_db()
    db.execute(
        """
        INSERT INTO reconciliation_item (
            provider, provider_txn_id, account_reference, booking_reference,
            matched_booking_id, payment_id, amount_minor, expected_minor,
            currency, fx_rate_id, fx_rate, reason, status, notes
        ) VALUES (
            'MPESA_STK', ?, ?, ?,
            (SELECT id FROM booking WHERE reference = ?), ?, ?, ?,
            'KES', ?::uuid, ?, ?, 'OPEN', ?
        )
        ON CONFLICT (provider, provider_txn_id) DO NOTHING
        """,
        (
            provider_txn_id,
            reference,
            reference,
            reference,
            payment_id,
            amount_minor,
            expected_minor,
            fx_rate_id,
            fx_rate,
            reason,
            notes,
        ),
    )
    db.commit()


def mark_paid(
    reference, payment_id, receipt, result_code="0", result_desc="Success",
    paid_amount=None,
):
    now = datetime.now().isoformat(timespec="seconds")
    db = get_db()

    # Safaricom's callback and our status polling can both land. Only the first
    # one should update the booking and alert the team.
    existing = db.execute(
        "SELECT status, amount, phone, purpose, fx_rate_id, fx_rate "
        "FROM site_payment WHERE id = ?",
        (payment_id,),
    ).fetchone()
    current = site_bookings.find(db, reference)
    if existing is None or current is None:
        return

    purpose = existing["purpose"] or "deposit"
    settled = (
        current["deposit_status"] == "paid"
        if purpose == "deposit"
        else current["balance_status"] == "paid"
    )
    if existing["status"] == "paid" or settled:
        app.logger.info("%s for %s already marked paid, skipping", purpose, reference)
        return

    # §4.7: the callback's Amount is what actually left the customer's phone. A
    # USD-priced booking is collected in shillings at a fixed rate, so the two
    # figures should agree; ±2% covers rounding and operator error. Outside
    # that the money is still accepted — never bounce money a customer really
    # sent — and the difference becomes a reconciliation item.
    expected_minor = int(existing["amount"]) * 100
    paid_minor = _minor_from_mpesa(paid_amount)
    mismatch = (
        paid_minor is not None
        and abs(paid_minor - expected_minor) * 100 > expected_minor * 2
    )

    db.execute(
        """
        UPDATE site_payment SET status = 'paid', receipt = ?, result_code = ?,
            result_desc = ?, updated_at = ? WHERE id = ?
        """,
        (receipt, str(result_code), result_desc, now, payment_id),
    )

    stamp = datetime.now().strftime("%d %b %Y, %H:%M")
    amount_text = f"KES {existing['amount']:,.0f}"
    auto_note = f"{stamp} — Confirmed: {purpose} paid ({amount_text}, " + (
        f"receipt {receipt})" if receipt else "receipt pending)")
    if mismatch:
        auto_note += (
            f" — AMOUNT MISMATCH: received KES {paid_minor / 100:,.2f}, "
            f"expected KES {expected_minor / 100:,.2f}"
        )
    previous_notes = current["team_notes"] or ""
    combined_notes = auto_note + ("\n" + previous_notes if previous_notes else "")

    if purpose == "deposit":
        site_bookings.update(
            db,
            reference,
            deposit_status="paid",
            mpesa_receipt=receipt,
            deposit_kes=current["deposit_kes"] or existing["amount"],
            status="confirmed",
            team_notes=combined_notes,
            last_contacted=now,
        )
    else:
        site_bookings.update(
            db,
            reference,
            balance_status="paid",
            balance_receipt=receipt,
            team_notes=combined_notes,
            last_contacted=now,
        )
    db.commit()
    app.logger.info("%s paid for %s, receipt %s", purpose, reference, receipt or "(none)")

    if mismatch:
        app.logger.warning(
            "Amount mismatch on %s: received %s minor, expected %s minor",
            reference, paid_minor, expected_minor,
        )
        record_reconciliation_item(
            reference=reference,
            payment_id=payment_id,
            provider_txn_id=receipt or f"payment-{payment_id}",
            amount_minor=paid_minor,
            expected_minor=expected_minor,
            fx_rate_id=existing["fx_rate_id"],
            fx_rate=existing["fx_rate"],
            notes=(
                f"{purpose.title()} payment {reference}: M-Pesa sent "
                f"KES {paid_minor / 100:,.2f} against KES {expected_minor / 100:,.2f} due. "
                + ("Overpayment." if paid_minor > expected_minor else "Shortfall.")
            ),
        )

    send_deposit_email(
        reference, existing["amount"], receipt, existing["phone"], purpose=purpose
    )
    # The receipt is the guest's proof we took the money. If it does not go out
    # now the payment keeps that fact, and the cron job tries again until it does.
    notes: list[str] = []
    delivered = send_customer_receipt(
        reference,
        existing["amount"],
        receipt,
        existing["phone"],
        purpose=purpose,
        notes=notes,
    )
    record_receipt(db, payment_id, delivered, " ".join(notes))
    db.commit()


# -------------------------------------------------- receipts still to be sent
# A payment is the money; the receipt is the guest's proof of it. Gmail being
# down, a wrong app password or a rate limit must not leave a payment without
# its receipt, so a failed receipt is kept on the payment and tried again by
# the cron job on a widening gap, until it goes out.

RECEIPT_BACKOFF_MINUTES = (10, 20, 40, 80, 160, 320)


def pending_receipts(db, limit: int = 25) -> list[dict]:
    """Paid payments whose receipt has not reached the guest yet."""
    return db.execute(
        """
        SELECT id, reference, amount, receipt, phone, purpose,
               receipt_attempts, receipt_last_try, receipt_error
          FROM site_payment
         WHERE status = 'paid' AND NOT receipt_sent
         ORDER BY id
         LIMIT ?
        """,
        (limit,),
    ).fetchall()


def receipt_wait(attempts) -> timedelta:
    """How long to leave a failed receipt alone before trying it again."""
    index = min(max(int(attempts or 0) - 1, 0), len(RECEIPT_BACKOFF_MINUTES) - 1)
    return timedelta(minutes=RECEIPT_BACKOFF_MINUTES[index])


def record_receipt(db, payment_id, sent: bool, why: str = "") -> None:
    """Count the try, and remember it went out or why it did not."""
    if sent:
        db.execute(
            "UPDATE site_payment SET receipt_sent = TRUE, "
            "receipt_attempts = receipt_attempts + 1, receipt_last_try = now(), "
            "receipt_error = '', updated_at = now() WHERE id = ?",
            (payment_id,),
        )
    else:
        db.execute(
            "UPDATE site_payment SET receipt_attempts = receipt_attempts + 1, "
            "receipt_last_try = now(), receipt_error = ?, updated_at = now() "
            "WHERE id = ?",
            ((why or "the mail server did not accept it")[:300], payment_id),
        )


def run_receipt_retry(force: bool = False, limit: int = 25):
    """Send every receipt that is still waiting. Returns (sent, still waiting).

    Safe to re-run: a receipt is tried again only once its gap has passed, and
    never once it has gone. ``force`` ignores the gap — that is the button on
    the dashboard, for when the office has just fixed the mail settings.
    """
    sent = waiting = 0
    with app.app_context():
        db = get_db()
        now = datetime.now(timezone.utc)
        for row in pending_receipts(db, limit=limit):
            last = row["receipt_last_try"]
            if (
                not force
                and last is not None
                and now - last < receipt_wait(row["receipt_attempts"])
            ):
                waiting += 1
                continue
            notes: list[str] = []
            delivered = send_customer_receipt(
                row["reference"],
                row["amount"],
                row["receipt"],
                row["phone"],
                purpose=row["purpose"] or "deposit",
                notes=notes,
            )
            record_receipt(db, row["id"], delivered, " ".join(notes))
            db.commit()
            if delivered:
                sent += 1
                app.logger.info(
                    "Receipt for %s sent on retry %s",
                    row["reference"],
                    row["receipt_attempts"] + 1,
                )
            else:
                waiting += 1
                app.logger.warning(
                    "Receipt for %s still not sent after %s try/tries — %s",
                    row["reference"],
                    row["receipt_attempts"] + 1,
                    " ".join(notes) or "no reason given",
                )
    return sent, waiting


@app.route("/admin/receipts", methods=["POST"])
def admin_receipts_retry():
    """Try the waiting receipts now, without waiting for the cron gap."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    sent, waiting = run_receipt_retry(force=True)
    if sent:
        flash_message = (
            f"{sent} receipt{'s' if sent != 1 else ''} sent now"
            + (f", {waiting} still waiting." if waiting else ".")
        )
    elif waiting:
        flash_message = (
            f"Still not sent — {waiting} receipt{'s' if waiting != 1 else ''} "
            "waiting. The reason is on each row below."
        )
    else:
        flash_message = "No receipts are waiting — every payment has its receipt."
    return redirect(
        url_for("admin", key=key, saved=flash_message), code=303
    )


@app.route("/pay/<reference>/status")
def pay_status(reference):
    """Polled by the waiting page; also settles demo payments."""
    attempt = get_db().execute(
        "SELECT * FROM site_payment WHERE reference = ? ORDER BY id DESC LIMIT 1",
        (reference,),
    ).fetchone()
    if attempt is None:
        return {"status": "none", "message": "No payment started yet."}

    label = "Deposit" if (attempt["purpose"] or "deposit") == "deposit" else "Balance"

    if attempt["status"] == "paid":
        return {
            "status": "paid",
            "receipt": attempt["receipt"],
            "message": f"{label} received. Asante sana!",
        }
    if attempt["status"] == "failed":
        return {
            "status": "failed",
            "message": attempt["result_desc"] or "The payment was not completed.",
        }

    # Card payments settle on Paystack's page: ask Paystack, not Safaricom.
    if attempt["mode"] == "card":
        settle_card_payment(attempt["checkout_request_id"])
        attempt = get_db().execute(
            "SELECT * FROM site_payment WHERE id = ?", (attempt["id"],)
        ).fetchone()
        if attempt["status"] == "paid":
            return {
                "status": "paid",
                "receipt": attempt["receipt"],
                "message": f"{label} received. Asante sana!",
            }
        if attempt["status"] == "failed":
            return {
                "status": "failed",
                "message": attempt["result_desc"]
                or "The card payment was not completed.",
            }
        return {
            "status": "pending",
            "message": "Waiting for the card payment to confirm…",
        }

    # Demo mode: approve after a few seconds so the flow can be seen.
    if attempt["mode"] == "demo":
        started = attempt["created_at"]
        if isinstance(started, str):
            started = datetime.fromisoformat(started)
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - started).total_seconds() >= 6:
            receipt = "DEMO" + str(attempt["id"]).zfill(4)
            mark_paid(reference, attempt["id"], receipt)
            return {
                "status": "paid",
                "receipt": receipt,
                "message": "Test payment approved.",
            }
        return {"status": "pending", "message": "Waiting for the test confirmation…"}

    # Live mode: ask Safaricom what happened.
    try:
        result = mpesa_query(attempt["checkout_request_id"])
    except Exception as exc:  # noqa: BLE001
        app.logger.error("M-Pesa query failed for %s: %s", reference, exc)
        return {"status": "pending", "message": "Checking with M-Pesa…"}

    code = str(result.get("ResultCode", ""))
    if code == "0":
        mark_paid(
            reference,
            attempt["id"],
            attempt["receipt"] or "",
            code,
            result.get("ResultDesc", "Success"),
        )
        return {
            "status": "paid",
            "receipt": attempt["receipt"],
            "message": f"{label} received.",
        }
    if code in ("1032", "1037", "1", "2001"):
        db = get_db()
        db.execute(
            "UPDATE site_payment SET status = 'failed', result_code = ?, result_desc = ?, "
            "updated_at = ? WHERE id = ?",
            (
                code,
                result.get("ResultDesc", "Cancelled"),
                datetime.now().isoformat(timespec="seconds"),
                attempt["id"],
            ),
        )
        db.commit()
        return {
            "status": "failed",
            "message": result.get("ResultDesc") or "The payment was cancelled.",
        }
    return {"status": "pending", "message": "Waiting for you to approve on your phone…"}


@app.route("/mpesa/callback", methods=["POST"])
def mpesa_callback():
    """Safaricom posts the final result here. Always answer 200 quickly."""
    payload = request.get_json(silent=True) or {}
    callback = (payload.get("Body") or {}).get("stkCallback") or {}
    checkout_id = callback.get("CheckoutRequestID")
    if not checkout_id:
        return jsonify(ResultCode=1, ResultDesc="Missing CheckoutRequestID")

    attempt = get_db().execute(
        "SELECT * FROM site_payment WHERE checkout_request_id = ? ORDER BY id DESC LIMIT 1",
        (checkout_id,),
    ).fetchone()
    if attempt is None:
        app.logger.warning("M-Pesa callback for unknown checkout %s", checkout_id)
        return jsonify(ResultCode=0, ResultDesc="Accepted")

    code = str(callback.get("ResultCode"))
    desc = callback.get("ResultDesc", "")
    if code == "0":
        items = {
            item.get("Name"): item.get("Value")
            for item in (callback.get("CallbackMetadata") or {}).get("Item", [])
        }
        mark_paid(
            attempt["reference"],
            attempt["id"],
            items.get("MpesaReceiptNumber", "") or attempt["receipt"] or "",
            code,
            desc,
            paid_amount=items.get("Amount"),
        )
    else:
        db = get_db()
        db.execute(
            "UPDATE site_payment SET status = 'failed', result_code = ?, result_desc = ?, "
            "updated_at = ? WHERE id = ?",
            (code, desc, datetime.now().isoformat(timespec="seconds"), attempt["id"]),
        )
        db.commit()
    return jsonify(ResultCode=0, ResultDesc="Accepted")


@app.route("/pay/<reference>/card", methods=["POST"])
def pay_card(reference):
    """Send the guest to Paystack's hosted card page."""
    booking = fetch_booking(reference)
    context = payment_context(booking)
    if context["deposit_paid"]:
        return redirect(url_for("pay", reference=reference))

    amount = context["deposit"]
    if not amount:
        return render_pay_page(
            booking,
            error="This booking needs a written quote before a deposit can be paid.",
            code=400,
        )
    if not paystack_ready():
        return render_pay_page(
            booking, error="Card payment isn't switched on yet.", code=400
        )

    ok, result = start_card_payment(
        booking,
        amount,
        "deposit",
        public_url(url_for("pay_card_return", reference=reference)),
    )
    if not ok:
        return render_pay_page(booking, error=result, code=502)
    return redirect(result, code=303)


@app.route("/pay/<reference>/card/return")
def pay_card_return(reference):
    """Where Paystack sends the guest after the card page."""
    fetch_booking(reference)
    provider_ref = (
        request.args.get("reference") or request.args.get("trxref") or ""
    ).strip()
    settle_card_payment(provider_ref)
    return redirect(url_for("pay", reference=reference), code=303)


@app.route("/payments/paystack", methods=["POST"])
def paystack_webhook():
    """Paystack's server telling us a card charge succeeded.

    The signature proves the call came from Paystack; the amount is still
    re-verified with their API inside settle_card_payment before any booking is
    marked paid, so a forged body cannot move a booking.
    """
    raw = request.get_data()
    supplied = request.headers.get("x-paystack-signature", "")
    expected = hmac.new(
        PAYSTACK_SECRET_KEY.encode(), raw, "sha512"
    ).hexdigest() if paystack_ready() else ""
    if not expected or not hmac.compare_digest(expected, supplied):
        app.logger.warning("Paystack webhook with a bad signature was ignored")
        return jsonify(status="ignored"), 401

    event = request.get_json(silent=True) or {}
    data = event.get("data") or {}
    if event.get("event") == "charge.success":
        settle_card_payment(str(data.get("reference") or ""))
        return jsonify(status="ok")
    return jsonify(status="ignored"), 200


def admin_key_ok(key):
    return bool(key) and hmac.compare_digest(key, ADMIN_KEY)


def safe_next(target, fallback=None):
    """Only follow a path on this site — never an off-site redirect target."""
    target = (target or "").strip()
    if not target.startswith("/") or target.startswith("//"):
        return fallback or url_for("admin")
    return target


TEAM_SESSION_KEY = "team_member"

# A posted photo nobody has looked at for this long shows up as outdated.
OUTDATED_PHOTO_DAYS = 90

SITE_ROOT = os.path.dirname(os.path.abspath(__file__))


def current_actor():
    """Who is signed in, or None.

    The access key in ``ADMIN_KEY`` is the owner. A named account is re-read on
    every request, so pausing one takes effect immediately instead of waiting
    for its browser session to expire.
    """
    if session.get("admin"):
        return {
            "owner": True,
            "id": None,
            "name": "Main admin",
            "email": "",
            "level": "owner",
            "permissions": team.permissions("owner"),
        }

    member_id = session.get(TEAM_SESSION_KEY)
    if not member_id:
        return None

    try:
        row = team.by_id(get_db(), member_id)
    except Exception:  # the database is down: treat as signed out
        return None
    if row is None or not row["is_active"]:
        session.pop(TEAM_SESSION_KEY, None)
        return None

    level = row["permission_level"]
    role = row["job_role"]
    return {
        "owner": False,
        "id": row["id"],
        "name": row["full_name"] or row["email"],
        "email": row["email"],
        "level": level,
        "role": role,
        "permissions": team.permissions(level, role),
    }


def can(action):
    """Whether the signed-in person may do this one thing."""
    actor = current_actor()
    if actor is None:
        return False
    return bool(actor["owner"]) or action in actor["permissions"]


def require_permission(action):
    """Sign-in, then this capability — otherwise stop with a 403 page."""
    denied = require_admin()
    if denied is not None:
        return denied
    if not can(action):
        abort(403)
    return None


def guest_email_visible() -> bool:
    """Whether this person may see a guest's email address.

    The crew on the road work from a phone number, so the address is left out
    for them entirely rather than hidden on the page.
    """
    actor = current_actor()
    if actor is None:
        return False
    if actor["owner"]:
        return True
    return actor.get("role") not in team.PHONE_ONLY_ROLES


def require_admin():
    """Let signed-in staff through; otherwise send them to the sign-in page.

    A valid ``?key=`` link still works — that is how older bookmarks and the
    reminder emails point here — and it signs the browser in, so the key does
    not have to stay in the address bar afterwards.
    """
    supplied = (request.values.get("key") or "").strip()
    if supplied and admin_key_ok(supplied):
        session["admin"] = True
        session.pop(TEAM_SESSION_KEY, None)
        session.permanent = True
        _start_visit(None, "Main admin (access key)")
        return None
    if current_actor() is not None:
        return None

    if request.method == "GET":
        target = request.full_path if request.query_string else request.path
    else:
        target = url_for("admin")
    return redirect(url_for("admin_login", next=target), code=303)


def _visitor_ip():
    """The address the visit really came from, not the tunnel's edge server."""
    forwarded = request.headers.get("X-Forwarded-For") or ""
    return (forwarded.split(",")[0].strip() or request.remote_addr or "")[:80]


def _start_visit(user_id, label):
    """Open an activity visit for this browser, so the owner can read it later.

    A report is never worth losing a sign-in over: if the database refuses the
    row, the person still gets in and only the record is missing.
    """
    try:
        visit_key = session.get("audit_key") or secrets.token_hex(16)
        session["audit_key"] = visit_key
        conn = site_db.connect()
        try:
            previous = session.get("audit_id")
            if previous:
                audit.end(conn, int(previous))
            session["audit_id"] = audit.start(
                conn,
                session_key=visit_key,
                user_id=user_id,
                label=label,
                ip=_visitor_ip(),
            )
            session["audit_user"] = user_id
            session["audit_label"] = label
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - the sign-in matters more than the log
        app.logger.warning("Could not open an activity visit: %s", exc)


def _close_visit():
    """Close the visit when somebody signs out, so its length is final."""
    session_id = session.pop("audit_id", None)
    session.pop("audit_user", None)
    session.pop("audit_label", None)
    if not session_id:
        return
    try:
        conn = site_db.connect()
        try:
            audit.end(conn, int(session_id))
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        app.logger.warning("Could not close an activity visit: %s", exc)


@app.after_request
def _record_visit(response):
    """Keep the visit's clock running, and note every change it made.

    This uses its own connection on purpose: the request's own transaction is
    finished, and a booking form that failed must not take the record with it.
    """
    session_id = session.get("audit_id")
    if not session_id or request.endpoint in audit.QUIET_ENDPOINTS:
        return response
    try:
        conn = site_db.connect()
        try:
            audit.heartbeat(conn, int(session_id))
            label = audit.WRITE_LABELS.get(request.endpoint)
            if label and request.method in ("POST", "PUT", "PATCH", "DELETE"):
                detail = ""
                if request.view_args and request.view_args.get("reference"):
                    detail = str(request.view_args["reference"])
                chosen = (request.form.get("action") or "").strip()
                if chosen:
                    detail = f"{detail} · {chosen}".strip(" ·")
                audit.note(
                    conn,
                    int(session_id),
                    user_id=session.get("audit_user"),
                    label=session.get("audit_label") or "Unknown",
                    action=label,
                    detail=detail,
                    ip=_visitor_ip(),
                )
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - a report must never break a page
        app.logger.warning("Activity not recorded: %s", exc)
    return response


def _throttle_key():
    """Where wrong passwords are counted: this connection, not an account name."""
    return ("ip:" + (_visitor_ip() or "unknown"))[:80]


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    """One password box: the password itself says who you are and what you may do.

    The access key in ``ADMIN_KEY`` signs in as the owner with every permission.
    Any team member's own password signs in as that person, carrying the level
    and job already saved on their account. The form never asks which account
    you are, so it gives a guesser nothing to work from.
    """
    if request.method == "POST":
        target = safe_next(request.form.get("next"))
        password = (request.form.get("password") or "").strip()
        db = get_db()
        throttle = _throttle_key()
        wait = team.lock_minutes(db, throttle)
        if wait:
            db.commit()
            app.logger.warning("Locked team sign-in from %s", request.remote_addr)
            return (
                render_template(
                    "admin_login.html",
                    error=(
                        "Too many wrong passwords from this connection. Try again "
                        f"in about {wait} minute{'s' if wait != 1 else ''}."
                    ),
                    next=request.form.get("next") or "",
                ),
                429,
            )

        if admin_key_ok(password):
            session["admin"] = True
            session.pop(TEAM_SESSION_KEY, None)
            session.permanent = True
            _start_visit(None, "Main admin (access key)")
            app.logger.info("Main admin sign-in from %s", request.remote_addr)
            return redirect(target, code=303)

        member = team.by_password(db, password)
        if member is not None:
            team.forget_failures(db, throttle)
            db.commit()
            session[TEAM_SESSION_KEY] = member["id"]
            session.pop("admin", None)
            session.permanent = True
            _start_visit(member["id"], member["full_name"] or member["email"])
            app.logger.info(
                "Team member %s signed in from %s", member["email"], request.remote_addr
            )
            return redirect(target, code=303)

        tries = team.note_failure(db, throttle)
        db.commit()
        app.logger.warning(
            "Failed team sign-in from %s (%s tries left)", request.remote_addr, tries
        )
        if tries <= 0:
            error = (
                "Too many wrong passwords. This connection now rests for "
                f"{team.SIGN_IN_LOCK_MINUTES} minutes."
            )
        else:
            error = "That password is not recognised."
            if tries == 1:
                error += (
                    " One more wrong password and this connection rests for "
                    f"{team.SIGN_IN_LOCK_MINUTES} minutes."
                )
        return (
            render_template(
                "admin_login.html", error=error, next=request.form.get("next") or ""
            ),
            401,
        )

    if current_actor() is not None:
        return redirect(url_for("admin"), code=303)
    return render_template(
        "admin_login.html", error=None, next=request.args.get("next", "")
    )


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    """Forget this browser's team session."""
    _close_visit()
    session.pop("admin", None)
    session.pop(TEAM_SESSION_KEY, None)
    return redirect(url_for("home"), code=303)


# --------------------------------------------------------------- hotel partners
# A hotel signs in here, not at /admin. Nothing in this section reads a hotel id
# from the browser: it always comes from the session and is re-checked against
# the database on every request, so a signed-out or suspended hotel cannot keep
# looking at its old page.
HOTEL_SESSION_KEY = "hotel_user_id"


def current_hotel():
    """The signed-in hotel account, or None."""
    user_id = session.get(HOTEL_SESSION_KEY)
    if not user_id:
        return None
    try:
        user = hotel_portal.by_id(get_db(), user_id)
    except site_db.StoreUnavailable:
        return None
    if user is None or not user["is_active"] or user["hotel_status"] == "suspended":
        session.pop(HOTEL_SESSION_KEY, None)
        return None
    return user


def require_hotel():
    """Send a hotel to its own sign-in page if it is not signed in."""
    if current_hotel() is not None:
        return None
    return redirect(url_for("partner_login", next=request.path), code=303)


def _send_hotel_invite(hotel, link):
    """Email the invite link. Returns True when it was handed to the server."""
    settings = smtp_settings()
    subject = f"Your XpressTours hotel account — {hotel['name']}"
    text = "\n".join(
        [
            f"Hello {hotel['contact_name'] or hotel['name']},",
            "",
            "XpressTours has set up a hotel account for you. It shows only your",
            "own arrivals, the commission on each stay, and your weekly statement.",
            "",
            "Set your password here (the link works once and expires in 7 days):",
            link,
            "",
            f"Your agreed commission is {float(hotel['commission_pct']) * 100:g}% of the",
            "accommodation on each booking. Guests pay XpressTours; we remit the rest",
            "after the stay, on the weekly statement.",
            "",
            "If you were not expecting this, reply to this email and we will close it.",
            "",
            "XpressTours",
        ]
    )
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = hotel["contact_email"]
    message.set_content(text)
    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001 - the link is shown on screen anyway
        app.logger.warning("Hotel invite to %s failed: %s", hotel["contact_email"], exc)
        return False
    app.logger.info("Hotel invite emailed to %s", hotel["contact_email"])
    return True


@app.route("/partners/login", methods=["GET", "POST"])
def partner_login():
    """Email and password for a hotel account."""
    target = safe_next(request.values.get("next"), url_for("partner_home"))
    if target.startswith("/admin"):
        target = url_for("partner_home")
    if current_hotel() is not None:
        return redirect(target, code=303)

    error = None
    if request.method == "POST":
        db = get_db()
        email = (request.form.get("email") or "").strip()
        password = request.form.get("password") or ""
        wait = hotel_portal.lock_minutes(db, email)
        if wait:
            db.commit()
            error = (
                "Too many wrong passwords from this account. Try again in about "
                f"{wait} minute{'s' if wait != 1 else ''}."
            )
            return render_template("partner_login.html", error=error, next=target), 429

        user = hotel_portal.authenticate(db, email, password)
        if user is not None and not user["is_active"]:
            db.commit()
            error = "This account has been closed. Call the office and we will reopen it."
        elif user is not None and user["hotel_status"] == "suspended":
            db.commit()
            error = "This hotel account is paused. Call the office to sort it out."
        elif user is not None:
            hotel_portal.forget_failures(db, email)
            db.commit()
            session[HOTEL_SESSION_KEY] = str(user["id"])
            session.permanent = True
            return redirect(target, code=303)
        else:
            hotel_portal.note_failure(db, email)
            db.commit()
            error = "That email and password do not match an account."
        return render_template("partner_login.html", error=error, next=target), 401

    return render_template("partner_login.html", error=None, next=target)


@app.route("/partners/logout", methods=["POST"])
def partner_logout():
    session.pop(HOTEL_SESSION_KEY, None)
    return redirect(url_for("partner_login"), code=303)


@app.route("/partners/join/<token>", methods=["GET", "POST"])
def partner_join(token):
    """Set the password from an invite link, then sign in."""
    db = get_db()
    user = hotel_portal.by_invite(db, token)
    db.commit()
    if user is None:
        return (
            render_template(
                "partner_join.html",
                user=None,
                error="That link has expired or has already been used. Ask us for a new one.",
            ),
            410,
        )

    error = None
    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        password = request.form.get("password") or ""
        again = request.form.get("password_again") or ""
        problem = hotel_portal.password_problem(password)
        if len(full_name) < 2:
            error = "Please give the name we should use when we write to you."
        elif problem:
            error = problem
        elif password != again:
            error = "The two passwords do not match."
        else:
            member = hotel_portal.accept_invite(db, token, full_name, password)
            db.commit()
            if member is None:
                error = "That link has just expired. Ask us for a new one."
            else:
                session[HOTEL_SESSION_KEY] = str(member["id"])
                session.permanent = True
                app.logger.info("Hotel %s set its password", user["hotel_name"])
                return redirect(url_for("partner_home"), code=303)
        return render_template("partner_join.html", user=user, error=error), 400

    return render_template("partner_join.html", user=user, error=None)


@app.route("/partners")
def partner_home():
    denied = require_hotel()
    if denied is not None:
        return denied
    user = current_hotel()
    db = get_db()
    totals = hotel_portal.totals_for(db, user["hotel_id"])
    if HOTEL_PORTAL_BOOKINGS_ENABLED:
        nights = hotel_portal.arrivals(db, user["hotel_id"], days=21)
        recent = hotel_portal.stays(db, user["hotel_id"], limit=15)
        weeks = hotel_portal.statement_weeks(db, user["hotel_id"], limit=6)
    else:
        # Not launched: nothing about guests or money is read, let alone shown.
        nights, recent, weeks = [], [], []
    db.commit()
    return render_template(
        "partner.html",
        hotel=user,
        totals=totals,
        arrivals=nights,
        recent=recent,
        weeks=weeks,
        show_bookings=HOTEL_PORTAL_BOOKINGS_ENABLED,
        week_label=hotel_portal.week_label,
        money=hotel_portal.money,
    )


@app.route("/partners/statement/<week>")
def partner_statement(week):
    denied = require_hotel()
    if denied is not None:
        return denied
    if not HOTEL_PORTAL_BOOKINGS_ENABLED:
        # A saved or emailed link must not open a statement before launch.
        return redirect(url_for("partner_home"), code=303)
    day = valid_date(week)
    if day is None:
        abort(404)
    user = current_hotel()
    db = get_db()
    rows = hotel_portal.statement(db, user["hotel_id"], day)
    db.commit()
    if not rows:
        abort(404)
    gross = sum(int(row["gross_minor"]) for row in rows if row["status"] != "void")
    commission = sum(int(row["commission_minor"]) for row in rows if row["status"] != "void")
    net = sum(int(row["net_minor"]) for row in rows if row["status"] != "void")
    return render_template(
        "partner_statement.html",
        hotel=user,
        rows=rows,
        week=day,
        label=hotel_portal.week_label(day),
        gross=gross,
        commission=commission,
        net=net,
        money=hotel_portal.money,
    )


def _shillings(value):
    """A price a hotel typed, as minor units. None when it is not a figure."""
    text = str(value or "").replace(",", "").replace(" ", "").strip()
    if not text:
        return None
    try:
        amount = float(text)
    except ValueError:
        return None
    if amount <= 0 or amount > 100_000_000:
        return None
    return int(round(amount * 100))


@app.route("/partners/offers", methods=["GET", "POST"])
def partner_offers():
    """Where a hotel posts what it offers, its own rate, and its photos.

    The hotel never types the guest price. It gives the rate it must receive and
    the website adds our commission on top, so the price the guest sees always
    has the commission inside it.
    """
    denied = require_hotel()
    if denied is not None:
        return denied
    hotel = current_hotel()
    db = get_db()
    error = None

    if request.method == "POST":
        action = (request.form.get("action") or "offer").strip()
        if action == "photo":
            try:
                hotel_portal.add_photo(
                    db,
                    hotel["hotel_id"],
                    request.files.get("image"),
                    offer_id=(request.form.get("offer_id") or "").strip(),
                    caption=request.form.get("caption") or "",
                )
                db.commit()
                return redirect(url_for("partner_offers", saved="photo"), code=303)
            except photos.PhotoError as exc:
                db.rollback()
                error = str(exc)
        else:
            net = _shillings(request.form.get("net"))
            if net is None:
                db.rollback()
                error = "Give the rate you must receive per night, in figures."
            else:
                saved = hotel_portal.save_offer(
                    db,
                    hotel["hotel_id"],
                    offer_id=(request.form.get("offer_id") or "").strip() or None,
                    title=request.form.get("title") or "",
                    room_type=request.form.get("room_type") or "",
                    description=request.form.get("description") or "",
                    includes=request.form.get("includes") or "",
                    sleeps=request.form.get("sleeps") or 2,
                    net_minor=net,
                    currency=request.form.get("currency") or "KES",
                    is_active=bool(request.form.get("is_active")),
                )
                if saved is None:
                    db.rollback()
                    error = "Give the room a name, so guests know what it is."
                else:
                    db.commit()
                    return redirect(url_for("partner_offers", saved="offer"), code=303)

    listing = hotel_portal.offers(db, hotel["hotel_id"])
    gallery = hotel_portal.photos(db, hotel["hotel_id"])
    editing = None
    wanted = (request.args.get("edit") or "").strip()
    if wanted:
        editing = hotel_portal.offer(db, hotel["hotel_id"], wanted)
    db.commit()
    return render_template(
        "partner_offers.html",
        hotel=hotel,
        offers=listing,
        photos=gallery,
        editing=editing,
        error=error,
        saved=request.args.get("saved") or "",
        money=hotel_portal.money,
        client_price=hotel_portal.client_price,
    )


@app.route("/partners/offers/<offer_id>/visibility", methods=["POST"])
def partner_offer_visibility(offer_id):
    """Show or hide an offer on the website."""
    denied = require_hotel()
    if denied is not None:
        return denied
    hotel = current_hotel()
    db = get_db()
    visible = (request.form.get("visible") or "") == "1"
    if not hotel_portal.set_offer_visible(db, hotel["hotel_id"], offer_id, visible):
        db.rollback()
        abort(404)
    db.commit()
    return redirect(url_for("partner_offers"), code=303)


@app.route("/partners/offers/<offer_id>/delete", methods=["POST"])
def partner_offer_delete(offer_id):
    denied = require_hotel()
    if denied is not None:
        return denied
    hotel = current_hotel()
    db = get_db()
    if not hotel_portal.delete_offer(db, hotel["hotel_id"], offer_id):
        db.rollback()
        abort(404)
    db.commit()
    return redirect(url_for("partner_offers"), code=303)


@app.route("/partners/photos/<photo_id>/delete", methods=["POST"])
def partner_photo_delete(photo_id):
    denied = require_hotel()
    if denied is not None:
        return denied
    hotel = current_hotel()
    db = get_db()
    if hotel_portal.delete_photo(db, hotel["hotel_id"], photo_id) is None:
        db.rollback()
        abort(404)
    db.commit()
    return redirect(url_for("partner_offers"), code=303)


@app.route("/stays")
def hotel_stays():
    """Rooms our hotel partners have posted, at the price the guest pays."""
    offers = []
    hotels = []
    try:
        db = get_db()
        offers = hotel_portal.public_offers(db)
        # The hotels and camps we keep on the contacts list, with their own rate
        # and what the guest pays once our commission is added.
        hotels = suppliers.public_hotels(db)
        db.commit()
    except site_db.StoreUnavailable:
        app.logger.warning("Hotel offers unavailable")
    return render_template(
        "stays.html", offers=offers, hotels=hotels, money=hotel_portal.money
    )


@app.route("/stays/bnbs")
def bnb_stays():
    """Bed and breakfasts and short stays, with the rate each one publishes.

    The list is read from the contacts table, so a B&B added on the team page
    shows here without a code change; without a database it falls back to the
    list in bnbs.py rather than showing an empty page.
    """
    db = None
    try:
        db = get_db()
    except site_db.StoreUnavailable:
        db = None
    return render_template(
        "bnbs.html",
        groups=bnbs.grouped(db),
        checked=bnbs.CHECKED,
    )


@app.route("/admin/hotels", methods=["GET", "POST"])
def admin_hotels():
    """The hotel list, and where a new hotel account is created."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    db = get_db()
    error = None
    invite_link = None

    if request.method == "POST":
        if not can("team.manage"):
            abort(403)
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("contact_email") or "").strip()
        problem = hotel_portal.email_problem(hotel_portal.tidy_email(email))
        tier = (request.form.get("tier") or "standard").strip()
        try:
            typed = float(request.form.get("commission_pct") or "")
        except ValueError:
            typed = None
        # The tier is the percentage: Premium stores 15 even if the number box
        # was left showing Standard's 12.
        pct = hotel_portal.percentage_for(tier, typed) / 100
        if len(name) < 2:
            error = "Give the hotel its name as guests see it."
        elif problem:
            error = problem
        elif not 0 <= pct <= 0.5:
            error = "The percentage must be between 0 and 50."
        else:
            try:
                hotel = hotel_portal.create_partner(
                    db,
                    name=name,
                    contact_email=email,
                    area=(request.form.get("area") or "").strip(),
                    contact_name=(request.form.get("contact_name") or "").strip(),
                    phone=(request.form.get("phone") or "").strip(),
                    commission_pct=pct,
                    tier=tier if tier in hotel_portal.TIERS else "standard",
                )
                raw = hotel_portal.invite(db, hotel["id"])
                db.commit()
            except site_db.DatabaseError as exc:
                db.rollback()
                error = (
                    "A hotel with that email already exists."
                    if "duplicate" in str(exc).lower()
                    else "The hotel could not be saved just now."
                )
            else:
                if raw:
                    invite_link = url_for("partner_join", token=raw, _external=True)
                    _send_hotel_invite(hotel, invite_link)
                return redirect(url_for("admin_hotel", hotel_id=hotel["id"]), code=303)

    partners = hotel_portal.list_partners(db)
    db.commit()
    return render_template(
        "admin_hotels.html",
        partners=partners,
        error=error,
        invite_link=invite_link,
        tiers=hotel_portal.TIERS,
    )


def _send_supplier_invoice(invoice) -> tuple[bool, str]:
    """Email one invoice, with the PDF attached, to the supplier. Never raises."""
    settings = smtp_settings()
    if not invoice["supplier_email"]:
        return False, "this hotel has no email address on file"
    if not settings["user"] or not settings["password"]:
        return False, "SMTP_USER or SMTP_PASSWORD is empty in .env"
    if settings["password"].startswith("PASTE-"):
        return False, "SMTP_PASSWORD is still the placeholder in .env"

    currency = invoice["currency"] or "KES"
    text = "\n".join(
        [
            f"INVOICE {invoice['number']}",
            "",
            f"{invoice['supplier_name']}"
            + (f", {invoice['supplier_place']}" if invoice["supplier_place"] else ""),
            "",
            f"Booking: {invoice['booking_reference']}",
            f"Dates: {supplier_invoice.stay_period(invoice)}",
            f"{'Service' if invoice['cost_id'] else 'Stay'}: {invoice['description']}",
            f"Guests: {invoice['guests'] or 'see booking'}",
            "",
            f"Accommodation charged to the guest: "
            f"{supplier_invoice.money(invoice['gross_minor'], currency)}",
            f"XpressTours commission at "
            f"{float(invoice['commission_pct'] or 0) * 100:g}%: "
            f"{supplier_invoice.money(invoice['commission_minor'], currency)}",
            f"Net payable to you: "
            f"{supplier_invoice.money(invoice['net_minor'], currency)}",
            "",
            "The same figures are on the attached PDF, which is the invoice "
            "itself. We pay in the weekly run after check-out, with the "
            "statement that matches it.",
            "",
            "If anything does not match your own record of the stay, reply "
            "before the payout run and we will correct it.",
            "",
            "XpressTours · Langata Carnivore, Nairobi · +254 793 847 917",
            "calitoshots@gmail.com",
        ]
    )

    message = EmailMessage()
    message["Subject"] = (
        f"Invoice {invoice['number']} — {invoice['supplier_name']} — "
        f"booking {invoice['booking_reference']}"
    )
    message["From"] = settings["sender"]
    message["To"] = invoice["supplier_email"]
    message["Date"] = formatdate(localtime=True)
    message.set_content(text)
    message.add_attachment(
        supplier_invoice.pdf(invoice),
        maintype="application",
        subtype="pdf",
        filename=supplier_invoice.filename(invoice),
    )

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
    except Exception as exc:  # noqa: BLE001 - the office needs to read the reason
        return False, f"could not send via {settings['host']}:{settings['port']} — {exc}"

    return True, ""


@app.route("/admin/hotels/<hotel_id>", methods=["GET", "POST"])
def admin_hotel(hotel_id):
    """One hotel: its terms, its login, its trips, and paying its weeks."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    db = get_db()
    hotel = hotel_portal.get(db, hotel_id)
    if hotel is None:
        db.commit()
        abort(404)

    error = None
    invite_link = None
    notice = None
    if request.method == "POST":
        if not can("team.manage"):
            abort(403)
        action = request.form.get("action") or "save"
        if action == "invite":
            raw = hotel_portal.invite(db, hotel_id)
            db.commit()
            if raw:
                invite_link = url_for("partner_join", token=raw, _external=True)
                _send_hotel_invite(hotel, invite_link)
                notice = "Invite link created. It expires in 7 days and works once."
        elif action == "backfill":
            written = hotel_portal.backfill(db, hotel_id)
            db.commit()
            notice = f"{written} existing booking(s) priced into the hotel ledger."
        elif action in ("void_stay", "restore_stay"):
            result = hotel_portal.set_stay_status(
                db,
                hotel_id,
                (request.form.get("stay_id") or "").strip(),
                "void" if action == "void_stay" else "due",
                reason=(request.form.get("reason") or "").strip()
                or "cancelled or refunded",
            )
            if result is None:
                db.rollback()
                error = "That stay is not this hotel's, or has gone."
            elif result.get("blocked"):
                db.rollback()
                error = (
                    "That week has already been paid out. Voiding it here would hide "
                    "money that has left the account — settle it with the hotel instead."
                )
            else:
                db.commit()
                notice = (
                    "Stay voided — it is no longer owed."
                    if action == "void_stay"
                    else "Stay put back — it is owed again."
                )
        elif action in ("invoice", "resend_invoice"):
            stay_id = (request.form.get("stay_id") or "").strip()
            stay = next(
                (row for row in hotel_portal.stays(db, hotel_id, limit=500)
                 if str(row["id"]) == stay_id),
                None,
            )
            if stay is None:
                error = "That stay is not this hotel's, or has gone."
            else:
                invoice = supplier_invoice.issue(db, stay, hotel)
                gaps = supplier_invoice.missing_details(invoice)
                if gaps:
                    db.commit()
                    error = (
                        f"Invoice {invoice['number']} is ready but cannot be emailed "
                        f"yet — it still needs {', '.join(gaps)}."
                    )
                else:
                    sent, why = _send_supplier_invoice(invoice)
                    supplier_invoice.mark_sent(db, invoice["id"], "" if sent else why)
                    if sent:
                        notice = (
                            f"Invoice {invoice['number']} emailed to "
                            f"{invoice['supplier_email']} — "
                            f"{supplier_invoice.money(invoice['net_minor'], invoice['currency'])} "
                            "net payable."
                        )
                    else:
                        error = (
                            f"Invoice {invoice['number']} is saved but was not "
                            f"emailed — {why}. You can send it again below."
                        )
        elif action == "mark_paid":
            week = valid_date(request.form.get("week"))
            if week is None:
                error = "Pick the week you paid."
            else:
                changed = hotel_portal.mark_paid(
                    db, hotel_id, week, request.form.get("payout_reference") or ""
                )
                db.commit()
                notice = f"{changed} stay(s) marked paid for the week of {week}."
        else:
            tier = (request.form.get("tier") or hotel["tier"]).strip()
            try:
                typed = float(request.form.get("commission_pct") or "")
            except ValueError:
                typed = None
            # Same rule as the create form: the tier decides the percentage.
            pct = hotel_portal.percentage_for(tier, typed) / 100
            status = request.form.get("status") or "invited"
            hotel_portal.update_partner(
                db,
                hotel_id,
                name=(request.form.get("name") or hotel["name"]).strip(),
                area=(request.form.get("area") or "").strip(),
                contact_name=(request.form.get("contact_name") or "").strip(),
                contact_email=(request.form.get("contact_email") or hotel["contact_email"]).strip(),
                phone=(request.form.get("phone") or "").strip(),
                commission_pct=max(0.0, min(pct, 0.5)),
                tier=tier if tier in hotel_portal.TIERS else hotel["tier"],
                status=status if status in hotel_portal.STATUSES else hotel["status"],
                notes=(request.form.get("notes") or "").strip(),
            )
            codes = request.form.getlist("variants")
            hotel_portal.set_variants(db, hotel_id, codes)
            db.commit()
            notice = "Saved."

        hotel = hotel_portal.get(db, hotel_id)

    trips = hotel_portal.variants(db, hotel_id)
    rows = hotel_portal.stays(db, hotel_id, limit=200)
    invoices = supplier_invoice.for_hotel(db, hotel_id)
    weeks = hotel_portal.statement_weeks(db, hotel_id, limit=26)
    login = db.execute(
        "SELECT email, password_hash IS NOT NULL AS ready, last_login_at "
        "FROM hotel_user WHERE hotel_id = ? ORDER BY created_at LIMIT 1",
        (hotel_id,),
    ).fetchone()
    db.commit()
    return render_template(
        "admin_hotel.html",
        hotel=hotel,
        trips=trips,
        rows=rows,
        weeks=weeks,
        invoices=invoices,
        login=login,
        error=error,
        notice=notice,
        invite_link=invite_link,
        tiers=hotel_portal.TIERS,
        statuses=hotel_portal.STATUSES,
        packages=PACKAGES,
        week_label=hotel_portal.week_label,
        money=hotel_portal.money,
    )


def valid_date(value):
    """Accept only a real YYYY-MM-DD date, otherwise ignore the filter."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


@app.route("/admin")
def admin():
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")

    wanted = request.args.get("status", "")
    if wanted not in STATUS_LABELS:
        wanted = ""
    query = (request.args.get("q") or "").strip()
    date_from = valid_date(request.args.get("from", ""))
    date_to = valid_date(request.args.get("to", ""))

    db = get_db()
    rows = site_bookings.search(
        db,
        status=wanted,
        query=query,
        date_from=date_from,
        date_to=date_to,
    )
    # Who has booked with us before. Email is the customer identity, and the
    # phone number is the second clue: guests who come back with a new address
    # still use the same number.
    emails = {row["email"].lower() for row in rows}
    numbers = {customers.normalise_phone(row["phone"]) for row in rows}
    numbers.discard("")
    entries = site_bookings.history(db, emails, {number[-9:] for number in numbers})

    by_email: dict[str, list[dict]] = {}
    by_phone: dict[str, list[dict]] = {}
    for entry in entries:
        by_email.setdefault(entry["email"], []).append(entry)
        number = customers.normalise_phone(entry["contact_phone"] or "")
        if number:
            by_phone.setdefault(number, []).append(entry)

    for row in rows:
        address = row["email"].lower()
        number = customers.normalise_phone(row["phone"])
        related = {entry["reference"]: entry for entry in by_email.get(address, [])}
        if number:
            for entry in by_phone.get(number, []):
                related[entry["reference"]] = entry

        previous = [
            dict(entry)                      # a copy: the same entry can belong
            for entry in related.values()    # to several rows on this page
            if entry["reference"] != row["reference"]
            and entry["created_key"] < row["created_key"]
        ]
        previous.sort(key=lambda entry: entry["created_key"], reverse=True)
        for entry in previous:
            entry["same_email"] = entry["email"] == address
            entry["same_phone"] = bool(number) and (
                customers.normalise_phone(entry["contact_phone"] or "") == number
            )

        row["extras"], row["extras_day_total"] = priced_extras(row)
        _, row["extras_days"], extras_kes, extras_usd = extras_amounts(row)
        foreign = row["residency"] == "international"
        currency = "USD" if foreign else "KES"
        extras_money = extras_usd if foreign else extras_kes
        base_total = row["total_usd"] if foreign else row["total_kes"]
        row["extras_total_display"] = (
            _money(extras_money, currency) if row["extras"] else None
        )
        # The team looks at one number: what this guest owes in total, extras in.
        row["total_display"] = (
            _money(base_total + extras_money, currency) if base_total else None
        )
        live_deposit = deposit_due(row)
        paid_deposit = row["deposit_status"] == "paid" and row["deposit_kes"]
        row["deposit_display"] = (
            _money(row["deposit_kes"], "KES")
            if paid_deposit
            else (_money(live_deposit, "KES") if live_deposit else None)
        )
        balance = balance_due_kes(row)
        row["balance_display"] = (
            _money(balance, "KES")
            if paid_deposit and row["balance_status"] != "paid" and balance
            else None
        )
        row["previous"] = previous
        row["booking_number"] = len(previous) + 1
        row["matched_email"] = any(entry["same_email"] for entry in previous)
        row["matched_phone"] = any(entry["same_phone"] for entry in previous)

    counts = site_bookings.counts(db)
    return render_template(
        "admin.html",
        bookings=rows,
        key=key,
        statuses=STATUSES,
        status_labels=STATUS_LABELS,
        contact_labels=CONTACT_CHANNEL_LABELS,
        counts=counts,
        active_status=wanted,
        total=sum(counts.values()),
        query=query,
        date_from=date_from or "",
        date_to=date_to or "",
        filtering=bool(wanted or query or date_from or date_to),
        # Only the desks that may see money are even told how many are open.
        open_differences=(
            reconciliation.count_open(db) if can("money.view") else 0
        ),
        # Receipts that did not go out are retried by cron; showing them here
        # means the office can see one stuck and send it by hand.
        receipts_waiting=(
            pending_receipts(db, limit=10) if can("money.view") else []
        ),
        # A driver, a guide or the airport desk rings the guest; they are not
        # given the email address. The owner and the office desks still are.
        show_guest_email=guest_email_visible(),
    )


@app.route("/admin/update", methods=["POST"])
def admin_update():
    denied = require_permission("bookings.update")
    if denied is not None:
        return denied
    key = request.values.get("key", "")

    reference = request.form.get("reference", "")
    booking = site_bookings.find(get_db(), reference)
    if booking is None:
        abort(404)

    status = request.form.get("status", "")
    if status not in STATUS_LABELS:
        status = booking["status"]

    note = (request.form.get("note") or "").strip()
    now = datetime.now()
    stamp = now.strftime("%d %b %Y, %H:%M")

    entry = None
    if note:
        entry = f"{stamp} — {STATUS_LABELS[status]}: {note}"

    db = get_db()
    if entry:
        existing = booking["team_notes"] or ""
        combined = (entry + "\n" + existing).strip() if existing else entry
    else:
        combined = booking["team_notes"]

    changes = {"status": status, "team_notes": combined}
    if note or status != booking["status"]:
        changes["last_contacted"] = now.isoformat(timespec="seconds")
    if status in ("cancelled", "no_response"):
        changes["reminder_sent"] = True
    site_bookings.update(db, reference, **changes)

    # The hotel ledger follows the booking. A cancelled trip is not a stay, so
    # its row is voided and drops out of what we owe; if the team puts a
    # booking back, the automatic void is undone. A stay already paid out is
    # never touched here.
    if status == "cancelled" and booking["status"] != "cancelled":
        voided = hotel_portal.void_for_booking(db, reference, "cancelled")
        if voided["voided"]:
            app.logger.info(
                "Cancelled %s voided %s hotel stay(s)", reference, voided["voided"]
            )
        if voided["kept_paid"]:
            app.logger.warning(
                "Cancelled %s had %s hotel stay(s) already paid out",
                reference, voided["kept_paid"],
            )
        # The same rule for flights, train seats and transfers: a cancelled trip
        # is not owed to anybody.
        costs_voided = booking_costs.void_for_booking(db, reference, "cancelled")
        if costs_voided:
            app.logger.info(
                "Cancelled %s voided %s operator cost(s)", reference, costs_voided
            )
    elif booking["status"] == "cancelled" and status != "cancelled":
        restored = hotel_portal.restore_for_booking(db, reference)
        if restored:
            app.logger.info(
                "Reinstated %s brought back %s hotel stay(s)", reference, restored
            )
        costs_back = booking_costs.restore_for_booking(db, reference)
        if costs_back:
            app.logger.info(
                "Reinstated %s brought back %s operator cost(s)", reference, costs_back
            )

    db.commit()

    # Keep whatever filters were on screen when the save was pressed.
    keep = {"key": key}
    for name in ("status", "q", "from", "to"):
        value = (request.form.get(f"view_{name}") or "").strip()
        if value:
            keep[name] = value
    return redirect(url_for("admin", **keep), code=303)


@app.route("/admin/booking/<reference>/costs", methods=["GET", "POST"])
def admin_booking_costs(reference: str):
    """What we owe the operators on one booking: flights, train seats, transfers.

    A hotel stay is priced by nights and lives on the hotel's page. Everything
    else the desk buys for a trip is one line here, with the invoice for it going
    to the operator's own email.
    """
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    db = get_db()
    booking = site_bookings.find(db, reference)
    if booking is None:
        abort(404)

    key = request.values.get("key", "")
    error = notice = None
    editable = can("bookings.update")

    if request.method == "POST" and not editable:
        abort(403)

    if request.method == "POST":
        action = request.form.get("action") or "add"
        if action == "add":
            supplier_id = (request.form.get("supplier_id") or "").strip()
            supplier = next(
                (
                    row
                    for row in suppliers.listing(db)
                    if row["id"] == supplier_id
                ),
                None,
            )
            cost = booking_costs.create(
                db,
                reference,
                supplier_id,
                request.form.get("service") or "transport",
                travel_on=valid_date(request.form.get("travel_on", "")),
                description=request.form.get("description", ""),
                guests=request.form.get("guests", ""),
                gross=request.form.get("gross", ""),
                commission=request.form.get("commission", ""),
            )
            if cost is None:
                error = "Pick the operator and what kind of service it is."
            else:
                notice = (
                    f"{booking_costs.label(cost)} recorded — "
                    f"{booking_costs.money(cost['net_minor'])} to "
                    f"{(supplier or {}).get('name') or 'the operator'}."
                )
        elif action in ("invoice", "resend_invoice"):
            cost = booking_costs.get(db, (request.form.get("cost_id") or "").strip())
            if cost is None or cost["reference"] != reference:
                error = "That cost has gone, or belongs to another booking."
            else:
                supplier = next(
                    (
                        row
                        for row in suppliers.listing(db)
                        if row["id"] == cost["supplier_id"]
                    ),
                    None,
                )
                invoice = supplier_invoice.issue_for_cost(db, cost, supplier)
                gaps = supplier_invoice.missing_details(invoice)
                if gaps:
                    error = (
                        f"Invoice {invoice['number']} is ready but cannot be "
                        f"emailed yet — it still needs {', '.join(gaps)}."
                    )
                else:
                    sent, why = _send_supplier_invoice(invoice)
                    supplier_invoice.mark_sent(db, invoice["id"], "" if sent else why)
                    if sent:
                        notice = (
                            f"Invoice {invoice['number']} emailed to "
                            f"{invoice['supplier_email']}."
                        )
                    else:
                        error = (
                            f"Invoice {invoice['number']} is saved but not emailed "
                            f"— {why}. Send it again below."
                        )
        elif action in ("void", "restore"):
            booking_costs.set_status(
                db,
                (request.form.get("cost_id") or "").strip(),
                "void" if action == "void" else "due",
                "not owed" if action == "void" else "",
            )
            notice = "Cost voided — no longer owed." if action == "void" else "Cost put back."
        return redirect(
            url_for(
                "admin_booking_costs",
                reference=reference,
                key=key,
                **({"saved": notice} if notice else {"err": error or ""}),
            ),
            code=303,
        )

    costs = booking_costs.for_booking(db, reference)
    stays = booking_costs.hotel_stays(db, reference)
    cost_totals = booking_costs.totals(costs)
    stay_totals = booking_costs.stays_total(stays)
    return render_template(
        "booking_costs.html",
        booking=booking,
        costs=costs,
        totals=cost_totals,
        stays=stays,
        stay_totals=stay_totals,
        combined=booking_costs.combined_total(cost_totals, stay_totals),
        suppliers=suppliers.listing(db),
        services=booking_costs.SERVICES,
        money=booking_costs.money,
        editable=editable,
        key=key,
        notice=request.args.get("saved") or None,
        error=request.args.get("err") or None,
    )


@app.route("/admin/costs/<invoice_id>.pdf")
def admin_cost_invoice_pdf(invoice_id: str):
    """The operator's invoice as it was emailed."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    invoice = supplier_invoice.by_id(get_db(), invoice_id)
    if invoice is None or not invoice["cost_id"]:
        abort(404)
    pdf = supplier_invoice.pdf(invoice)
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": (
                f'inline; filename="{supplier_invoice.filename(invoice)}"'
            ),
            "Content-Length": str(len(pdf)),
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/booking/<reference>/whatsapp-sent", methods=["POST"])
def admin_whatsapp_sent(reference):
    """The desk has actually messaged a WhatsApp lead: record the first touch.

    Nothing here sends a message. The waiver is deliberate — the status only
    moves once a person says the message went out, so "Contacted" keeps meaning
    somebody spoke to the guest.
    """
    denied = require_permission("bookings.update")
    if denied is not None:
        return denied
    key = request.values.get("key", "")

    db = get_db()
    booking = site_bookings.find(db, reference)
    if booking is None:
        abort(404)

    now = datetime.now()
    stamp = now.strftime("%d %b %Y, %H:%M")
    number = booking["phone"] or "the number on the request"
    entry = f"{stamp} — Contacted: WhatsApp message sent to {number}"
    existing = booking["team_notes"] or ""
    combined = (entry + "\n" + existing).strip() if existing else entry

    changes = {
        "team_notes": combined,
        "last_contacted": now.isoformat(timespec="seconds"),
    }
    # Never walk a lead backwards: a quoted or confirmed booking keeps its status.
    if booking["status"] == "new":
        changes["status"] = "contacted"
    site_bookings.update(db, reference, **changes)
    db.commit()
    app.logger.info("WhatsApp first touch recorded for %s", reference)

    keep = {"key": key}
    for name in ("status", "q", "from", "to"):
        value = (request.form.get(f"view_{name}") or "").strip()
        if value:
            keep[name] = value
    return redirect(url_for("admin", **keep), code=303)


# -------------------------------------------------------------- crew briefings
def _brief_html(sections):
    """A briefing's sections as the quiet table the other emails use."""
    parts = []
    for heading, rows in sections:
        cells = []
        for label, value in rows:
            text = _linkify(escape(str(value or "—")).replace("\n", "<br>"))
            cells.append(
                '<tr><td style="padding:6px 18px 6px 0;color:#7d8a83;font-size:13px;'
                'vertical-align:top;white-space:nowrap;">'
                f"{escape(label)}</td>"
                '<td style="padding:6px 0;font-size:14px;color:#16211c;line-height:1.6;">'
                f"{text}</td></tr>"
            )
        parts.append(
            _h2(heading)
            + '<table style="width:100%;border-collapse:collapse;">'
            + "".join(cells)
            + "</table>"
        )
    return "".join(parts)


def send_briefing_email(to_address, subject, text, sections, *, reference):
    """Email one crew briefing. Never raises — the office sees what went wrong."""
    if not to_address:
        return False, "Choose who this briefing is for first."
    settings = smtp_settings()
    if not settings["user"] or settings["password"].startswith("PASTE-"):
        return False, "Email is not set up yet: set SMTP_USER and SMTP_PASSWORD in .env."

    html = _email_shell(
        "Crew briefing",
        escape(subject.split("—")[0].strip() or "Crew briefing"),
        f"Booking {escape(reference)}",
        _brief_html(sections),
    )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = to_address
    message["Date"] = formatdate(localtime=True)
    message["X-Booking-Reference"] = reference
    message.set_content(text)
    message.add_alternative(html, subtype="html")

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
    except Exception as exc:  # noqa: BLE001 - the booking must survive a mail failure
        app.logger.error("Briefing %s to %s failed — %s", reference, to_address, exc)
        return False, f"Could not email {to_address} just now: {exc}"

    app.logger.info("Briefing %s emailed to %s", reference, to_address)
    return True, ""


@app.route("/admin/booking/<reference>/brief", methods=["GET", "POST"])
def admin_booking_brief(reference):
    """The day's details, and the briefing emails for the driver and ticketing."""
    denied = require_permission("bookings.update")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    booking = site_bookings.find(db, reference)
    if booking is None:
        abort(404)

    members = [member for member in team.users(db) if member["is_active"]]
    drivers = [m for m in members if m["job_role"] in team.DRIVER_BRIEF_ROLES]
    ticketing = [m for m in members if m["job_role"] in team.TICKETING_BRIEF_ROLES]
    office = [m for m in members if m["job_role"] in team.OFFICE_ROLES]
    by_id = {m["id"]: m for m in members}

    sheet = {
        "driver_id": booking["driver_user_id"] or "",
        "ticketing_id": booking["ticketing_user_id"] or "",
        "departure_time": booking["trip_departure_time"] or "",
        "meet_point": booking["trip_meet_point"] or booking["pickup_point"] or "",
        "next_stop": booking["trip_next_stop"] or "",
        "program": booking["trip_program"] or "",
        "accommodation_note": booking["accommodation_note"] or "",
    }

    if request.method == "POST":
        sheet = {
            "driver_id": (request.form.get("driver_id") or "").strip(),
            "ticketing_id": (request.form.get("ticketing_id") or "").strip(),
            "departure_time": (request.form.get("departure_time") or "").strip(),
            "meet_point": (request.form.get("meet_point") or "").strip(),
            "next_stop": (request.form.get("next_stop") or "").strip(),
            "program": (request.form.get("program") or "").strip(),
            "accommodation_note": (request.form.get("accommodation_note") or "").strip(),
        }
        for name in ("driver_id", "ticketing_id"):
            if sheet[name] and sheet[name] not in by_id:
                return redirect(
                    url_for(
                        "admin_booking_brief",
                        reference=reference,
                        key=key,
                        error="That person is not on the team list any more.",
                    ),
                    code=303,
                )

        db.execute(
            """
            UPDATE booking
               SET driver_user_id = %s::uuid,
                   ticketing_user_id = %s::uuid,
                   trip_departure_time = %s,
                   trip_meet_point = %s,
                   trip_next_stop = %s,
                   trip_program = %s,
                   accommodation_note = %s,
                   updated_at = now()
             WHERE reference = %s
            """,
            (
                sheet["driver_id"] or None,
                sheet["ticketing_id"] or None,
                sheet["departure_time"] or None,
                sheet["meet_point"] or None,
                # The column is NOT NULL with an empty default, so a cleared
                # field is written as "" rather than NULL.
                sheet["next_stop"],
                sheet["program"] or None,
                sheet["accommodation_note"] or None,
                reference,
            ),
        )
        db.commit()

        action = (request.form.get("action") or "save").strip()
        sent, problems = [], []

        if action in ("driver", "both"):
            who = by_id.get(sheet["driver_id"])
            if who is None:
                problems.append("Choose a driver first, then email them.")
            else:
                # The driver's own map link goes in the briefing, so nobody has
                # to copy it out. Opening it here never clears a running trip.
                driver_link = ""
                try:
                    track = tracking.ensure(db, booking, by="driver briefing")
                    db.commit()
                    driver_link = url_for(
                        "track_map", token=track["driver_token"], _external=True
                    )
                except Exception:  # noqa: BLE001 - the briefing still goes out
                    db.rollback()
                    app.logger.exception(
                        "Booking %s: live map not opened for the briefing", reference
                    )
                subject, text, sections = briefings.driver_briefing(
                    booking, who["full_name"], sheet, map_url=driver_link
                )
                ok, why = send_briefing_email(
                    who["email"], subject, text, sections, reference=reference
                )
                if ok:
                    db.execute(
                        "UPDATE booking SET driver_briefed_at = now() "
                        " WHERE reference = %s",
                        (reference,),
                    )
                    db.commit()
                    sent.append(
                        f"Driver briefing emailed to {who['full_name']} ({who['email']})."
                    )
                else:
                    problems.append(why)

        if action in ("ticketing", "both"):
            who = by_id.get(sheet["ticketing_id"])
            if who is None:
                problems.append("Choose who handles ticketing first, then email them.")
            else:
                subject, text, sections = briefings.ticketing_briefing(
                    booking, who["full_name"], sheet, db=db
                )
                ok, why = send_briefing_email(
                    who["email"], subject, text, sections, reference=reference
                )
                if ok:
                    db.execute(
                        "UPDATE booking SET ticketing_briefed_at = now() "
                        " WHERE reference = %s",
                        (reference,),
                    )
                    db.commit()
                    sent.append(
                        f"Ticketing briefing emailed to {who['full_name']} ({who['email']})."
                    )
                else:
                    problems.append(why)

        if action == "save":
            sent.append("Trip details saved. No email sent.")

        return redirect(
            url_for(
                "admin_booking_brief",
                reference=reference,
                key=key,
                done=" ".join(sent),
                error=" ".join(problems),
            ),
            code=303,
        )

    track = tracking.for_booking(db, booking["id"])
    return render_template(
        "booking_briefing.html",
        booking=booking,
        sheet=sheet,
        maps=places.place_maps(sheet["meet_point"], booking),
        drivers=drivers,
        ticketing=ticketing,
        job_roles=team.JOB_ROLES,
        office=office,
        office_names=" · ".join(m["full_name"] for m in office),
        suggested=briefings.suggested_accommodation(booking),
        trip_day=_pretty_date(booking["travel_date"]),
        track=track,
        driver_link=(
            url_for("track_map", token=track["driver_token"], _external=True)
            if track else ""
        ),
        guest_link=(
            url_for("track_map", token=track["guest_token"], _external=True)
            if track else ""
        ),
        key=key,
        error=request.args.get("error", ""),
        done=request.args.get("done", ""),
    )


# --------------------------------------------------------------- live trip map
def _track(db, token):
    """The trip a link belongs to, with the side the link is for."""
    found = tracking.find_by_token(db, token)
    if found is None:
        abort(404)
    return found


@app.route("/sw.js")
def service_worker():
    """The offline helper for the live map.

    A service worker can only control the pages under the folder it is served
    from, so this is served at the root rather than under /static/. The header
    says the whole site is allowed, which keeps the map page in its scope.
    """
    response = send_from_directory(
        app.static_folder, "sw.js", mimetype="application/javascript"
    )
    response.headers["Service-Worker-Allowed"] = "/"
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.route("/track/<token>")
def track_map(token: str):
    """One map for the driver and the guest, opened from two different links."""
    db = get_db()
    track, role = _track(db, token)
    view = tracking.state(db, track["id"])
    current = next((stop for stop in view["stops"] if stop["current"]), None)
    meet = track["trip_meet_point"] or track["pickup_point"] or ""
    if current and current["lat"] is not None:
        destination = f"{current['lat']},{current['lng']}"
    else:
        destination = (current["detail"] if current else "") or track["package_name"] or ""
    return render_template(
        "tracking.html",
        track=track,
        role=role,
        token=token,
        app_state=view,
        directions=places.directions_url(meet, destination),
    )


@app.route("/track/<token>/live")
def track_live(token: str):
    """What the two maps redraw every few seconds."""
    db = get_db()
    track, _role = _track(db, token)
    return jsonify(ok=True, state=tracking.state(db, track["id"]))


@app.route("/track/<token>/ping", methods=["POST"])
def track_ping(token: str):
    """One phone says where it is. The link decides which side it belongs to."""
    db = get_db()
    track, role = _track(db, token)
    data = request.get_json(silent=True) or {}
    try:
        lat = float(data.get("lat"))
        lng = float(data.get("lng"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="lat and lng are required"), 400
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return jsonify(ok=False, error="that is not a position"), 400
    accuracy = data.get("accuracy")
    tracking.ping(
        db, track["id"], role, lat, lng,
        float(accuracy) if isinstance(accuracy, (int, float)) else None,
    )
    db.commit()
    return jsonify(ok=True)


@app.route("/track/<token>/confirm", methods=["POST"])
def track_confirm(token: str):
    """The driver marks the current stop done; only the driver's link may do it."""
    db = get_db()
    track, role = _track(db, token)
    if role != tracking.DRIVER:
        return jsonify(ok=False, error="only the driver confirms a stop"), 403
    view = tracking.confirm(db, track["id"], by="driver")
    if view is None:
        return jsonify(ok=False, error="nothing left to confirm"), 409
    db.commit()
    return jsonify(ok=True, state=view)


@app.route("/admin/booking/<reference>/live-map", methods=["POST"])
def admin_booking_live_map(reference: str):
    """Open the live map for a trip, or open it again for today."""
    denied = require_permission("bookings.update")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    booking = site_bookings.find(db, reference)
    if booking is None:
        abort(404)
    tracking.start(db, booking, by=(current_actor() or {}).get("name") or "team")
    db.commit()
    return redirect(
        url_for(
            "admin_booking_brief",
            reference=reference,
            key=key,
            done="Live map ready. Send the driver and the guest their own link.",
        ),
        code=303,
    )


@app.route("/admin/reconciliation")
def reconciliation_list():
    """Open money differences: overpayments, shortfalls, stray M-Pesa receipts."""
    denied = require_permission("money.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")

    db = get_db()
    items = reconciliation.open_items(db)
    return render_template(
        "reconciliation.html",
        items=items,
        totals=reconciliation.totals(items),
        resolutions=reconciliation.RESOLUTIONS,
        reasons=reconciliation.REASON_LABELS,
        key=key,
        error=None,
    )


@app.route("/admin/reconciliation/resolve", methods=["POST"])
def reconciliation_resolve():
    """Close one open item, recording the decision and the team's note."""
    denied = require_permission("money.resolve")
    if denied is not None:
        return denied
    key = request.values.get("key", "")

    item_id = (request.form.get("item_id") or "").strip()
    status = (request.form.get("resolution") or "").strip()
    note = (request.form.get("note") or "").strip()

    db = get_db()
    if not item_id or status not in reconciliation.RESOLUTION_LABELS:
        items = reconciliation.open_items(db)
        return (
            render_template(
                "reconciliation.html",
                items=items,
                totals=reconciliation.totals(items),
                resolutions=reconciliation.RESOLUTIONS,
                reasons=reconciliation.REASON_LABELS,
                key=key,
                error="Choose what happened to this item, then save again.",
            ),
            400,
        )

    resolved = reconciliation.resolve(db, item_id, status, note=note or None)
    if resolved is None:
        # Somebody else closed it between the page loading and the click.
        db.rollback()
        abort(404)
    db.commit()
    app.logger.info(
        "Reconciliation item %s resolved as %s", item_id, status
    )
    return redirect(url_for("reconciliation_list", key=key), code=303)


@app.route("/admin/photos", methods=["GET", "POST"])
def admin_photos():
    """Post a photo to a trip's gallery, and see what is already posted."""
    denied = require_permission("photos.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    error = None

    if request.method == "POST":
        if not can("photos.change"):
            abort(403)
        package = PACKAGE_BY_SLUG.get((request.form.get("package_slug") or "").strip())
        if package is None:
            error = "Choose which trip the photo belongs to."
        else:
            try:
                photos.save(
                    db,
                    request.files.get("image"),
                    package_slug=package["slug"],
                    caption=request.form.get("caption") or "",
                    alt_text=request.form.get("alt_text") or "",
                )
                db.commit()
                app.logger.info("Photo posted for %s", package["slug"])
                return redirect(url_for("admin_photos", key=key, uploaded=1), code=303)
            except photos.PhotoError as exc:
                db.rollback()
                error = str(exc)

    latest = photos.recent(db)
    for photo in latest:
        photo["package_name"] = PACKAGE_BY_SLUG.get(
            photo["package_slug"], {}
        ).get("name", photo["package_slug"])

    changed = PACKAGE_BY_SLUG.get(request.args.get("hero") or "", {})
    return (
        render_template(
            "photos.html",
            photos=latest,
            packages=[(p["slug"], p["name"]) for p in PACKAGES],
            key=key,
            error=error,
            uploaded=request.args.get("uploaded") == "1",
            hero_changed=changed.get("name", ""),
        ),
        400 if error else 200,
    )


@app.route("/admin/photos/delete", methods=["POST"])
def admin_photo_delete():
    """Take a posted photo off the site."""
    denied = require_permission("photos.change")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    if photos.delete(db, (request.form.get("photo_id") or "").strip()) is None:
        db.rollback()
        abort(404)
    db.commit()
    return redirect(url_for("admin_photos", key=key), code=303)


@app.route("/admin/photos/hero", methods=["POST"])
def admin_photo_hero():
    """Choose a trip's main photo, or put its built-in photograph back."""
    denied = require_permission("photos.change")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    photo_id = (request.form.get("photo_id") or "").strip()
    package_slug = (request.form.get("package_slug") or "").strip()

    if photo_id:
        chosen = photos.set_hero(db, photo_id)
        if chosen is None:
            db.rollback()
            abort(404)
        package_slug = chosen["package_slug"]
    else:
        if package_slug not in PACKAGE_BY_SLUG:
            db.rollback()
            abort(404)
        photos.clear_hero(db, package_slug)

    db.commit()
    app.logger.info("Main photo set for %s", package_slug)
    return redirect(url_for("admin_photos", key=key, hero=package_slug), code=303)


@app.context_processor
def inject_team_actor():
    """Who is signed in, and what they may do, for the team templates."""
    # The sign-in page spells out the guess limit, so it is available everywhere.
    limits = {
        "max_tries": team.MAX_SIGN_IN_FAILURES,
        "lock_minutes": team.SIGN_IN_LOCK_MINUTES,
    }
    if not (session.get("admin") or session.get(TEAM_SESSION_KEY)):
        return {
            "actor": None,
            "can_photos": False,
            "can_money": False,
            "can_resolve": False,
            "can_activity": False,
            "can_purge": False,
            "can_team": False,
            **limits,
        }
    return {
        "actor": current_actor(),
        "can_photos": can("photos.change"),
        "can_money": can("money.view"),
        "can_resolve": can("money.resolve"),
        "can_activity": can("team.activity"),
        "can_purge": can("images.purge"),
        "can_team": can("team.manage"),
        **limits,
    }


@app.route("/admin/prices")
def admin_prices():
    """The daily price check: what the site charges and what moved since yesterday."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    report = price_audit.latest()
    return render_template(
        "admin_prices.html",
        report=report,
        groups=price_audit.by_group(report["entries"]) if report else [],
        reviews=(report or {}).get("reviews") or price_audit.review_status(),
        key=request.values.get("key", ""),
        done=request.args.get("done", ""),
        error=request.args.get("error", ""),
        email_note=price_audit.email_note(),
    )


@app.route("/admin/prices/run", methods=["POST"])
def admin_prices_run():
    """Run today's check on demand (the background job does this daily)."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    try:
        report = price_audit.run()
    except Exception as exc:  # noqa: BLE001 - show the reason instead of a 500
        app.logger.error("Price check failed — %s", exc)
        return redirect(
            url_for("admin_prices", key=key, error=f"The check could not finish: {str(exc)[:160]}")
        )
    return redirect(
        url_for("admin_prices", key=key, done=f"Checked {len(report['entries'])} prices for {report['day']}.")
    )


@app.route("/admin/prices/review", methods=["POST"])
def admin_prices_review():
    """Record that a source's rates were confirmed with the provider today."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    source = request.values.get("source", "")
    actor = current_actor()
    who = (actor or {}).get("name") or "team"
    try:
        price_audit.record_review(source, by=who)
        price_audit.run()  # so the page shows the new date straight away
    except ValueError as exc:
        return redirect(url_for("admin_prices", key=key, error=str(exc)))
    except Exception as exc:  # noqa: BLE001 - show the reason instead of a 500
        app.logger.error("Recording a rate re-check failed — %s", exc)
        return redirect(
            url_for(
                "admin_prices",
                key=key,
                error=f"The re-check could not be saved: {str(exc)[:160]}",
            )
        )
    label = next(
        item["label"]
        for item in price_audit.RECHECK_SOURCES
        if item["source"] == source
    )
    return redirect(
        url_for("admin_prices", key=key, done=f"Marked {label} as checked today.")
    )


# ------------------------------------------------------- sales & downloads
def booking_counts_by_package() -> dict[str, int]:
    """How many enquiries each package has, newest data, empty when unsure."""
    try:
        with get_db().execute(
            "SELECT package_slug, count(*) AS n FROM booking "
            "WHERE package_slug IS NOT NULL GROUP BY package_slug"
        ) as cur:
            return {row["package_slug"]: int(row["n"]) for row in cur.fetchall()}
    except Exception:  # noqa: BLE001 - the shop window must not fail on this
        app.logger.warning("Booking counts unavailable")
        return {}


def trending_packages(limit: int = 6) -> list[dict]:
    """The trips guests ask for most, in order; site order when nothing is booked."""
    counts = booking_counts_by_package()
    return sorted(
        PACKAGES,
        key=lambda p: (-counts.get(p["slug"], 0), PACKAGES.index(p)),
    )[:limit]


def sales_report(db) -> dict:
    """The numbers behind the sales page, straight from the booking table."""
    with db.execute(
        """
        SELECT to_char(date_trunc('month', created_at), 'YYYY-MM') AS month,
               count(*) AS bookings,
               coalesce(sum(total_kes_minor), 0) AS value_minor
          FROM booking
         WHERE created_at >= date_trunc('month', now()) - interval '5 months'
         GROUP BY 1
         ORDER BY 1
        """
    ) as cur:
        month_rows = cur.fetchall()

    with db.execute(
        """
        SELECT coalesce(package_slug, service, 'other') AS slug,
               count(*) AS bookings
          FROM booking
         GROUP BY 1
         ORDER BY bookings DESC, 1
         LIMIT 8
        """
    ) as cur:
        place_rows = cur.fetchall()

    with db.execute(
        """
        SELECT count(*) AS paid,
               coalesce(sum(deposit_kes), 0) AS deposits_kes,
               coalesce(sum(total_kes_minor), 0) AS value_minor,
               count(*) FILTER (WHERE total_kes_minor IS NULL) AS unpriced
          FROM booking
         WHERE pipeline_status <> 'CANCELLED'
        """
    ) as cur:
        money = cur.fetchone()

    counts = site_bookings.counts(db)
    months = [
        {
            "month": row["month"],
            "bookings": int(row["bookings"]),
            "value": int(row["value_minor"] or 0) / 100,
        }
        for row in month_rows
    ]
    peak = max([m["bookings"] for m in months] or [1]) or 1
    for month in months:
        month["width"] = round(month["bookings"] / peak * 100)

    places = []
    for row in place_rows:
        slug = row["slug"]
        name = (PACKAGE_BY_SLUG.get(slug) or {}).get("name") or SERVICE_BY_SLUG.get(slug, {}).get("label") or slug.replace("-", " ").title()
        places.append({"name": name, "bookings": int(row["bookings"]), "slug": slug})
    top = max([p["bookings"] for p in places] or [1]) or 1
    for place in places:
        place["width"] = round(place["bookings"] / top * 100)

    this_month = months[-1]["bookings"] if months else 0
    last_month = months[-2]["bookings"] if len(months) > 1 else 0
    change = None
    if last_month:
        change = round((this_month - last_month) / last_month * 100)

    return {
        "total": sum(counts.values()),
        "counts": counts,
        "months": months,
        "places": places,
        "this_month": this_month,
        "last_month": last_month,
        "change": change,
        "deposits_paid": int(money["paid"] or 0),
        "deposits_kes": int(money["deposits_kes"] or 0),
        "pipeline_kes": int(money["value_minor"] or 0) / 100,
        "unpriced": int(money["unpriced"] or 0),
        "thin": sum(counts.values()) < 5,
    }


@app.route("/admin/sales")
def admin_sales():
    """How sales are trending: enquiries, places and money, from real bookings."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    return render_template(
        "sales.html",
        key=request.values.get("key", ""),
        report=sales_report(get_db()),
        status_labels=STATUS_LABELS,
        can_money=can("money.view"),
    )


@app.route("/admin/sales.csv")
def admin_sales_csv():
    """Every booking as a spreadsheet you can open in Excel or Sheets."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    rows = site_bookings.search(get_db(), limit=5000)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "Reference", "Created", "Customer", "Email", "Phone", "Destination",
            "Travel date", "Adults", "Children", "Rates for", "Status",
            "Total KES", "Total USD", "Deposit KES", "Deposit status", "Balance status",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.get("reference"), row.get("created_at"), row.get("full_name"),
                row.get("email"), row.get("phone"), row.get("package_name"),
                row.get("travel_date"), row.get("adults"), row.get("children"),
                "International" if row.get("residency") == "international" else "Resident",
                row.get("status"),
                row.get("total_kes"), row.get("total_usd"), row.get("deposit_kes"),
                row.get("deposit_status"), row.get("balance_status"),
            ]
        )
    filename = f"xpresstours-bookings-{date.today().isoformat()}.csv"
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/admin/prices/report")
def admin_prices_report():
    """Download the latest daily price check as Markdown."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    report = price_audit.latest()
    if not report:
        abort(404)
    path = price_audit.REPORT_DIR / f"{report['day']}.md"
    if not path.exists():
        abort(404)
    return Response(
        path.read_text(encoding="utf-8"),
        mimetype="text/markdown",
        headers={
            "Content-Disposition": f"attachment; filename=xpresstours-price-check-{report['day']}.md"
        },
    )


@app.route("/admin/prices.csv")
def admin_prices_csv():
    """Every price the last check confirmed, as a spreadsheet."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    report = price_audit.latest()
    if not report:
        abort(404)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(price_audit.CSV_HEADER)
    writer.writerows(price_audit.csv_rows(report))
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=xpresstours-prices-{report['day']}.csv"
        },
    )


@app.route("/admin/booking/<reference>/receipt")
def admin_receipt(reference: str):
    """A clean A4 receipt for one booking: print it, or save it as a PDF."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    booking = site_bookings.find(get_db(), reference)
    if booking is None:
        abort(404)
    extras, extras_days, extras_kes, extras_usd = extras_amounts(booking)
    foreign = booking.get("residency") == "international"
    currency = "USD" if foreign else "KES"
    base_total = booking.get("total_usd") if foreign else booking.get("total_kes")
    extras_total = (extras_usd if foreign else extras_kes) if extras else 0
    total = (base_total + extras_total) if base_total else None
    paid = (booking.get("deposit_kes") or 0) if booking.get("deposit_status") == "paid" else 0
    balance = (total - paid) if total else None
    return render_template(
        "receipt.html",
        booking=booking,
        extras=extras,
        extras_days=extras_days,
        currency=currency,
        base_total=base_total,
        extras_total=extras_total,
        total=total,
        paid=paid,
        balance=balance,
        deposit=deposit_due(booking),
        key=request.values.get("key", ""),
        issued=date.today(),
    )


@app.route("/admin/rates")
def admin_rates():
    """The desk's rate sheet: what we pay, what we charge and what to offer first."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    return render_template(
        "admin_rates.html",
        groups=transport.grouped(),
        updated=transport.UPDATED,
        key=request.values.get("key", ""),
    )


@app.route("/admin/trip-prices", methods=["GET", "POST"])
def admin_trip_prices():
    """What each trip costs us, and whether its price covers that.

    Food comes from the meal plan the trip eats, transport from our own rate
    list. Our margin goes on top of the two, and the resulting figure can be
    saved as the trip's price — one place to change it, and the guest pages,
    the quote and the booking form all follow.
    """
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    error = ""
    saved = ""
    db = get_db()

    def _party(raw, low):
        try:
            return max(low, int(raw))
        except (TypeError, ValueError):
            return low

    adults = _party(request.values.get("adults", 2), 1)
    children = _party(request.values.get("children", 0), 0)
    margin = trip_price._margin(request.values.get("margin"))
    chosen_variant = (request.values.get("variant") or "").strip()

    if request.method == "POST":
        if not can("bookings.update"):
            abort(403)
        action = (request.form.get("action") or "").strip()
        variant = (request.form.get("variant") or "").strip()
        try:
            if action == "save-price":
                trip_price.save(
                    db,
                    variant,
                    request.form.get("kes"),
                    request.form.get("usd"),
                    request.form.get("note", ""),
                )
                db.commit()
                saved = "Price saved. The guest pages show it from now on."
            elif action == "clear-price":
                db.execute("DELETE FROM package_price WHERE variant = ?", (variant,))
                db.commit()
                saved = (
                    "That price is gone. The trip is back to the figure in the "
                    "package list until a new one is saved."
                )
        except Exception:  # noqa: BLE001 - a failed save must not lose the page
            db.rollback()
            app.logger.exception("Trip price save failed")
            error = "That price could not be saved just now. Try again in a moment."

    priced = trip_price.overrides(db)
    options = trip_price.transport_options()
    names = [option["name"] for option in options]
    ride_name = (request.values.get("ride") or "").strip()
    if ride_name and ride_name not in names:
        ride_name = ""

    rows = []
    for package in data.PACKAGES:
        variant = package.get("variant") or ""
        plan = None
        try:
            plan = meal_plans.for_trip(db, variant) if variant else None
        except Exception:  # noqa: BLE001
            plan = None
        food = 0
        if plan and plan.get("costed"):
            days = int(plan.get("days") or 0)
            food = (
                int(plan.get("adult_day") or 0) * adults * days
                + int(plan.get("child_day") or 0) * children * days
            )
        price = priced.get(variant, {}).get("kes") or package.get("kes") or 0
        rows.append(
            {
                "variant": variant,
                "slug": package.get("slug"),
                "name": package.get("name"),
                "duration": package.get("duration"),
                "price": price,
                "usd": priced.get(variant, {}).get("usd") or package.get("usd") or 0,
                "set_by_office": variant in priced,
                "plan": plan.get("name") if plan else "",
                "food": food,
                "food_costed": bool(plan and plan.get("costed")),
                "short": bool(price and food and food > price * adults),
            }
        )

    built = None
    package = package_by_variant = None
    for entry in data.PACKAGES:
        if entry.get("variant") == chosen_variant:
            package = entry
            break
    if package is not None:
        plan = meal_plans.for_trip(db, chosen_variant)
        built = trip_price.parts(package, plan, adults, children, ride_name, margin)
        built["check"] = trip_price.check(package.get("kes"), built)
        built["package"] = package
        built["plan"] = plan
        built["saved_price"] = priced.get(chosen_variant, {})
    db.commit()

    return render_template(
        "admin_trip_prices.html",
        rows=rows,
        built=built,
        chosen=chosen_variant,
        adults=adults,
        children=children,
        margin=margin,
        ride=ride_name,
        options=options,
        error=error,
        saved=saved,
        key=key,
        can_edit=can("bookings.update"),
    )


@app.route("/admin/meal-plans", methods=["GET", "POST"])
def admin_meal_plans():
    """The meal plans, and where a new one is started.

    A plan is written once and given to as many trips as need it, so the same
    menu and the same cost are not typed again for every version of a trip.
    """
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    error = None
    try:
        db = get_db()
        meal_plans.ensure_schema(db)
        meal_plans.seed(db)
        if request.method == "POST":
            if not can("bookings.update"):
                abort(403)
            if (request.form.get("action") or "") == "create":
                plan_id = meal_plans.create(
                    db,
                    request.form.get("name") or "",
                    (request.form.get("basis") or "full-board").strip(),
                )
                db.commit()
                return redirect(url_for("admin_meal_plan", plan_id=plan_id, key=key))
        plans = meal_plans.listing(db)
        db.commit()
    except site_db.StoreUnavailable:
        plans = []
        error = "The database is not reachable, so the plans cannot be shown just now."
    return render_template(
        "meal_plans.html",
        plans=plans,
        bases=meal_plans.BASES,
        error=error,
        notice=(request.args.get("saved") or "").strip() or None,
    )


@app.route("/admin/meal-plans/<plan_id>", methods=["GET", "POST"])
def admin_meal_plan(plan_id: str):
    """One plan: its menu, its cost, its budget and the trips that eat it."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    meal_plans.ensure_schema(db)
    meal_plans.seed(db)
    error = None

    if request.method == "POST":
        if not can("bookings.update"):
            abort(403)
        action = request.form.get("action") or "save"
        if action == "save":
            meal_plans.save(db, plan_id, request.form)
        elif action == "add_day":
            meal_plans.add_day(db, plan_id)
        elif action == "save_day":
            meal_plans.save_day(db, plan_id, request.form.get("day_id") or "", request.form)
        elif action == "delete_day":
            meal_plans.delete_day(db, plan_id, request.form.get("day_id") or "")
        elif action == "assign":
            meal_plans.assign(db, plan_id, request.form.getlist("variants"))
        elif action == "delete":
            meal_plans.delete_plan(db, plan_id)
            db.commit()
            return redirect(url_for("admin_meal_plans", key=key, saved="The plan was deleted."))
        db.commit()
        return redirect(url_for("admin_meal_plan", plan_id=plan_id, key=key, saved="Saved."))

    def _count(name: str) -> int:
        try:
            return max(0, min(int(request.args.get(name) or 2), 60))
        except ValueError:
            return 2

    plan = meal_plans.get(db, plan_id, _count("adults"), _count("children"))
    if plan is None:
        abort(404)
    db.commit()
    return render_template(
        "meal_plan.html",
        plan=plan,
        bases=meal_plans.BASES,
        all_trips=meal_plans.trips(),
        error=error,
        notice=(request.args.get("saved") or "").strip() or None,
    )


@app.route("/admin/suppliers", methods=["GET", "POST"])
def admin_suppliers():
    """The hotels and camps the reservations and ticketing desks book with.

    The contacts live in the database, so a number that changed is corrected here
    rather than in the code. The list in suppliers.py is only the seed and the
    fallback: if the database is unreachable the page still renders what the desk
    needs to dial, it just cannot be edited until the connection is back.
    """
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    query = (request.args.get("q") or "").strip()
    error = None

    db = None
    try:
        db = get_db()
        suppliers.seed(db)
        # A place added to the list in code reaches a table that already has
        # rows here, so a new hotel can be visited without a database edit.
        suppliers.add_missing(db)
        # A number checked later goes onto the contact that has none, and never
        # over one the office typed.
        suppliers.fill_blanks(db)
        # A B&B found for the guest page has to be on this list before anybody
        # can ring it or chase it, so the two are kept in step here.
        bnbs.sync(db)
        db.commit()
    except site_db.StoreUnavailable:
        db = None
        app.logger.warning("Supplier contacts running from the list in code")

    if request.method == "POST":
        if not can("bookings.update"):
            abort(403)
        if db is None:
            abort(503)
        action = (request.form.get("action") or "save").strip()
        fields = {name: request.form.get(name, "") for name in suppliers.COLUMNS}
        try:
            if action == "visit":
                suppliers.log_visit(
                    db,
                    request.form.get("supplier_id", ""),
                    visited_on=request.form.get("visited_on", ""),
                    note=request.form.get("note", ""),
                    follow_up_on=request.form.get("follow_up_on", ""),
                    follow_up_note=request.form.get("follow_up_note", ""),
                    by=(current_actor() or {}).get("name") or "team",
                    commission=request.form.get("commission", ""),
                )
                saved_name = (
                    "Visit logged. Its follow-up now sits on that contact."
                )
            elif action == "photo-save":
                # A picture address the office pasted from the property's own
                # site. The guest card shows it, credited to the property.
                contact_id = (request.form.get("supplier_id") or "").strip()
                problem = suppliers.save_photo(
                    db, contact_id, request.form.get("photo_url")
                )
                if problem:
                    raise ValueError(problem)
                saved_name = (
                    "Picture saved. The guest card shows it."
                    if (request.form.get("photo_url") or "").strip()
                    else "Picture taken off that contact."
                )
            elif action in ("room-add", "room-delete"):
                # A room and what the property charges for it. Kept apart from
                # the contact's own single rate, so a double and a suite can be
                # quoted at their own prices.
                contact_id = (request.form.get("supplier_id") or "").strip()
                if not contact_id:
                    raise ValueError("Pick the contact before saving a room.")
                if action == "room-add":
                    suppliers.save_room(db, contact_id, request.form)
                    saved_name = "Room price saved. The guest page shows it with our commission added."
                else:
                    suppliers.delete_room(db, contact_id, request.form.get("room_id"))
                    saved_name = "Room removed from that contact."
            elif action == "add":
                new_contact = suppliers.add(db, **fields)
                if "bnb_area" in request.form:
                    bnbs.save_details(db, new_contact["id"], request.form)
                elif "commission" in request.form:
                    suppliers.save_commission(
                        db, new_contact["id"], request.form.get("commission")
                    )
                if "rate_amount" in request.form:
                    suppliers.save_rate(db, new_contact["id"], request.form)
                saved_name = f"{fields['name'].strip()} is on the list."
            else:
                saved = suppliers.save(
                    db, (request.form.get("supplier_id") or "").strip(), **fields
                )
                if saved is None:
                    raise ValueError(
                        "That contact has gone from the list — reload and try again."
                    )
                if "bnb_area" in request.form:
                    bnbs.save_details(db, saved["id"], request.form)
                elif "commission" in request.form:
                    suppliers.save_commission(
                        db, saved["id"], request.form.get("commission")
                    )
                if "rate_amount" in request.form:
                    suppliers.save_rate(db, saved["id"], request.form)
                saved_name = (
                    f"{saved['name']} is updated. The next person who opens "
                    "this page sees the new details."
                )
            db.commit()
        except ValueError as exc:
            db.rollback()
            error = str(exc)
        except Exception:  # noqa: BLE001 - a bad save must not lose the page
            db.rollback()
            app.logger.exception("Supplier contact save failed")
            error = "That contact could not be saved just now. Try again in a moment."
        else:
            app.logger.info("Supplier page saved: %s", saved_name)
            return redirect(
                url_for("admin_suppliers", key=key, q=query or None, saved=saved_name),
                code=303,
            )

    due_this_week = []
    no_photo = 0
    room_prices = {}
    if db is not None:
        # Read every contact first, so the follow-ups due this week are the
        # whole list's, not just whatever the search box happens to be showing.
        everyone = suppliers.listing(db)
        visits = suppliers.visits_for(db, [row["id"] for row in everyone])
        guests = bnbs.details_for(db, [row["id"] for row in everyone])
        try:
            room_prices = suppliers.rooms_by_hotel(db)
        except Exception:  # noqa: BLE001 - a page without room prices still opens
            app.logger.exception("Room prices could not be read")
        for row in everyone:
            row["visits"] = visits.get(row["id"], [])
            row["bnb"] = guests.get(row["id"], {})
            row["rooms"] = room_prices.get(row["id"], [])
            row["due_count"] = sum(
                1 for visit in row["visits"] if visit["due_this_week"]
            )
        due_this_week = suppliers.follow_ups_due(everyone, visits)
        # How many properties still have no picture, so the desk can see the job
        # that is left without opening every contact.
        no_photo = sum(
            1
            for row in everyone
            if row["website"]
            and not row["photo_url"]
            and row["area"] not in ("flights", "bed-and-breakfast")
        )
        rows = everyone
        if query:
            matched = {row["id"] for row in suppliers.listing(db, query)}
            rows = [row for row in everyone if row["id"] in matched]
        db.commit()
        groups = suppliers.grouped_from(rows)
        total = len(rows)
        all_names = [row["name"] for row in everyone]
    else:
        found = suppliers.search(query)
        total = len(found)
        groups = [
            (label, [row for row in found if row["area"] == slug])
            for slug, label in suppliers.AREAS
        ]
        groups = [(label, rows) for label, rows in groups if rows]
        all_names = [row["name"] for row in found]

    # Nothing found is usually a spelling, not a missing hotel: offer the closest
    # names so the desk can click through instead of retyping.
    hints = search_hints.suggest(query, all_names) if query and not total else []

    return render_template(
        "suppliers.html",
        groups=groups,
        total=total,
        query=query,
        hints=hints,
        due_this_week=due_this_week,
        today=date.today().isoformat(),
        checked=suppliers.CHECKED,
        areas=suppliers.AREAS,
        bnb_areas=bnbs.AREAS,
        no_photo=no_photo,
        room_currencies=suppliers.ROOM_CURRENCIES,
        editable=db is not None,
        can_edit=can("bookings.update"),
        error=error,
        saved=(request.args.get("saved") or "").strip(),
        key=key,
    )


@app.route("/admin/rooms/quick", methods=["GET", "POST"])
def admin_rooms_quick():
    """Type a hotel's room rate in on one line, so it joins the cheapest lists.

    A hotel appears here until somebody writes one room rate against it. The
    figure typed is the property's own, before our commission, exactly as the
    room form on the contacts page records it.
    """
    denied = require_permission("bookings.update")
    if denied is not None:
        return denied
    key = (request.args.get("key") or request.form.get("key") or "").strip()
    saved = ""
    error = ""
    if request.method == "POST":
        try:
            db = get_db()
            suppliers.save_room(db, request.form.get("supplier_id"), request.form)
            db.commit()
            saved = (request.form.get("name") or "That room").strip()
        except Exception:  # noqa: BLE001 - a bad save must not lose the page
            try:
                db.rollback()
            except Exception:  # noqa: BLE001
                pass
            app.logger.exception("A quick room rate could not be saved")
            error = "That room could not be saved just now. Try again in a moment."
        else:
            return redirect(
                url_for("admin_rooms_quick", key=key, saved=saved or None), code=303
            )

    rows = []
    total = 0
    try:
        db = get_db()
        rows = db.execute(
            "SELECT s.id, s.name, s.kind, s.area, s.bnb_place, s.website, s.photo_url "
            "FROM supplier s WHERE s.area NOT IN ('flights', 'bed-and-breakfast') "
            "AND NOT s.bnb_listed AND COALESCE(s.rate_amount, 0) = 0 "
            "AND NOT EXISTS (SELECT 1 FROM supplier_room r WHERE r.supplier_id = s.id) "
            "ORDER BY s.area, s.name"
        ).fetchall()
        # The desk works the places we sell most first: the Mara, then the coast.
        rows = sorted(
            rows, key=lambda r: (room_board.CALL_ORDER.get(r["area"], 9), r["name"])
        )
        total = len(rows)
        if not request.args.get("all"):
            rows = rows[:20]
        db.commit()
    except site_db.StoreUnavailable:
        app.logger.warning("The quick room list is unavailable")

    return render_template(
        "admin_rooms_quick.html",
        rows=rows,
        total=total,
        shown=len(rows),
        key=key,
        saved=(request.args.get("saved") or saved).strip(),
        error=error,
        area_labels=suppliers.AREA_LABELS,
        room_currencies=suppliers.ROOM_CURRENCIES,
    )


@app.route("/admin/rooms")
def admin_rooms():
    """Room rates by kind of room and board basis, cheapest first.

    The guest says what room they want; this page answers who sells it, on which
    board, at what price, with the three cheapest marked as the ones to quote.
    A property with no figure is on the call list at the foot of the page.
    """
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = (request.args.get("key") or "").strip()
    wanted = (request.args.get("type") or "").strip()
    basis = (request.args.get("board") or "").strip()
    groups = []
    missing = []
    try:
        db = get_db()
        groups = room_board.board(db)
        missing = room_board.unconfirmed(db)
        db.commit()
    except site_db.StoreUnavailable:
        app.logger.warning("Room rates unavailable")
    if wanted:
        groups = [group for group in groups if group["type"] == wanted]
    if basis:
        groups = [group for group in groups if group["board"] == basis]
    return render_template(
        "admin_rooms.html",
        groups=groups,
        missing=missing,
        key=key,
        wanted=wanted,
        basis=basis,
        room_types=[(slug, label) for slug, label, _w in room_board.ROOM_TYPES],
        boards=[(slug, label) for slug, label, _w in room_board.BOARDS],
    )


@app.route("/admin/live-rates", methods=["GET", "POST"])
def admin_live_rates():
    """What each property's own website shows today, beside the rate we hold.

    A press reads a few pages at a time, because each read waits on somebody
    else's server. The check never writes to the rate book: it records what the
    page said, with the address and the minute, so a person can decide.
    """
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    batch = 6
    checked = 0
    if request.method == "POST":
        try:
            db = get_db()
            if request.form.get("check") == "all":
                waiting = db.execute(
                    "SELECT s.id, s.name, s.website FROM supplier s"
                    " LEFT JOIN live_rate l ON l.supplier_id = s.id"
                    " WHERE s.website IS NOT NULL AND s.website <> ''"
                    " ORDER BY l.checked_at NULLS FIRST, s.name LIMIT ?",
                    (batch,),
                ).fetchall()
                for row in waiting:
                    live_rates.check_supplier(db, row)
                    checked += 1
            elif request.form.get("supplier_id"):
                row = db.execute(
                    "SELECT id, name, website FROM supplier WHERE id = ?",
                    (request.form.get("supplier_id"),),
                ).fetchone()
                if row:
                    live_rates.check_supplier(db, row)
                    checked = 1
            db.commit()
        except site_db.StoreUnavailable:
            app.logger.warning("Live hotel check unavailable")
    rows = []
    try:
        db = get_db()
        rows = live_rates.rows(db)
        db.commit()
    except site_db.StoreUnavailable:
        app.logger.warning("Live hotel check list unavailable")
    return render_template(
        "admin_live_rates.html", rows=rows, key=key, batch=batch, checked=checked
    )


@app.route("/admin/enquiries", methods=["GET", "POST"])
def admin_enquiries():
    """The written price enquiries, and what has happened to each one.

    Every property whose page showed no price gets a letter. This page says
    whether that letter is not sent yet, sent, chased, or answered, so the desk
    can see what is still open without reading through a folder of files.
    """
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    wanted = (request.values.get("status") or "").strip()
    notice = ""
    error = ""

    if request.method == "POST":
        if not can("bookings.update"):
            error = "You can read this list but not change it."
        else:
            try:
                db = get_db()
                if enquiries.mark(
                    db,
                    request.form.get("supplier_id", ""),
                    request.form.get("status", ""),
                    request.form.get("note"),
                ):
                    status = request.form.get("status", "")
                    notice = f"Marked {enquiries.LABELS.get(status, status).lower()}."
                else:
                    error = "That property is not on the list."
                db.commit()
            except site_db.StoreUnavailable:
                error = "The enquiry list could not be saved just now."

    rows: list[dict] = []
    totals = {status: 0 for status in enquiries.STATUSES}
    totals["all"] = 0
    try:
        db = get_db()
        rows = enquiries.rows(db, wanted)
        totals = enquiries.counts(db)
        db.commit()
    except site_db.StoreUnavailable:
        app.logger.warning("Price enquiry list unavailable")

    return render_template(
        "admin_enquiries.html",
        rows=rows,
        totals=totals,
        key=key,
        wanted=wanted,
        statuses=[(status, enquiries.LABELS[status]) for status in enquiries.STATUSES],
        notice=notice,
        error=error,
    )


@app.route("/admin/suppliers/enquiries", methods=["GET", "POST"])
def admin_supplier_enquiries():
    """The rate enquiries waiting to go out, with a button that sends them.

    The letters ask a lodge for its net rate and commission and an airline for
    its fares. They stay here rather than in somebody's sent mail so the same
    letter can go out again next season, with the sender's name and the
    Company's KRA PIN and TRA licence filled in from what is already stored.
    """
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    actor = current_actor() or {}
    signer = (actor.get("name") or "").strip()

    try:
        profile = company.load(get_db())
    except site_db.StoreUnavailable:
        profile = company.blank()

    gaps = rate_enquiries.missing(profile, signer)
    notice = ""
    error = ""

    if request.method == "POST":
        if not can("bookings.update"):
            abort(403)
        draft = rate_enquiries.find((request.form.get("draft") or "").strip())
        if draft is None:
            error = "That draft is not on the list any more — reload the page."
        elif gaps:
            error = (
                "Nothing was sent. Fill in "
                + ", ".join(gaps)
                + " first, so the supplier sees a complete letter."
            )
        else:
            filled = {d["key"]: d for d in rate_enquiries.rendered(profile, signer)}
            one = filled[draft["key"]]
            ok, message = send_supplier_enquiry(
                one["to"], one["cc"], one["subject"], one["body"]
            )
            if ok:
                notice = message
                app.logger.info(
                    "Supplier enquiry sent: %s to %s by %s",
                    draft["key"],
                    one["to"],
                    signer or "team",
                )
            else:
                error = message

    return render_template(
        "admin_rate_enquiries.html",
        drafts=rate_enquiries.rendered(profile, signer),
        gaps=gaps,
        signed_in_as=signer,
        notice=notice,
        error=error,
        can_send=can("bookings.update"),
        key=key,
    )


@app.route("/admin/suppliers.csv")
def admin_suppliers_csv():
    """Every hotel, airline and B&B contact as a spreadsheet you can open."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    try:
        db = get_db()
        suppliers.seed(db)
        suppliers.add_missing(db)
        suppliers.fill_blanks(db)
        rows = suppliers.listing(db)
        db.commit()
    except site_db.StoreUnavailable:
        # Same as the page: the list in code is better than no download at all.
        app.logger.warning("Contacts download running from the list in code")
        rows = suppliers.search("")
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["Area", "Name", "Type", "Phone", "Email", "Website", "Before you call"]
    )
    for row in rows:
        writer.writerow(
            [
                row.get("area_label") or row.get("area"), row.get("name"),
                row.get("kind"), row.get("phone"), row.get("email"),
                row.get("website"), row.get("note"),
            ]
        )
    filename = f"xpresstours-contacts-{date.today().isoformat()}.csv"
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/admin/activity")
def admin_activity():
    """The owner's short report: who signed in, for how long, and what they changed."""
    # The owner alone: nobody else sees who signed in or what they did.
    denied = require_permission("team.activity")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    try:
        days = int(request.args.get("days", "7"))
    except (TypeError, ValueError):
        days = 7
    if days not in (1, 7, 30):
        days = 7

    db = get_db()
    visits = audit.sessions(db, days=days)
    events = audit.activity(db, days=days)
    return render_template(
        "activity.html",
        visits=visits,
        events=events,
        totals=audit.summary(visits),
        days=days,
        days_options=(1, 7, 30),
        time_on=audit.time_on,
        still_here=audit.still_here,
        key=key,
    )


@app.route("/admin/team", methods=["GET", "POST"])
def admin_team():
    """The owner's list of back-office accounts, and the form that adds one."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    error = request.args.get("error", "")

    if request.method == "POST":
        try:
            created = team.create(
                db,
                email=request.form.get("email"),
                full_name=request.form.get("full_name"),
                password=request.form.get("password"),
                level=request.form.get("level"),
                role=request.form.get("role"),
                phone=request.form.get("phone"),
            )
            db.commit()
            app.logger.info("Team account created for %s", created["email"])
            return redirect(
                url_for("admin_team", key=key, created=created["email"]), code=303
            )
        except team.TeamError as exc:
            db.rollback()
            error = str(exc)

    return (
        render_template(
            "team.html",
            members=team.users(db),
            levels=team.LEVELS,
            job_roles=team.JOB_ROLES,
            job_notes=team.JOB_NOTES,
            job_access=team.JOB_ACCESS,
            key=key,
            error=error,
            created=request.args.get("created", ""),
            changed=request.args.get("changed", ""),
        ),
        400 if error else 200,
    )


@app.route("/admin/team/list.pdf")
def admin_team_list_pdf():
    """The team list as one printable sheet for the office wall.

    Everybody on the Accounts page, with the job, what the job covers and how to
    reach them. The wording comes from the same place the Accounts page reads, so
    a printed copy cannot drift from the account it describes.
    """
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    people = staff_records.people(get_db())
    # One block a person rather than a table: the wall copy is read standing up,
    # and a description squeezed into a table column breaks mid-word.
    lines: list[str] = []
    for person in people:
        name = person["full_name"] + ("" if person["is_active"] else " (paused)")
        lines += [
            f"### {name} — {person['role_label']}",
            f"**Phone:** {person['phone'] or 'no number on file'} · "
            f"**Email:** {person['email']} · {person['level_label']}",
            "",
            person["job_note"] or "No job set on the Accounts page.",
            f"What they can see: {person['job_access'] or 'nothing until a job is set.'}",
            "",
        ]
    if not people:
        lines.append("No named accounts yet.")
    markdown = "\n".join(
        [
            *lines,
            "*Printed from the Accounts page. A paused person cannot sign in. "
            "Print this again after a change there, so the wall copy matches.*",
        ]
    )
    doc = {
        "title": "XpressTours team — who does what",
        "kind": f"Printed {date.today():%-d %B %Y} · keep this copy at the office",
        "markdown": markdown,
    }
    pdf = agreement_pdf.pack_pdf(
        [{"doc": doc, "body": agreement_docs.body_html(doc)}],
        "XpressTours team",
        stamp=False,
    )
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="xpresstours-team-list.pdf"',
            "Content-Length": str(len(pdf)),
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/margins")
def admin_margins():
    """What each booking leaves after the operator has been paid.

    The bringing-in figure is what the guest is charged, taken from the same
    function the pay pages use, so it matches the deposit and the balance. The
    cost is the net on every hotel stay and every operator line recorded against
    the booking. A booking with no costs recorded shows as unknown rather than as
    a 100% margin, because nothing has been filled in yet.
    """
    denied = require_permission("money.view")
    if denied is not None:
        return denied
    db = get_db()
    key = request.args.get("key", "")
    rows: list[dict] = []
    totals = {
        "revenue": 0,
        "cost": 0,
        "margin": 0,
        "counted": 0,
        "unrecorded": 0,
        "recorded": 0,
        "recorded_revenue": 0,
        "recorded_margin": 0,
    }
    for booking in site_bookings.search(db, limit=500):
        if booking["status"] == "cancelled":
            continue
        revenue = payable_total_kes(booking)
        hotel = db.execute(
            "SELECT COALESCE(SUM(net_minor), 0) AS net, COUNT(*) AS n "
            "FROM hotel_stay WHERE reference = %s AND status <> 'void'",
            (booking["reference"],),
        ).fetchone()
        operators = db.execute(
            "SELECT COALESCE(SUM(net_minor), 0) AS net, COUNT(*) AS n "
            "FROM booking_cost WHERE reference = %s AND status <> 'void'",
            (booking["reference"],),
        ).fetchone()
        lines = int(hotel["n"] or 0) + int(operators["n"] or 0)
        cost = (float(hotel["net"] or 0) + float(operators["net"] or 0)) / 100
        margin = pct = None
        if revenue is not None:
            margin = revenue - cost
            pct = (margin / revenue * 100) if revenue else None
        row = {
            "reference": booking["reference"],
            "name": booking["full_name"],
            "package": booking["package_name"],
            "service": booking["service"],
            "travel_date": booking["travel_date"],
            "revenue": revenue,
            "cost": int(round(cost)),
            "lines": lines,
            "margin": None if margin is None else int(round(margin)),
            "pct": None if pct is None else round(pct, 1),
            "recorded": lines > 0,
        }
        rows.append(row)
        if margin is None:
            continue
        totals["counted"] += 1
        totals["revenue"] += revenue or 0
        totals["cost"] += row["cost"]
        totals["margin"] += row["margin"]
        if not row["recorded"]:
            totals["unrecorded"] += 1
            continue
        # The percentage is measured only on the bookings whose costs are on
        # file, so an empty cost sheet cannot read as profit.
        totals["recorded"] += 1
        totals["recorded_revenue"] += revenue or 0
        totals["recorded_margin"] += row["margin"]
    totals["pct"] = (
        round(totals["recorded_margin"] / totals["recorded_revenue"] * 100, 1)
        if totals["recorded_revenue"]
        else None
    )
    return render_template(
        "admin_margins.html",
        rows=rows,
        totals=totals,
        key=key,
    )


@app.route("/admin/staff-records", methods=["GET", "POST"])
def admin_staff_records():
    """Who does what, the job description behind it, and the paperwork on file.

    The job description is the role's own wording, so it is shown from team.py
    rather than stored per person: changing the job on the Accounts page
    changes the description here. What is saved is the signed paperwork — the
    contract, any agreement, the confidentiality undertaking and the job
    description handed over — with its dates, so nothing quietly runs out.
    """
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    error = ""

    if request.method == "POST":
        action = (request.form.get("action") or "add").strip()
        try:
            if action == "delete":
                if not staff_records.delete(db, request.form.get("document_id")):
                    raise ValueError(
                        "That entry has already gone — reload the page and check."
                    )
                db.commit()
                return redirect(
                    url_for(
                        "admin_staff_records",
                        key=key,
                        saved="That entry is off the list.",
                    ),
                    code=303,
                )
            if action == "edit":
                title = staff_records.update(
                    db,
                    request.form.get("document_id"),
                    kind=request.form.get("kind"),
                    title=request.form.get("title"),
                    signed_on=request.form.get("signed_on"),
                    starts_on=request.form.get("starts_on"),
                    ends_on=request.form.get("ends_on"),
                    note=request.form.get("note"),
                )
                db.commit()
                app.logger.info("Staff paperwork corrected: %s", title)
                return redirect(
                    url_for(
                        "admin_staff_records", key=key, saved=f"{title} is updated."
                    ),
                    code=303,
                )
            if action == "attach":
                name = staff_records.attach(
                    db, request.form.get("document_id"), request.files.get("file")
                )
                db.commit()
                return redirect(
                    url_for(
                        "admin_staff_records",
                        key=key,
                        saved=f"{name} is kept with that entry.",
                    ),
                    code=303,
                )
            if action == "detach":
                if not staff_records.detach(db, request.form.get("document_id")):
                    raise ValueError(
                        "That entry has already gone — reload the page and check."
                    )
                db.commit()
                return redirect(
                    url_for(
                        "admin_staff_records",
                        key=key,
                        saved="The scan is off that record. Its dates are still there.",
                    ),
                    code=303,
                )
            # One dropdown carries both kinds of other party: "user:<id>" for a
            # member of staff, "supplier:<id>" for a hotel, camp or airline.
            owner = (request.form.get("owner") or "").strip()
            user_id = supplier_id = ""
            if owner.startswith("supplier:"):
                supplier_id = owner.split(":", 1)[1]
            elif owner.startswith("user:"):
                user_id = owner.split(":", 1)[1]
            else:  # an older form, or a page kept open while this shipped
                user_id = request.form.get("user_id") or ""
            title = staff_records.add(
                db,
                user_id=user_id,
                supplier_id=supplier_id,
                kind=request.form.get("kind"),
                title=request.form.get("title"),
                signed_on=request.form.get("signed_on"),
                starts_on=request.form.get("starts_on"),
                ends_on=request.form.get("ends_on"),
                note=request.form.get("note"),
                by=(current_actor() or {}).get("name") or "team",
            )
            db.commit()
            app.logger.info("Staff paperwork recorded: %s", title)
            return redirect(
                url_for(
                    "admin_staff_records", key=key, saved=f"{title} is on file."
                ),
                code=303,
            )
        except ValueError as exc:
            db.rollback()
            error = str(exc)
        except Exception:  # noqa: BLE001 - a bad save must not lose the page
            db.rollback()
            app.logger.exception("Staff paperwork save failed")
            error = "That could not be saved just now. Try again in a moment."

    people = staff_records.people(db)
    return (
        render_template(
            "staff_records.html",
            people=people,
            documents=staff_records.documents(db),
            ready_documents=agreement_docs.summary(),
            job_descriptions=agreement_docs.roles(),
            jobs=agreement_docs.jobs(),
            interview_sheets=agreement_docs.interviews(),
            hotels=staff_records.hotels(db),
            kinds=staff_records.DOC_KINDS,
            uncovered=[person for person in people if not person["covered"]],
            reminder_to=", ".join(notify_recipients()),
            warning_days=CONTRACT_WARNING_DAYS,
            today=date.today().isoformat(),
            key=key,
            error=error,
            saved=request.args.get("saved", ""),
        ),
        400 if error else 200,
    )


@app.route("/admin/staff-records.csv")
def admin_staff_records_csv():
    """The paperwork as a spreadsheet, one row per person at least.

    Everybody on the team appears even with nothing recorded yet, so the sheet
    can be worked down as a checklist rather than only showing what is done.
    """
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "Person", "Job", "Level", "Paperwork", "Type", "Signed",
            "Starts", "Ends", "Standing", "Signed copy", "Note", "Recorded by",
        ]
    )
    db = get_db()
    for person in staff_records.people(db):
        recorded = person["documents"]
        if not recorded:
            writer.writerow(
                [
                    person["full_name"], person["role_label"],
                    person["level_label"], "No paperwork recorded", "",
                    "", "", "", "Nothing on file", "",
                    "Add the contract once it is signed.", "",
                ]
            )
            continue
        for row in recorded:
            writer.writerow(
                [
                    person["full_name"], person["role_label"],
                    person["level_label"], row.get("title"),
                    row.get("kind_label"), row.get("signed_on"),
                    row.get("starts_on"), row.get("ends_on"), row.get("status"),
                    "Attached" if row.get("file_name") else "Not attached",
                    row.get("note"), row.get("created_by"),
                ]
            )
    # The hotels and suppliers sign the same kind of paperwork, so their
    # agreements belong on the same sheet rather than a separate one.
    for row in staff_records.documents(db):
        if not row.get("owner_is_supplier"):
            continue
        writer.writerow(
            [
                row.get("owner_name"), "Hotel or supplier", row.get("supplier_area"),
                row.get("title"), row.get("kind_label"), row.get("signed_on"),
                row.get("starts_on"), row.get("ends_on"), row.get("status"),
                "Attached" if row.get("file_name") else "Not attached",
                row.get("note"), row.get("created_by"),
            ]
        )
    filename = f"xpresstours-staff-records-{date.today().isoformat()}.csv"
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def _logo_data_uri() -> str:
    """The company mark as a data URI, so a downloaded draft still carries it."""
    path = os.path.join(BASE_DIR, "static", "img", "logo-compass.svg")
    try:
        with open(path, "rb") as handle:
            return "data:image/svg+xml;base64," + base64.b64encode(handle.read()).decode()
    except OSError:
        return ""


@app.route("/admin/agreements/<doc_key>")
def admin_agreement_doc(doc_key: str):
    """One of the ready-made agreements, ready to print or save as a PDF."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    doc = agreement_docs.get(doc_key)
    if doc is None:
        abort(404)
    return render_template(
        "agreement_doc.html",
        docs=[
            {"doc": doc, "body": agreement_docs.body_html(doc, company.load(get_db()))}
        ],
        key=request.args.get("key", ""),
        download=False,
        download_url=url_for(
            "admin_agreement_doc_file", doc_key=doc["key"], key=request.args.get("key", "")
        ),
    )


@app.route("/admin/agreements/<doc_key>/download")
def admin_agreement_doc_file(doc_key: str):
    """The same agreement as a file the office can keep, send or print later."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    doc = agreement_docs.get(doc_key)
    if doc is None:
        abort(404)
    page = render_template(
        "agreement_doc.html",
        docs=[
            {"doc": doc, "body": agreement_docs.body_html(doc, company.load(get_db()))}
        ],
        key=request.args.get("key", ""),
        download=True,
        download_url="",
    )
    return Response(
        page,
        content_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{doc["filename"]}"',
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/agreements/supplier-pack")
def admin_agreement_pack():
    """The email, the summary and the agreement as one pack, ready to print."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    docs = agreement_docs.pack(company=company.load(get_db()))
    if not docs:
        abort(404)
    return render_template(
        "agreement_doc.html",
        docs=docs,
        key=request.args.get("key", ""),
        download=False,
        download_url=url_for("admin_agreement_pack_file", key=request.args.get("key", "")),
        download_note=(
            "The download is a PDF file: attach it to an email and it opens "
            "the same way everywhere."
        ),
    )


@app.route("/admin/agreements/supplier-pack/download")
def admin_agreement_pack_file():
    """The pack as one file: each document starts on its own sheet."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    docs = agreement_docs.pack(company=company.load(get_db()))
    if not docs:
        abort(404)
    pdf = agreement_pdf.pack_pdf(docs, "Partner pack — hotels, camps and suppliers")
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="xpresstours-partner-pack.pdf"',
            "Content-Length": str(len(pdf)),
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/agreements/new-staff-pack")
def admin_agreement_new_staff_pack():
    """The welcome email, job description, contract and undertaking as one pack."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    role = request.args.get("role") or agreement_docs.default_role()
    docs = agreement_docs.new_staff_pack(role, company.load(get_db()))
    if not docs:
        abort(404)
    key = request.args.get("key", "")
    return render_template(
        "agreement_doc.html",
        docs=docs,
        key=key,
        download=False,
        download_url=url_for("admin_agreement_new_staff_pack_file", role=role, key=key),
    )


@app.route("/admin/agreements/new-staff-pack/download")
def admin_agreement_new_staff_pack_file():
    """The new-staff pack as one file: each document starts on its own sheet."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    role = request.args.get("role") or agreement_docs.default_role()
    docs = agreement_docs.new_staff_pack(role, company.load(get_db()))
    if not docs:
        abort(404)
    page = render_template(
        "agreement_doc.html",
        docs=docs,
        key=request.args.get("key", ""),
        download=True,
        download_url="",
    )
    return Response(
        page,
        content_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="xpresstours-new-staff-{role}.html"'
            ),
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/agreements/interview-pack")
def admin_agreement_interview_pack():
    """One job's interview sheet, job description and contract, ready to print.

    The interviewer takes one file into the room: the questions on top, then the
    job as it is written, then the contract that follows if the candidate is
    taken on.
    """
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    role = request.args.get("role") or agreement_docs.default_role()
    docs = agreement_docs.recruitment_pack(role, company.load(get_db()))
    if not docs:
        abort(404)
    key = request.args.get("key", "")
    return render_template(
        "agreement_doc.html",
        docs=docs,
        key=key,
        download=False,
        download_url=url_for(
            "admin_agreement_interview_pack_file", role=role, key=key
        ),
        download_note=(
            "The download is a PDF file, one document to a sheet: print it and "
            "take it into the interview."
        ),
    )


@app.route("/admin/agreements/interview-pack/download")
def admin_agreement_interview_pack_file():
    """The interview pack as one PDF, each document starting on its own sheet."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    role = request.args.get("role") or agreement_docs.default_role()
    if role not in team.JOB_ROLES:
        abort(404)
    docs = agreement_docs.recruitment_pack(role, company.load(get_db()))
    if not docs:
        abort(404)
    pdf = agreement_pdf.pack_pdf(
        docs, f"Interview pack — {team.JOB_ROLES[role]}"
    )
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="xpresstours-interview-pack-{role}.pdf"'
            ),
            "Content-Length": str(len(pdf)),
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/company", methods=["GET", "POST"])
def admin_company():
    """XpressTours' own details, written once and printed on every agreement."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    db = get_db()
    notice = None
    if request.method == "POST":
        company.save(db, request.form)
        notice = "Saved. Every agreement from now on carries these details."
    values = company.load(db)
    return render_template(
        "company.html",
        company=values,
        missing=company.missing(values),
        notice=notice,
        key=request.values.get("key", ""),
    )


# ------------------------------------------------------------------- leave


def leave_when(row) -> str:
    """“2 Mar 2026, one day” or “2 Mar to 6 Mar 2026, five days”."""
    start, end = leave.pretty(row["starts_on"]), leave.pretty(row["ends_on"])
    days = row["days"]
    word = "day" if days == 1 else "days"
    if row["starts_on"] == row["ends_on"]:
        return f"{start}, one {word}" if days == 1 else f"{start}, {days} {word}"
    return f"{start} to {end}, {days} {word}"


def _decorate_leave(rows) -> list[dict]:
    """Add the dates as the page reads them to each row."""
    for row in rows:
        row["when"] = leave_when(row)
        row["starts_pretty"] = leave.pretty(row["starts_on"])
        row["ends_pretty"] = leave.pretty(row["ends_on"])
        row["raised_pretty"] = leave.pretty(row.get("raised_on"))
    return rows


def leave_approvers(db) -> list[str]:
    """Whoever can approve leave: the managers and the owner's own account."""
    try:
        rows = db.execute(
            "SELECT email FROM team_user "
            "WHERE is_active AND permission_level IN ('manager', 'owner') "
            "ORDER BY full_name"
        ).fetchall()
    except Exception as exc:  # noqa: BLE001 - a missing mail is not a lost request
        app.logger.warning("Could not read the leave approvers: %s", exc)
        rows = []
    addresses = [row["email"] for row in rows if row["email"]]
    return addresses or notify_recipients()


def _send_team_mail(recipients, subject, text, html, event: str) -> bool:
    """Send one internal email. Never raises, and says whether it went."""
    recipients = [address for address in recipients if address]
    if not recipients:
        app.logger.warning("Leave email not sent: nobody to send it to")
        return False
    settings = smtp_settings()
    if settings["password"].startswith("PASTE-"):
        return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Date"] = formatdate(localtime=True)
    message["X-Event"] = event
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=15)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=15)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001
        app.logger.error("Leave email failed to send — %s", exc)
        return False
    return True


def _leave_paragraphs(lines) -> str:
    return "".join(
        f'<p style="margin:0 0 12px;font-size:15px;line-height:1.6;color:#2c332f;">{line}</p>'
        for line in lines
    )


def send_leave_request(row, approvers) -> bool:
    """Tell the managers somebody has asked for leave."""
    subject = f"Leave request — {row['person_name']}, {leave_when(row)}"
    text = (
        f"{row['person_name']} has asked for {row['type_label'].lower()}: {leave_when(row)}.\n\n"
        f"Reason: {row['reason'] or 'none given'}\n\n"
        "Approve or decline it on the Leave page."
    )
    html = _email_shell(
        "Leave",
        f"{escape(row['person_name'])} has asked for leave",
        escape(leave_when(row)),
        _leave_paragraphs(
            [
                f"<strong>{escape(row['type_label'])}</strong> — {escape(leave_when(row))}",
                f"Reason: {escape(row['reason'] or 'none given')}",
                "Approve or decline it on the Leave page, so the person is told either way.",
            ]
        ),
    )
    return _send_team_mail(approvers, subject, text, html, "leave_request")


def send_leave_decision(row, approved: bool) -> bool:
    """Tell the person what the manager decided, and what they have left."""
    verdict = "approved" if approved else "not approved"
    left = ""
    balance_rows = row.get("balance_after") or []
    if balance_rows and balance_rows[0].get("left") is not None:
        left = f" They now have {balance_rows[0]['left']} days left this year."
    note = row.get("decision_note") or ""
    subject = f"Your leave is {verdict} — {leave_when(row)}"
    text = (
        f"Your {row['type_label'].lower()} for {leave_when(row)} has been {verdict}."
        f"{left}\n\n" + (f"From the manager: {note}\n\n" if note else "")
        + "Open the Leave page to see it."
    )
    html = _email_shell(
        "Leave",
        f"Your leave is {verdict}",
        escape(leave_when(row)),
        _leave_paragraphs(
            [
                f"Your <strong>{escape(row['type_label'].lower())}</strong> for "
                f"{escape(leave_when(row))} has been {verdict}.{escape(left)}",
                *([f"From the manager: {escape(note)}"] if note else []),
            ]
        ),
    )
    return _send_team_mail([row["person_email"]], subject, text, html, "leave_decision")


def send_leave_reminders(waiting, coming, approvers) -> bool:
    """One daily nudge: requests nobody has answered, leave that starts soon."""
    lines, subjects = [], []
    if waiting:
        subjects.append(f"{len(waiting)} leave request(s) waiting")
        lines.append("<strong>Waiting for a decision</strong>")
        lines += [
            f"{escape(row['person_name'])} — {escape(row['type_label'].lower())}, "
            f"{escape(leave_when(row))}"
            for row in waiting
        ]
    if coming:
        subjects.append(f"{len(coming)} leave date(s) starting soon")
        lines.append("<strong>Starting within three days</strong>")
        lines += [
            f"{escape(row['person_name'])} — {escape(row['type_label'].lower())} "
            f"from {escape(leave.pretty(row['starts_on']))}"
            for row in coming
        ]
    plain = [re.sub(r"<[^>]+>", "", line) for line in lines]
    html = _email_shell(
        "Leave",
        "Leave needs a look",
        "Requests waiting, and dates coming up",
        _leave_paragraphs(lines),
    )
    return _send_team_mail(
        approvers,
        "Leave — " + " and ".join(subjects),
        "\n".join(plain),
        html,
        "leave_reminder",
    )


def run_leave_check(today=None):
    """The daily leave reminder. Safe to re-run: each day is said once."""
    global _leave_checked_on
    today = today or date.today()
    if _leave_checked_on == today:
        return 0
    _leave_checked_on = today

    conn = standalone_db()
    try:
        waiting = leave.awaiting_reminder(conn, today)
        coming = leave.starting_soon(conn, today)
        if not waiting and not coming:
            return 0
        if not send_leave_reminders(waiting, coming, leave_approvers(conn)):
            _leave_checked_on = None
            return 0
        leave.mark_reminded(conn, [row["id"] for row in waiting + coming], today)
        conn.commit()
    except Exception as exc:  # noqa: BLE001 - a failed check must not stop the site
        app.logger.error("Leave reminder check failed — %s", exc)
        _leave_checked_on = None
        return 0
    finally:
        conn.close()

    app.logger.info("Leave reminder emailed for %s item(s)", len(waiting) + len(coming))
    print(
        f"Leave reminder sent: {len(waiting)} waiting, {len(coming)} starting soon.",
        flush=True,
    )
    return len(waiting) + len(coming)


@app.route("/admin/leave", methods=["GET", "POST"])
def admin_leave():
    """Leave: what each person has left, who is away, and the approvals.

    Everybody signed in sees their own balance and books their own leave. The
    approvals, the rota and the public holidays are for the manager: that is the
    ``leave.manage`` capability, held by managers and the owner.
    """
    denied = require_admin()
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    actor = current_actor() or {}
    db = get_db()
    error = ""

    if request.method == "POST":
        action = (request.form.get("action") or "").strip()
        try:
            if action == "request":
                if not actor.get("id"):
                    raise ValueError(
                        "Sign in with your own account to book leave — the access key "
                        "has no name to put on a request."
                    )
                row = leave.add(
                    db,
                    actor["id"],
                    request.form.get("type_code"),
                    request.form.get("starts_on"),
                    request.form.get("ends_on"),
                    request.form.get("reason"),
                )
                db.commit()
                told = send_leave_request(row, leave_approvers(db))
                message = (
                    f"Your {row['type_label'].lower()} — {leave_when(row)} — is with the manager."
                )
                if not told:
                    message += " Email is not set up, so nobody was emailed about it."
                return redirect(
                    url_for("admin_leave", key=key, saved=message), code=303
                )

            if action == "cancel":
                leave.cancel(
                    db,
                    request.form.get("request_id"),
                    None if can("leave.manage") else actor.get("id"),
                )
                db.commit()
                return redirect(
                    url_for("admin_leave", key=key, saved="That leave is cancelled."),
                    code=303,
                )

            if action in (
                "approve",
                "decline",
                "add-holiday",
                "remove-holiday",
                "save-allowances",
            ):
                if not can("leave.manage"):
                    abort(403)

                if action in ("approve", "decline"):
                    approved = action == "approve"
                    row = leave.decide(
                        db,
                        request.form.get("request_id"),
                        approved,
                        request.form.get("decision_note"),
                        f"{actor.get('name', 'Manager')} ({actor.get('email', '')})",
                    )
                    db.commit()
                    told = send_leave_decision(row, approved)
                    message = (
                        f"{row['person_name']}'s leave — {leave_when(row)} — is "
                        f"{'approved' if approved else 'not approved'}."
                    )
                    if not told:
                        message += " Tell them yourself: the email did not go."
                    return redirect(
                        url_for("admin_leave", key=key, saved=message), code=303
                    )

                if action == "add-holiday":
                    row = leave.add_holiday(
                        db,
                        request.form.get("holiday_day"),
                        request.form.get("holiday_name"),
                    )
                    db.commit()
                    return redirect(
                        url_for(
                            "admin_leave",
                            key=key,
                            saved=f"{row['name']} on {leave.pretty(row['day'])} is on the list.",
                        ),
                        code=303,
                    )

                if action == "save-allowances":
                    # Every kind on the page is saved together, so the figures
                    # cannot be left half-changed by one bad number.
                    saved, changed = 0, []
                    for row in leave.types(db):
                        field = f"days_{row['code']}"
                        if field not in request.form:
                            continue
                        before = float(row["days_per_year"] or 0)
                        updated = leave.set_allowance(
                            db, row["code"], request.form.get(field)
                        )
                        saved += 1
                        if float(updated["days_per_year"] or 0) != before:
                            changed.append(updated["label"].lower())
                    db.commit()
                    message = f"{saved} allowances saved."
                    if changed:
                        message += " New figures for " + ", ".join(changed) + "."
                    else:
                        message += " Every figure is as it was."
                    return redirect(
                        url_for("admin_leave", key=key, saved=message), code=303
                    )

                if not leave.remove_holiday(db, request.form.get("holiday_id")):
                    raise ValueError("That holiday has already gone — reload the page.")
                db.commit()
                return redirect(
                    url_for("admin_leave", key=key, saved="That holiday is off the list."),
                    code=303,
                )

            raise ValueError("That button is not one this page knows.")
        except ValueError as exc:
            db.rollback()
            error = str(exc)

    today = date.today()
    me_id = actor.get("id")
    can_approve = can("leave.manage")
    return (
        render_template(
            "leave.html",
            key=key,
            error=error,
            saved=request.args.get("saved", ""),
            actor=actor,
            me_id=me_id,
            today_iso=today.isoformat(),
            can_approve=can_approve,
            types=leave.types(db),
            allowances=[
                {**row, "days_text": "%g" % float(row["days_per_year"] or 0)}
                for row in leave.types(db)
            ],
            my_balance=leave.balance(db, me_id, today) if me_id else [],
            my_requests=_decorate_leave(leave.requests(db, me_id, limit=60))
            if me_id
            else [],
            waiting=_decorate_leave(leave.pending(db)) if can_approve else [],
            coming=_decorate_leave(leave.upcoming(db, 120, today)),
            away=_decorate_leave(leave.away_today(db, today)),
            holidays=[
                {**row, "day_pretty": leave.pretty(row["day"])}
                for row in leave.holidays(db)
            ],
        ),
        400 if error else 200,
    )


# ------------------------------------------------ partner documents to sign


def _pct_from_fraction(value) -> str:
    """A stored 0.12 reads as "12" on paper."""
    try:
        return f"{float(value) * 100:g}"
    except (TypeError, ValueError):
        return ""


def _pct_from_number(value) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return ""


def _partner_values_from_hotel(hotel) -> dict:
    """The blanks of the partner documents, as far as the hotel record knows them."""
    area = (hotel.get("area") or "").strip()
    contact = (hotel.get("contact_name") or "").strip()
    phone = (hotel.get("phone") or "").strip()
    email = str(hotel.get("contact_email") or "").strip()
    return {
        "name": (hotel.get("name") or "").strip(),
        "kind": "Hotel or camp",
        "address": area,
        "county": area,
        "contact_name": contact,
        "contact_line": ", ".join(part for part in (contact, phone, email) if part),
        "phone": phone,
        "email": email,
        "commission": _pct_from_fraction(hotel.get("commission_pct"))
        if can("money.view")
        else "",
        "day": date.today(),
    }


def _partner_values_from_supplier(row) -> dict:
    """The same blanks, filled from a contact the desk visits."""
    area = (row.get("area") or "").strip()
    contact = ""
    phone = (row.get("phone") or "").strip()
    email = (row.get("email") or "").strip()
    return {
        "name": (row.get("name") or "").strip(),
        "kind": (row.get("kind") or "").strip(),
        "address": area,
        "county": area,
        "contact_name": contact,
        "contact_line": ", ".join(part for part in (phone, email) if part),
        "phone": phone,
        "email": email,
        "commission": _pct_from_number(row.get("commission_pct"))
        if can("money.view")
        else "",
        "day": date.today(),
    }


def _partner_documents(values: dict, key: str, download_url: str):
    """The three documents, ready to print, save or hand over to be signed."""
    docs = agreement_docs.partner_pack(values, company.load(get_db()))
    if not docs:
        abort(404)
    return render_template(
        "agreement_doc.html",
        docs=docs,
        key=key,
        download=False,
        download_url=download_url,
        download_note=(
            "The download is a PDF: print it, or send it to be stamped and "
            "signed. Blanks that are still open are details only they can fill."
        ),
    )


def _partner_documents_pdf(values: dict, key: str) -> Response:
    docs = agreement_docs.partner_pack(values, company.load(get_db()))
    if not docs:
        abort(404)
    slug = re.sub(r"[^a-z0-9]+", "-", (values.get("name") or "").lower()).strip("-")
    pdf = agreement_pdf.pack_pdf(docs, f"Partner pack — {values.get('name', '')}")
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="xpresstours-partner-{slug or "documents"}.pdf"'
            ),
            "Content-Length": str(len(pdf)),
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/hotels/<hotel_id>/documents")
def admin_hotel_documents(hotel_id: str):
    """The partner documents for one hotel, filled in from its own record."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    hotel = hotel_portal.get(get_db(), hotel_id)
    if hotel is None:
        abort(404)
    key = request.args.get("key", "")
    return _partner_documents(
        _partner_values_from_hotel(hotel),
        key,
        url_for("admin_hotel_documents_pdf", hotel_id=hotel_id, key=key),
    )


@app.route("/admin/hotels/<hotel_id>/invoices/<invoice_id>.pdf")
def admin_hotel_invoice_pdf(hotel_id: str, invoice_id: str):
    """The invoice as it was emailed: one page, the figures frozen."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    invoice = supplier_invoice.by_id(get_db(), invoice_id)
    if invoice is None:
        abort(404)
    pdf = supplier_invoice.pdf(invoice)
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": (
                f'inline; filename="{supplier_invoice.filename(invoice)}"'
            ),
            "Content-Length": str(len(pdf)),
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/hotels/<hotel_id>/documents.pdf")
def admin_hotel_documents_pdf(hotel_id: str):
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    hotel = hotel_portal.get(get_db(), hotel_id)
    if hotel is None:
        abort(404)
    return _partner_documents_pdf(
        _partner_values_from_hotel(hotel), request.args.get("key", "")
    )


@app.route("/admin/suppliers/<supplier_id>/documents")
def admin_supplier_documents(supplier_id: str):
    """The partner documents for a contact the desk has visited."""
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    row = get_db().execute(
        "SELECT name, area, kind, phone, email, commission_pct FROM supplier "
        "WHERE id = ?::uuid",
        (supplier_id,),
    ).fetchone()
    if row is None:
        abort(404)
    key = request.args.get("key", "")
    return _partner_documents(
        _partner_values_from_supplier(row),
        key,
        url_for("admin_supplier_documents_pdf", supplier_id=supplier_id, key=key),
    )


@app.route("/admin/suppliers/<supplier_id>/documents.pdf")
def admin_supplier_documents_pdf(supplier_id: str):
    denied = require_permission("bookings.view")
    if denied is not None:
        return denied
    row = get_db().execute(
        "SELECT name, area, kind, phone, email, commission_pct FROM supplier "
        "WHERE id = ?::uuid",
        (supplier_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return _partner_documents_pdf(
        _partner_values_from_supplier(row), request.args.get("key", "")
    )


@app.route("/admin/staff-records/<document_id>/draft")
def admin_staff_record_draft(document_id: str):
    """The draft agreement or contract written from one record, ready to print."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    key = request.args.get("key", "")
    try:
        doc = staff_records.get(get_db(), document_id)
    except ValueError:
        abort(404)
    if doc is None:
        abort(404)
    return render_template(
        "staff_record_draft.html",
        draft=drafts.build(doc),
        document_id=document_id,
        key=key,
        download=False,
        logo=_logo_data_uri(),
    )


@app.route("/admin/staff-records/<document_id>/draft/download")
def admin_staff_record_draft_file(document_id: str):
    """The same draft as a file the office can keep, send or print later."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    key = request.args.get("key", "")
    try:
        doc = staff_records.get(get_db(), document_id)
    except ValueError:
        abort(404)
    if doc is None:
        abort(404)
    draft = drafts.build(doc)
    page = render_template(
        "staff_record_draft.html",
        draft=draft,
        document_id=document_id,
        key=key,
        download=True,
        logo=_logo_data_uri(),
    )
    # A file name a Windows machine, a mail client and a phone all accept.
    filename = draft["filename"].encode("ascii", "ignore").decode() or "draft.html"
    return Response(
        page,
        content_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/staff-records/<document_id>/file")
def admin_staff_record_file(document_id: str):
    """The signed scan kept with one record, opened in the browser."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    try:
        found = staff_records.file_for(get_db(), document_id)
    except ValueError:
        abort(404)
    if found is None:
        abort(404)
    return Response(
        found["file_bytes"],
        mimetype=found["file_type"],
        headers={
            "Content-Disposition": f'inline; filename="{found["file_name"]}"',
            "Cache-Control": "private, no-store",
        },
    )


@app.route("/admin/team/update", methods=["POST"])
def admin_team_update():
    """Pause, resume, re-level, re-name, re-password or delete one account."""
    denied = require_permission("team.manage")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    user_id = (request.form.get("user_id") or "").strip()
    action = (request.form.get("action") or "").strip()
    done = ""

    try:
        if action == "pause":
            if not team.set_active(db, user_id, False):
                db.rollback()
                abort(404)
            done = "Account paused — it cannot sign in again until it is switched back on."
        elif action == "resume":
            if not team.set_active(db, user_id, True):
                db.rollback()
                abort(404)
            done = "Account switched back on."
        elif action == "level":
            level = (request.form.get("level") or "").strip()
            if not team.set_level(db, user_id, level):
                db.rollback()
                abort(404)
            done = f"Permission level changed to {team.LEVELS.get(level, level)}."
        elif action == "role":
            role = (request.form.get("role") or "").strip()
            if not team.set_role(db, user_id, role):
                db.rollback()
                abort(404)
            briefing = team.JOB_BRIEFINGS.get(role)
            when = {
                "driver": "they now appear in the driver picker and get the day, departure time and route.",
                "ticketing": "they now appear in the ticketing picker and get the rooms, party and nights.",
                None: "they are not emailed crew briefings.",
            }[briefing]
            done = f"Job changed to {team.JOB_ROLES.get(role, role)} — {when}"
        elif action == "phone":
            if not team.set_phone(db, user_id, request.form.get("phone")):
                db.rollback()
                abort(404)
            done = (
                "Phone number saved — the guest sees it on their booking page "
                "when this person is their driver."
            )
        elif action == "details":
            if not team.set_details(
                db,
                user_id,
                full_name=request.form.get("full_name"),
                email=request.form.get("email"),
            ):
                db.rollback()
                abort(404)
            done = "Name and sign-in email saved — the new address works at the next sign-in."
        elif action == "password":
            if not team.set_password(db, user_id, request.form.get("password")):
                db.rollback()
                abort(404)
            done = "New password saved — pass it on in person or by phone."
        elif action == "delete":
            if not team.delete(db, user_id):
                db.rollback()
                abort(404)
            done = "Account deleted."
        else:
            abort(400)
    except team.TeamError as exc:
        db.rollback()
        return redirect(url_for("admin_team", key=key, error=str(exc)), code=303)

    db.commit()
    app.logger.info("Team account %s: %s", user_id, action)
    return redirect(url_for("admin_team", key=key, changed=done), code=303)


@app.route("/admin/photos/outdated")
def admin_photos_outdated():
    """Images nobody needs any more: removed, old, and built-in but unused."""
    denied = require_permission("images.view")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()

    def named(rows):
        for row in rows:
            row["package_name"] = PACKAGE_BY_SLUG.get(
                row["package_slug"], {}
            ).get("name", row["package_slug"] or "—")
        return rows

    return render_template(
        "photos_outdated.html",
        removed=named(photos.removed(db)),
        aged=named(photos.aged(db, OUTDATED_PHOTO_DAYS)),
        unused=photos.unused_builtin(SITE_ROOT),
        days=OUTDATED_PHOTO_DAYS,
        key=key,
        error=request.args.get("error", ""),
        done=request.args.get("done", ""),
    )


@app.route("/admin/photos/outdated/remove", methods=["POST"])
def admin_photos_outdated_remove():
    """Delete an outdated image from the database and the disk (owner only)."""
    denied = require_permission("images.purge")
    if denied is not None:
        return denied
    key = request.values.get("key", "")
    db = get_db()
    action = (request.form.get("action") or "").strip()
    photo_id = (request.form.get("photo_id") or "").strip()

    try:
        if action == "purge":
            if photos.purge_removed(db, photo_id) is None:
                db.rollback()
                abort(404)
            done = "That removed photo is deleted for good."
        elif action == "aged_purge":
            if photos.delete(db, photo_id) is None:
                db.rollback()
                abort(404)
            photos.purge_removed(db, photo_id)
            done = "That photo is deleted for good."
        elif action == "builtin":
            rel = photos.delete_builtin(SITE_ROOT, request.form.get("rel"))
            done = f"{rel} deleted from the site's own files."
        else:
            abort(400)
    except photos.PhotoError as exc:
        db.rollback()
        return redirect(url_for("admin_photos_outdated", key=key, error=str(exc)), code=303)

    db.commit()
    app.logger.info("Outdated image removed: %s (%s)", action, photo_id or "all")
    return redirect(url_for("admin_photos_outdated", key=key, done=done), code=303)


# ------------------------------------------------------------ search engines
# Before Google will list the site it wants three things: an address it is
# allowed to crawl (robots.txt), a list of the pages worth listing
# (sitemap.xml), and a code in the home page's <head> that proves we own the
# domain. The first two are built from SITE_URL, so moving to the real domain
# is one line in .env rather than an edit here.
GOOGLE_SITE_VERIFICATION = os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip()

# Behind the team password, or tied to one guest's own booking: never indexed.
PRIVATE_PATH_PREFIXES = (
    "/admin",
    "/partners",
    "/booking/",
    "/pay/",
    "/payments/",
    "/mpesa/",
)

# The guest pages worth listing. Trips are added from the catalogue below, so
# a new destination cannot be published without appearing here.
PUBLIC_ENDPOINTS = (
    "home",
    "tickets",
    "transport_page",
    "flights",
    "sgr",
    "book",
    "hotel_stays",
    "privacy",
    "refund_policy",
    "terms",
)


@app.route("/robots.txt")
def robots_txt():
    """Let crawlers in, keep them out of the private pages, point at the map."""
    lines = ["User-agent: *"]
    lines += [f"Disallow: {prefix}" for prefix in PRIVATE_PATH_PREFIXES]
    lines.append("")
    lines.append(f"Sitemap: {SITE_URL}/sitemap.xml")
    return Response("\n".join(lines) + "\n", mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    """Every guest page, with the trips read from the catalogue itself."""
    paths = [url_for(endpoint) for endpoint in PUBLIC_ENDPOINTS]
    paths += [url_for("package_detail", slug=p["slug"]) for p in PACKAGES]
    body = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    body += [f"  <url><loc>{escape(SITE_URL + path)}</loc></url>" for path in paths]
    body.append("</urlset>")
    return Response("\n".join(body) + "\n", mimetype="application/xml")


@app.after_request
def _noindex_private_pages(response):
    """Belt as well as braces: a linked private page carries its own noindex."""
    if request.path.startswith(PRIVATE_PATH_PREFIXES):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@app.context_processor
def site_identity():
    """The absolute address of this page, for canonical and for sharing links."""
    path = request.path
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    return {
        "canonical_url": SITE_URL + path,
        "google_site_verification": GOOGLE_SITE_VERIFICATION,
    }


@app.errorhandler(403)
def not_allowed(_error):
    return render_template("403.html", actor=current_actor()), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


@app.errorhandler(site_db.StoreUnavailable)
def booking_db_unavailable(_error):
    return (
        "We can't reach our booking records right now. "
        "Nothing has been charged — please try again in a moment.",
        503,
    )


if __name__ == "__main__":
    # Check the Gmail settings without making a booking:  python app.py --test-email
    if "--test-email" in sys.argv:
        sent, detail = send_test_email()
        print(detail)
        raise SystemExit(0 if sent else 1)

    # One-off run, handy for cron:  python app.py --reminders
    if "--reminders" in sys.argv:
        count = run_reminder_check()
        print(
            f"Checked unpaid bookings: {count} reminder"
            f"{'s' if count != 1 else ''} sent."
        )
        raise SystemExit(0)

    # One-off run, handy for cron:  python app.py --receipts
    if "--receipts" in sys.argv:
        sent, waiting = run_receipt_retry()
        print(
            f"Checked waiting receipts: {sent} sent, {waiting} still waiting."
        )
        raise SystemExit(0)

    # One-off run, handy for cron:  python app.py --leave-reminders
    if "--leave-reminders" in sys.argv:
        count = run_leave_check()
        print(
            f"Checked leave: {count} reminder"
            f"{'s' if count != 1 else ''} sent."
        )
        raise SystemExit(0)

    if "--contract-reminders" in sys.argv:
        count = run_contract_check()
        print(
            f"Checked staff contracts: {count} document"
            f"{'s' if count != 1 else ''} in the warning."
        )
        raise SystemExit(0)

    start_reminder_loop()
    start_fx_loop()
    start_expiry_loop()
    backup.start_loop(logger=app.logger)
    price_audit.start_loop(logger=app.logger)
    port = int(os.environ.get("PORT", 3000))
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
