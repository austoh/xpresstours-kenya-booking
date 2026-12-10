"""The site's PostgreSQL connection — one database for bookings and quotes.

Bookings used to live in a local SQLite file beside the app. They now live in
the engine's own PostgreSQL database, in the spec's ``booking`` table, so a
booking and the ``quote`` row it was priced from sit in one database and can be
joined (``booking.quote_id``).

The spec's ``booking`` table models a confirmed stay, while the website takes
enquiries (some with no travel date, some for a train ticket). A handful of
site-specific columns are added to it below rather than kept in a second
database: the service asked for, the site package slug, the country, both
published totals, the team's pipeline status, the deposit/balance flags, the
pinned FX snapshot and reminders. Everything the spec already models — the
contact, the party, the money in minor units, the quote link, ``notes_internal``
for the team's notes — is written to the spec's own columns.

``payments`` and ``reconciliation_items`` came along too, because money has to
reference the booking it settled. They keep the shape the site has always used:
``site_payment`` is the M-Pesa attempt log for the web front end (the spec's
``payment_intent``/``payment_attempt`` split arrives with the agent tooling), and
reconciliation items are stored in the spec's ``reconciliation_item`` table with
the extra columns the callback needs.

Connections are request-scoped (``get_db`` below caches one per Flask request)
and translate the site's ``?`` placeholders to psycopg's ``%s``. Rows come back
as plain dicts, which is what the templates and the helpers already expect.
"""

from __future__ import annotations

import os
from typing import Any

try:
    import psycopg
    from psycopg.rows import dict_row, tuple_row
except ImportError:  # pragma: no cover - psycopg is required to store anything
    psycopg = None
    dict_row = None
    tuple_row = None

CONNECT_TIMEOUT_SECONDS = 3


DatabaseError = psycopg.Error if psycopg is not None else Exception


class StoreUnavailable(RuntimeError):
    """The booking database cannot be reached (no DSN, no psycopg, down)."""


def dsn() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def available() -> bool:
    return bool(dsn()) and psycopg is not None


def connect() -> "Database":
    """Open a connection to the booking database, or raise ``StoreUnavailable``."""
    if psycopg is None:
        raise StoreUnavailable("psycopg is not installed")
    if not dsn():
        raise StoreUnavailable("DATABASE_URL is not configured")
    try:
        conn = psycopg.connect(
            dsn(), connect_timeout=CONNECT_TIMEOUT_SECONDS, row_factory=dict_row
        )
    except Exception as exc:  # psycopg.Error, DNS, refused socket
        raise StoreUnavailable(str(exc)[:200]) from exc
    return Database(conn)


class TupleRows:
    """The pricing engine reads rows by position (``dict(zip(columns, row))``,
    ``id, reference, expires_at = cursor.fetchone()``). This adapter hands it
    tuple cursors on the site's dict-row connection, so the promo claim, the
    quote and the booking are written in one transaction on one connection.
    """

    def __init__(self, conn):
        self.conn = conn

    def cursor(self, *args, **kwargs):
        kwargs.setdefault("row_factory", tuple_row)
        return self.conn.cursor(*args, **kwargs)


class Database:
    """A thin wrapper: ``?`` placeholders in, dictionaries out."""

    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql: str, params: Any = ()):
        return self.conn.execute(sql.replace("?", "%s"), params or None)

    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()

    def close(self) -> None:
        self.conn.close()


# --------------------------------------------------------------------------- DDL
# Idempotent: run at every start. Adding columns is cheap and makes an existing
# database (built from db/schema.sql before the site used it) usable as-is.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS site_payment (
    id                  bigserial PRIMARY KEY,
    booking_id          uuid REFERENCES booking(id) ON DELETE CASCADE,
    reference           text NOT NULL,
    checkout_request_id text,
    merchant_request_id text,
    phone               text NOT NULL,
    amount              bigint NOT NULL,
    status              text NOT NULL DEFAULT 'pending',
    result_code         text,
    result_desc         text,
    receipt             text,
    mode                text NOT NULL DEFAULT 'live',
    receipt_sent        boolean NOT NULL DEFAULT false,
    -- A receipt that did not go out is retried by the cron job rather than lost:
    -- the count and the time of the last try decide when it is worth trying again.
    receipt_attempts    integer NOT NULL DEFAULT 0,
    receipt_last_try    timestamptz,
    receipt_error       text NOT NULL DEFAULT '',
    purpose             text NOT NULL DEFAULT 'deposit',
    fx_rate_id          uuid REFERENCES fx_rate(id),
    fx_rate             numeric(14,6),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS site_payment_reference_idx
    ON site_payment (reference, id DESC);
CREATE UNIQUE INDEX IF NOT EXISTS site_payment_checkout_idx
    ON site_payment (checkout_request_id)
    WHERE checkout_request_id IS NOT NULL AND checkout_request_id <> '';

-- Named back-office accounts, below the main admin key (see team.py).
CREATE TABLE IF NOT EXISTS team_user (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email            citext UNIQUE NOT NULL,
    full_name        text NOT NULL,
    password_hash    text NOT NULL,
    permission_level text NOT NULL DEFAULT 'staff'
                     CHECK (permission_level IN ('staff', 'manager', 'owner')),
    is_active        boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now(),
    last_login_at    timestamptz
);

CREATE INDEX IF NOT EXISTS team_user_active_idx
    ON team_user (is_active, created_at);

-- Wrong-password counters for the team sign-in form (see team.py). Kept in the
-- database so a restart cannot hand somebody a fresh set of guesses.
CREATE TABLE IF NOT EXISTS team_login_attempt (
    email          citext PRIMARY KEY,
    failures       int NOT NULL DEFAULT 0,
    last_failed_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS team_login_attempt_recent_idx
    ON team_login_attempt (last_failed_at);

-- When each quotable rate source (hotels, flights, SGR, transfers) was last
-- confirmed with the provider (see price_audit.py). Append-only, so the history
-- of confirmations is kept. The latest row per source is the current date, and
-- it lives in the database so it travels with the backups and survives a move.
CREATE TABLE IF NOT EXISTS rate_review (
    id          bigserial PRIMARY KEY,
    source      text NOT NULL,
    checked_on  date NOT NULL,
    checked_by  text NOT NULL DEFAULT '',
    recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS rate_review_source_idx
    ON rate_review (source, recorded_at DESC);
"""

_COLUMNS = """
ALTER TABLE booking ADD COLUMN IF NOT EXISTS service text NOT NULL DEFAULT 'package';
ALTER TABLE booking ADD COLUMN IF NOT EXISTS package_slug text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS contact_country text;
-- How the guest asked to be reached: whatsapp, phone or email. Blank means they
-- did not choose, and the desk rings them as before.
ALTER TABLE booking ADD COLUMN IF NOT EXISTS contact_channel text NOT NULL DEFAULT '';
ALTER TABLE booking ADD COLUMN IF NOT EXISTS total_kes_minor bigint;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS total_usd_minor bigint;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS pipeline_status text NOT NULL DEFAULT 'new';
ALTER TABLE booking ADD COLUMN IF NOT EXISTS notified boolean NOT NULL DEFAULT false;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS deposit_status text NOT NULL DEFAULT 'unpaid';
ALTER TABLE booking ADD COLUMN IF NOT EXISTS deposit_kes bigint;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS mpesa_receipt text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS balance_status text NOT NULL DEFAULT 'unpaid';
ALTER TABLE booking ADD COLUMN IF NOT EXISTS balance_receipt text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS reminder_sent boolean NOT NULL DEFAULT false;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS last_contacted timestamptz;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS quote_snapshot jsonb;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS addons_requested text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS addons_note text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS fx_rate_id uuid REFERENCES fx_rate(id);
ALTER TABLE booking ADD COLUMN IF NOT EXISTS fx_rate numeric(14,6);
ALTER TABLE booking ADD COLUMN IF NOT EXISTS fx_rate_source text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS fx_rate_fetched_at timestamptz;
-- The cabin a flight was asked in. Blank means no preference. Only economy has
-- a fare we hold, so business and first are recorded as asked and quoted by the
-- airline for the dates.
ALTER TABLE booking ADD COLUMN IF NOT EXISTS cabin text NOT NULL DEFAULT '';

ALTER TABLE reconciliation_item ADD COLUMN IF NOT EXISTS expected_minor bigint;
ALTER TABLE reconciliation_item ADD COLUMN IF NOT EXISTS payment_id bigint;
ALTER TABLE reconciliation_item ADD COLUMN IF NOT EXISTS booking_reference text;
ALTER TABLE reconciliation_item ADD COLUMN IF NOT EXISTS fx_rate_id uuid REFERENCES fx_rate(id);
ALTER TABLE reconciliation_item ADD COLUMN IF NOT EXISTS fx_rate numeric(14,6);

ALTER TABLE media_asset ADD COLUMN IF NOT EXISTS package_slug text;
ALTER TABLE media_asset ADD COLUMN IF NOT EXISTS sort_order int NOT NULL DEFAULT 0;
ALTER TABLE media_asset ADD COLUMN IF NOT EXISTS is_hero boolean NOT NULL DEFAULT false;

-- Who is doing what for a booked trip, plus the details the driver and the
-- ticketing desk need. The team fills them in on the booking's briefing page
-- (see briefings.py) and nothing is filled in automatically.
ALTER TABLE team_user ADD COLUMN IF NOT EXISTS job_role text NOT NULL DEFAULT 'office';
-- The number a guest can ring on the day. Only shown on a booking once the
-- office has picked this person as its driver.
ALTER TABLE team_user ADD COLUMN IF NOT EXISTS phone text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS driver_user_id uuid REFERENCES team_user(id) ON DELETE SET NULL;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS ticketing_user_id uuid REFERENCES team_user(id) ON DELETE SET NULL;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS trip_departure_time text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS trip_meet_point text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS trip_program text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS accommodation_note text;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS driver_briefed_at timestamptz;
ALTER TABLE booking ADD COLUMN IF NOT EXISTS ticketing_briefed_at timestamptz;
"""

# An enquiry for a transfer or a custom itinerary can arrive without a date;
# the spec's booking models a dated stay, so the column has to allow NULL.
_RELAX = "ALTER TABLE booking ALTER COLUMN check_in DROP NOT NULL;"

# The owner's own named sign-in is a third level (see team.py); tables created
# before it allowed only staff and manager.
_LEVELS = """
ALTER TABLE team_user DROP CONSTRAINT IF EXISTS team_user_permission_level_check;
ALTER TABLE team_user ADD CONSTRAINT team_user_permission_level_check
    CHECK (permission_level IN ('staff', 'manager', 'owner'));
"""

# The paperwork behind each person: their contract, any agreement, the
# confidentiality undertaking and the job description handed over (see
# staff_records.py). The signed dates are kept here so the owner can see who is
# covered and what is about to run out; the job description itself is the
# role's wording in team.py, so it cannot drift from the job the account has.
# The row goes when its account goes, so no paperwork is left without a person.
_STAFF_RECORDS = """
CREATE TABLE IF NOT EXISTS staff_document (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid NOT NULL REFERENCES team_user(id) ON DELETE CASCADE,
    kind       text NOT NULL DEFAULT 'contract',
    title      text NOT NULL DEFAULT '',
    signed_on  date,
    starts_on  date,
    ends_on    date,
    note       text NOT NULL DEFAULT '',
    created_by text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);

-- The signed document itself, kept with its record: a scanned PDF or a photo
-- of the signed page. It lives in the database rather than on the disk because
-- the server's disk is wiped on every deploy, and a contract that disappears
-- with a deploy is worse than no copy at all. Only the details are read with
-- the list — the bytes are fetched one document at a time.
ALTER TABLE staff_document ADD COLUMN IF NOT EXISTS file_name text NOT NULL DEFAULT '';
ALTER TABLE staff_document ADD COLUMN IF NOT EXISTS file_type text NOT NULL DEFAULT '';
ALTER TABLE staff_document ADD COLUMN IF NOT EXISTS file_size int;
ALTER TABLE staff_document ADD COLUMN IF NOT EXISTS file_bytes bytea;
ALTER TABLE staff_document ADD COLUMN IF NOT EXISTS file_added_at timestamptz;
-- The day the office was last emailed that this one is running out, so the
-- warning goes once rather than every morning until somebody renews it.
ALTER TABLE staff_document ADD COLUMN IF NOT EXISTS reminder_sent_on date;

CREATE INDEX IF NOT EXISTS staff_document_person_idx
    ON staff_document (user_id, kind);

-- A hotel or supplier agreement lives in the same table: the same title, the
-- same dates and the same scanned copy, only the other party differs. So the
-- person is optional and the hotel takes their place.
ALTER TABLE staff_document ALTER COLUMN user_id DROP NOT NULL;
ALTER TABLE staff_document ADD COLUMN IF NOT EXISTS supplier_id uuid
    REFERENCES supplier(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS staff_document_supplier_idx
    ON staff_document (supplier_id, kind);
"""

# Leave: the types the office books, the gazetted days that do not count
# against a request, and the requests themselves (see leave.py). Whole days, so
# a half day is booked as a half day on the page rather than by the hour.
_LEAVE = """
CREATE TABLE IF NOT EXISTS leave_type (
    code             text PRIMARY KEY,
    label            text NOT NULL,
    days_per_year    numeric(5,1) NOT NULL DEFAULT 0,
    working_days_only boolean NOT NULL DEFAULT true,
    paid             boolean NOT NULL DEFAULT true,
    note             text NOT NULL DEFAULT '',
    sort_order       int NOT NULL DEFAULT 0
);

-- Seeded once. 0 days means no cap, which is how unpaid and compassionate
-- leave start out. The numbers are the office's to change on the page.
INSERT INTO leave_type (code, label, days_per_year, working_days_only, paid, note, sort_order)
VALUES
  ('annual', 'Annual leave', 21, true, true,
   '21 working days after each twelve months of service, as the employment contract says.', 10),
  ('sick', 'Sick leave', 14, true, true,
   'Tell the office on the first day, and produce a medical note where the Employment Act requires one.', 20),
  ('maternity', 'Maternity leave', 90, false, true,
   'Three months, counted as calendar days. Confirm the figure against the Employment Act, 2007.', 30),
  ('paternity', 'Paternity leave', 14, false, true,
   'Two weeks, counted as calendar days. Confirm the figure against the Employment Act, 2007.', 40),
  ('compassionate', 'Compassionate leave', 0, true, true,
   'Bereavement and family emergencies: no set cap, the office agrees the days.', 50),
  ('unpaid', 'Unpaid leave', 0, true, false,
   'No cap: days are recorded and shown, but no pay is attached to them.', 60)
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS public_holiday (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    day        date NOT NULL UNIQUE,
    name       text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS public_holiday_day_idx ON public_holiday (day);

-- The fixed-date national holidays, added once. The ones that move with the
-- moon or Easter are not guessed here: the office adds them each year.
INSERT INTO public_holiday (day, name)
VALUES
  ('2026-01-01', 'New Year''s Day'), ('2026-05-01', 'Labour Day'),
  ('2026-06-01', 'Madaraka Day'), ('2026-10-20', 'Mashujaa Day'),
  ('2026-12-12', 'Jamhuri Day'), ('2026-12-25', 'Christmas Day'),
  ('2026-12-26', 'Boxing Day'),
  ('2027-01-01', 'New Year''s Day'), ('2027-05-01', 'Labour Day'),
  ('2027-06-01', 'Madaraka Day'), ('2027-10-20', 'Mashujaa Day'),
  ('2027-12-12', 'Jamhuri Day'), ('2027-12-25', 'Christmas Day'),
  ('2027-12-26', 'Boxing Day')
ON CONFLICT (day) DO NOTHING;

CREATE TABLE IF NOT EXISTS leave_request (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       uuid NOT NULL REFERENCES team_user(id) ON DELETE CASCADE,
    type_code     text NOT NULL REFERENCES leave_type(code),
    starts_on     date NOT NULL,
    ends_on       date NOT NULL,
    days          numeric(5,1) NOT NULL,
    reason        text NOT NULL DEFAULT '',
    status        text NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'approved', 'declined', 'cancelled')),
    decision_note text NOT NULL DEFAULT '',
    decided_by    text NOT NULL DEFAULT '',
    decided_at    timestamptz,
    raised_at     timestamptz NOT NULL DEFAULT now(),
    created_at    timestamptz NOT NULL DEFAULT now(),
    reminded_on   date
);

CREATE INDEX IF NOT EXISTS leave_request_person_idx
    ON leave_request (user_id, starts_on DESC);
CREATE INDEX IF NOT EXISTS leave_request_status_idx
    ON leave_request (status, starts_on);
"""

# Who used the team area and what they did. Kept apart from team_user so a
# deleted account still leaves an honest record of its visits, and so the
# reports have one place to read (see audit.py).
_AUDIT = """
CREATE TABLE IF NOT EXISTS team_session (
    id bigserial PRIMARY KEY,
    session_key text,
    user_id text,
    label text NOT NULL,
    ip text,
    started_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz,
    requests int NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS team_session_started_idx
    ON team_session (started_at DESC);
CREATE TABLE IF NOT EXISTS team_activity (
    id bigserial PRIMARY KEY,
    session_id bigint REFERENCES team_session(id) ON DELETE CASCADE,
    user_id text,
    label text NOT NULL,
    action text NOT NULL,
    detail text,
    ip text,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS team_activity_at_idx ON team_activity (at DESC);
"""

# ---------------------------------------------------------------- hotel portal
# A hotel partner is a property XpressTours sells: the guest pays us, we keep a
# percentage and remit the rest after the stay. Accounts here are deliberately
# separate from team_user: a hotel login must never see another hotel's
# bookings, the price we bought at, or the rest of the site.
_HOTELS = """
CREATE TABLE IF NOT EXISTS hotel_partner (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name             text NOT NULL,
    area             text NOT NULL DEFAULT '',
    contact_name     text NOT NULL DEFAULT '',
    contact_email    citext NOT NULL UNIQUE,
    phone            text NOT NULL DEFAULT '',
    commission_pct   numeric(6,4) NOT NULL DEFAULT 0.1200
                     CHECK (commission_pct >= 0 AND commission_pct <= 0.5000),
    tier             text NOT NULL DEFAULT 'standard'
                     CHECK (tier IN ('standard', 'premium')),
    status           text NOT NULL DEFAULT 'invited'
                     CHECK (status IN ('invited', 'active', 'suspended')),
    notes            text NOT NULL DEFAULT '',
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);

-- The person at the hotel who signs in. The password is set by them from the
-- invite link. Until then password_hash is NULL and the hashed invite below is
-- the only way in.
CREATE TABLE IF NOT EXISTS hotel_user (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hotel_id          uuid NOT NULL REFERENCES hotel_partner(id) ON DELETE CASCADE,
    email             citext NOT NULL UNIQUE,
    full_name         text NOT NULL DEFAULT '',
    password_hash     text,
    invite_hash       text UNIQUE,
    invite_expires_at timestamptz,
    is_active         boolean NOT NULL DEFAULT true,
    created_at        timestamptz NOT NULL DEFAULT now(),
    last_login_at     timestamptz
);

CREATE INDEX IF NOT EXISTS hotel_user_hotel_idx ON hotel_user (hotel_id);

-- Wrong-password counters for the partner sign-in, kept in the database so a
-- restart cannot hand somebody a fresh set of guesses.
CREATE TABLE IF NOT EXISTS hotel_login_attempt (
    email          citext PRIMARY KEY,
    failures       int NOT NULL DEFAULT 0,
    last_failed_at timestamptz NOT NULL DEFAULT now()
);

-- Which trips belong to which property. A guest books a package variant, and
-- this is what says the sleeping is at this hotel.
CREATE TABLE IF NOT EXISTS hotel_variant (
    hotel_id     uuid NOT NULL REFERENCES hotel_partner(id) ON DELETE CASCADE,
    variant_code text NOT NULL,
    PRIMARY KEY (hotel_id, variant_code)
);

-- One row per hotel stay, written when the booking is taken. commission_pct is
-- copied onto the row on purpose: changing a hotel's percentage later must not
-- rewrite what an old stay was worth.
CREATE TABLE IF NOT EXISTS hotel_stay (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hotel_id         uuid NOT NULL REFERENCES hotel_partner(id) ON DELETE CASCADE,
    booking_id       uuid REFERENCES booking(id) ON DELETE SET NULL,
    reference        text NOT NULL,
    guest_name       text NOT NULL DEFAULT '',
    guest_phone      text NOT NULL DEFAULT '',
    check_in         date,
    check_out        date,
    gross_minor      bigint NOT NULL,
    currency         text NOT NULL DEFAULT 'KES',
    commission_pct   numeric(6,4) NOT NULL,
    commission_minor bigint NOT NULL,
    net_minor        bigint NOT NULL,
    status           text NOT NULL DEFAULT 'due'
                     CHECK (status IN ('due', 'paid', 'void')),
    paid_at          timestamptz,
    payout_reference text NOT NULL DEFAULT '',
    created_at       timestamptz NOT NULL DEFAULT now()
);

-- The invoice we send a supplier for one booking: the stay frozen as it stood
-- when the invoice was issued, so a later rate change cannot rewrite a document
-- that has already gone out.
-- XpressTours' own registration and bank details, written once and printed on
-- every agreement that names the Company. One row, ever: id is always TRUE.
CREATE TABLE IF NOT EXISTS company_profile (
    id                 boolean PRIMARY KEY DEFAULT TRUE CHECK (id),
    kra_pin            text NOT NULL DEFAULT '',
    tra_licence        text NOT NULL DEFAULT '',
    bank_name          text NOT NULL DEFAULT '',
    bank_branch        text NOT NULL DEFAULT '',
    bank_account_name  text NOT NULL DEFAULT '',
    bank_account_number text NOT NULL DEFAULT '',
    notices_email      text NOT NULL DEFAULT '',
    address            text NOT NULL DEFAULT 'Langata Carnivore, Nairobi',
    updated_at         timestamptz NOT NULL DEFAULT now()
);

-- What a booking owes an operator who is not a hotel: a flight, an SGR seat,
-- a transfer. Same shape as a stay, so the same invoice can go to them.
CREATE TABLE IF NOT EXISTS booking_cost (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id       uuid REFERENCES booking(id) ON DELETE CASCADE,
    reference        text NOT NULL DEFAULT '',
    supplier_id      uuid REFERENCES supplier(id) ON DELETE SET NULL,
    service          text NOT NULL DEFAULT 'transport',
    travel_on        date,
    description      text NOT NULL DEFAULT '',
    guests           integer,
    currency         text NOT NULL DEFAULT 'KES',
    gross_minor      bigint NOT NULL DEFAULT 0,
    commission_pct   numeric(6,4) NOT NULL DEFAULT 0,
    commission_minor bigint NOT NULL DEFAULT 0,
    net_minor        bigint NOT NULL DEFAULT 0,
    status           text NOT NULL DEFAULT 'due'
                     CHECK (status IN ('due', 'paid', 'void')),
    void_reason      text NOT NULL DEFAULT '',
    paid_at          timestamptz,
    payout_reference text NOT NULL DEFAULT '',
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS supplier_invoice (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    number           text NOT NULL UNIQUE,
    hotel_id         uuid REFERENCES hotel_partner(id) ON DELETE CASCADE,
    stay_id          uuid UNIQUE REFERENCES hotel_stay(id) ON DELETE SET NULL,
    cost_id          uuid REFERENCES booking_cost(id) ON DELETE SET NULL,
    supplier_name    text NOT NULL DEFAULT '',
    supplier_email   text NOT NULL DEFAULT '',
    supplier_place   text NOT NULL DEFAULT '',
    booking_reference text NOT NULL DEFAULT '',
    issued_on        date NOT NULL DEFAULT current_date,
    check_in         date,
    check_out        date,
    guests           integer,
    description      text NOT NULL DEFAULT '',
    currency         text NOT NULL DEFAULT 'KES',
    gross_minor      bigint NOT NULL DEFAULT 0,
    commission_pct   numeric(6,4) NOT NULL DEFAULT 0,
    commission_minor bigint NOT NULL DEFAULT 0,
    net_minor        bigint NOT NULL DEFAULT 0,
    emailed_at       timestamptz,
    email_error      text NOT NULL DEFAULT '',
    created_at       timestamptz NOT NULL DEFAULT now()
);

-- What the hotel offers, in the hotel's own words and at the rate it must
-- receive. The guest price is not stored: it is worked out from that rate with
-- our commission added on top, so the two can never drift apart.
CREATE TABLE IF NOT EXISTS hotel_offer (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hotel_id     uuid NOT NULL REFERENCES hotel_partner(id) ON DELETE CASCADE,
    title        text NOT NULL,
    room_type    text NOT NULL DEFAULT '',
    description  text NOT NULL DEFAULT '',
    includes     text NOT NULL DEFAULT '',
    sleeps       int NOT NULL DEFAULT 2 CHECK (sleeps >= 1 AND sleeps <= 12),
    net_minor    bigint NOT NULL CHECK (net_minor > 0),
    currency     text NOT NULL DEFAULT 'KES' CHECK (currency IN ('KES', 'USD')),
    is_active    boolean NOT NULL DEFAULT true,
    sort_order   int NOT NULL DEFAULT 0,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS hotel_offer_hotel_idx
    ON hotel_offer (hotel_id, is_active);

-- Pictures the hotel posts itself. The file lives in static/uploads beside the
-- team's photos — only the row that records it is separate, so a hotel can
-- never reach the team's photo screen or another hotel's pictures.
CREATE TABLE IF NOT EXISTS hotel_photo (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hotel_id    uuid NOT NULL REFERENCES hotel_partner(id) ON DELETE CASCADE,
    offer_id    uuid REFERENCES hotel_offer(id) ON DELETE SET NULL,
    storage_key text NOT NULL,
    caption     text NOT NULL DEFAULT '',
    alt_text    text NOT NULL DEFAULT '',
    byte_size   int NOT NULL DEFAULT 0,
    sort_order  int NOT NULL DEFAULT 0,
    created_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz
);

CREATE INDEX IF NOT EXISTS hotel_photo_hotel_idx
    ON hotel_photo (hotel_id, deleted_at);

CREATE UNIQUE INDEX IF NOT EXISTS hotel_stay_reference_idx
    ON hotel_stay (hotel_id, reference);
CREATE INDEX IF NOT EXISTS hotel_stay_hotel_idx
    ON hotel_stay (hotel_id, check_out DESC, created_at DESC);

-- One closed week per hotel and currency, written by the Monday job
-- (hotel_statements.py). The amounts are frozen at the moment the week closes,
-- so a statement the hotel was emailed cannot change afterwards, and
-- emailed_at is what stops the same week going out twice.
CREATE TABLE IF NOT EXISTS hotel_statement (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    hotel_id         uuid NOT NULL REFERENCES hotel_partner(id) ON DELETE CASCADE,
    week_start       date NOT NULL,
    currency         text NOT NULL DEFAULT 'KES',
    stays            int NOT NULL DEFAULT 0,
    gross_minor      bigint NOT NULL DEFAULT 0,
    commission_minor bigint NOT NULL DEFAULT 0,
    net_minor        bigint NOT NULL DEFAULT 0,
    closed_at        timestamptz NOT NULL DEFAULT now(),
    emailed_at       timestamptz,
    email_error      text NOT NULL DEFAULT '',
    UNIQUE (hotel_id, week_start, currency)
);

CREATE INDEX IF NOT EXISTS hotel_statement_hotel_idx
    ON hotel_statement (hotel_id, week_start DESC);

-- A cancelled or refunded booking stops being a stay. The row is kept, and
-- these two columns say when it was taken out and why, so a hotel's statement
-- can still show that the booking existed and was not paid.
ALTER TABLE hotel_stay ADD COLUMN IF NOT EXISTS voided_at timestamptz;
ALTER TABLE hotel_stay ADD COLUMN IF NOT EXISTS void_reason text NOT NULL DEFAULT '';
"""

# The properties and agencies the desk books with. These started life as a list
# in suppliers.py; they live here now so a wrong number can be corrected from the
# team page without a code change and a redeploy. `checked_on` is the day the
# entry was last corrected, so a stale entry can be spotted at a glance.
_SUPPLIERS = """
CREATE TABLE IF NOT EXISTS supplier (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    area        text NOT NULL DEFAULT '',
    name        text NOT NULL,
    kind        text NOT NULL DEFAULT '',
    phone       text NOT NULL DEFAULT '',
    email       text NOT NULL DEFAULT '',
    website     text NOT NULL DEFAULT '',
    note        text NOT NULL DEFAULT '',
    checked_on  date,
    sort_order  int NOT NULL DEFAULT 0,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

-- An older install already has a `supplier` table from the first version of
-- the schema, so the CREATE above is skipped and the columns the contacts page
-- reads would be missing. Add them here — on a fresh table this does nothing.
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS area text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS phone text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS email text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS website text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS note text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS checked_on date;
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS sort_order int NOT NULL DEFAULT 0;
-- The commission agreed with a contact, written down when somebody visits or
-- when they sign up, so the partner documents can carry the real figure.
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS commission_pct numeric(5,1);
-- What the property charges, and a picture from its own site. `rate_amount` is
-- in whole units of `rate_currency` — the figure the property publishes, before
-- our commission — so the guest page can show what they pay once it is added.
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS rate_amount numeric(12,2) NOT NULL DEFAULT 0;
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS rate_currency text NOT NULL DEFAULT 'KES';
-- What the rate buys: per room a night, per person a night, bed and breakfast.
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS rate_basis text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS photo_url text NOT NULL DEFAULT '';
-- The stop after the pickup, as the office writes it: a name, a Maps link or a
-- pair of coordinates. The live map turns this into the second stop.
ALTER TABLE booking ADD COLUMN IF NOT EXISTS trip_next_stop text NOT NULL DEFAULT '';
-- A B&B can also go on the guest page, and the desk adds one from this page
-- rather than from a code change: these columns carry the words and the figure
-- the guest sees, beside the phone number the desk rings.
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_area text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_place text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_blurb text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_rate text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_covers text NOT NULL DEFAULT '';
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_listed boolean NOT NULL DEFAULT false;
-- The figure on their page as a number, so our price can be worked out from it:
-- their rate plus the commission on this contact (supplier.commission_pct).
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_amount numeric(12,2);
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_currency text NOT NULL DEFAULT 'KES';
-- What the place charges us once a net rate is agreed. When it is filled in our
-- price is worked out from this figure instead of the published one.
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS bnb_net_amount numeric(12,2);
ALTER TABLE site_payment ADD COLUMN IF NOT EXISTS receipt_attempts integer NOT NULL DEFAULT 0;
ALTER TABLE site_payment ADD COLUMN IF NOT EXISTS receipt_last_try timestamptz;
ALTER TABLE site_payment ADD COLUMN IF NOT EXISTS receipt_error text NOT NULL DEFAULT '';
ALTER TABLE supplier_invoice ADD COLUMN IF NOT EXISTS cost_id uuid;
CREATE UNIQUE INDEX IF NOT EXISTS supplier_invoice_cost_id
    ON supplier_invoice (cost_id) WHERE cost_id IS NOT NULL;
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE supplier ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

-- The first schema pinned `kind` to a short uppercase list. The contacts page
-- keeps its own labels ("Lodge", "Transfer"...), so that old check goes.
ALTER TABLE supplier DROP CONSTRAINT IF EXISTS supplier_kind_check;

CREATE INDEX IF NOT EXISTS supplier_order_idx ON supplier (sort_order, name);

-- The rooms a property sells, and what each one costs. `rate_amount` is the
-- figure the property publishes for that room, before our commission. The guest
-- page adds the commission on the contact and shows what the guest pays. Kept
-- one row per room so a double and a suite can be quoted apart.
CREATE TABLE IF NOT EXISTS supplier_room (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    supplier_id    uuid NOT NULL REFERENCES supplier(id) ON DELETE CASCADE,
    name           text NOT NULL DEFAULT '',
    sleeps         int NOT NULL DEFAULT 2,
    rate_amount    numeric(12,2) NOT NULL DEFAULT 0,
    rate_currency  text NOT NULL DEFAULT 'KES',
    rate_basis     text NOT NULL DEFAULT '',
    source_url     text NOT NULL DEFAULT '',
    checked_on     date,
    sort_order     int NOT NULL DEFAULT 0,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS supplier_room_hotel_idx
    ON supplier_room (supplier_id, sort_order, name);

-- A visit to a property, and what was promised on the way out. The follow-up
-- date is what the page chases: no follow-up, no date. The row goes when its
-- contact goes, so a contact removed from the list takes its history with it.
CREATE TABLE IF NOT EXISTS supplier_visit (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    supplier_id    uuid NOT NULL REFERENCES supplier(id) ON DELETE CASCADE,
    visited_on     date NOT NULL,
    note           text NOT NULL DEFAULT '',
    follow_up_on   date,
    follow_up_note text NOT NULL DEFAULT '',
    created_by     text NOT NULL DEFAULT '',
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS supplier_visit_contact_idx
    ON supplier_visit (supplier_id, visited_on DESC);
CREATE INDEX IF NOT EXISTS supplier_visit_due_idx
    ON supplier_visit (follow_up_on) WHERE follow_up_on IS NOT NULL;
"""

# The two automatic 10% discounts (see discounts.py): one for a guest who has
# booked before, one for a guest whose shared code a new customer used. They are
# ordinary promo codes, so a quote, a booking and a receipt treat them exactly
# like a code somebody typed. The long window and the per-customer ceiling are
# what keep them available.
#
# `customer_discount` is one row per email: their share code and the friend
# discounts waiting for them. `referral_award` records which new customer
# earned which code a credit, so one new guest can never pay twice.
_DISCOUNTS = """
CREATE TABLE IF NOT EXISTS customer_discount (
    email      citext PRIMARY KEY,
    share_code text NOT NULL UNIQUE,
    credits    int NOT NULL DEFAULT 0 CHECK (credits >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS referral_award (
    new_email  citext PRIMARY KEY,
    share_code text NOT NULL,
    awarded_on timestamptz NOT NULL DEFAULT now()
);

INSERT INTO promo_code (
    code, description, discount_type, percent_off, min_spend_minor,
    valid_from, valid_to, max_per_customer, is_active
) VALUES (
    'RETURN10', 'Returning guest — 10% off', 'PERCENT', 0.100, 0,
    '2020-01-01 00:00:00+00', '2100-01-01 00:00:00+00', 50, true
) ON CONFLICT (code) DO NOTHING;

INSERT INTO promo_code (
    code, description, discount_type, percent_off, min_spend_minor,
    valid_from, valid_to, max_per_customer, is_active
) VALUES (
    'FRIEND10', 'Friend discount — 10% off', 'PERCENT', 0.100, 0,
    '2020-01-01 00:00:00+00', '2100-01-01 00:00:00+00', 50, true
) ON CONFLICT (code) DO NOTHING;
"""

_INDEXES = """
CREATE INDEX IF NOT EXISTS site_booking_pipeline_idx
    ON booking (pipeline_status, created_at DESC);
CREATE INDEX IF NOT EXISTS site_booking_email_idx ON booking (contact_email);
CREATE INDEX IF NOT EXISTS site_media_package_idx
    ON media_asset (package_slug, sort_order) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS site_media_hero_idx
    ON media_asset (package_slug) WHERE is_hero AND deleted_at IS NULL;
"""


def ensure_schema() -> None:
    """Create/upgrade everything the site needs. Safe to run on every start."""
    db = connect()
    try:
        with db.conn:
            db.execute("SELECT 1").fetchone()  # fail fast on a closed socket
            exists = db.execute("SELECT to_regclass('public.booking') AS name").fetchone()
            if exists is None or exists["name"] is None:
                raise StoreUnavailable(
                    "the booking table is missing — load db/schema.sql into DATABASE_URL"
                )
            for statement in (
                _SCHEMA
                + _COLUMNS
                + _AUDIT
                + _HOTELS
                + _SUPPLIERS
                + _RELAX
                + _LEVELS
                + _STAFF_RECORDS
                + _LEAVE
                + _DISCOUNTS
                + _INDEXES
            ).split(";"):
                if statement.strip():
                    db.execute(statement)
    finally:
        db.close()
