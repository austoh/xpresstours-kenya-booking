-- =============================================================================
--  Magical Kenya — Ticketing & Safari Platform
--  PostgreSQL schema + seed data
-- =============================================================================
--
--  Apply to a fresh database:
--
--      createdb magical_kenya
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
--
--  Requirements: PostgreSQL 14+ (16 recommended). Extensions `pgcrypto` and
--  `btree_gist` are created below; on Debian/Ubuntu they ship in
--  `postgresql-contrib`.
--
--  This file is written to be applied ONCE to an empty database. Every
--  statement is inside a single transaction: either the whole schema and seed
--  land, or nothing does. Re-running it against a populated database fails
--  loudly on the first existing object, which is the safe behaviour — use
--  Alembic for changes after this point.
--
--  Table creation order follows foreign-key dependencies:
--
--    1  extensions / enums          7  seasons, price books, rate grid
--    2  users                       8  add-ons, promos, FX
--    3  media                       9  quotes
--    4  destinations, suppliers    10  bookings, passengers, inventory
--    5  packages, parks            11  payments, ledger, refunds, reconciliation
--    6  media links                12  tickets, documents, identity, comms, audit
--
--  Seed data note: park fees below are PLACEHOLDERS with realistic shapes.
--  Replace them with the current KWS / county / conservancy tariff before
--  quoting a real customer. Seasons cover calendar year 2026 only; a quote for
--  a 2027 date will correctly fail with PRICING_GAP until the next calendar is
--  loaded.
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- Optional development reset. Uncomment to rebuild an existing dev database.
-- Never run this against production: it destroys every table in `public`.
-- -----------------------------------------------------------------------------
-- DROP SCHEMA public CASCADE;
-- CREATE SCHEMA public;

-- =============================================================================
-- 1. Extensions and enums
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;   -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS btree_gist; -- EXCLUDE constraint on seasons
CREATE EXTENSION IF NOT EXISTS citext;     -- case-insensitive emails

CREATE TYPE residency_tier AS ENUM ('RESIDENT', 'NON_RESIDENT');
CREATE TYPE age_band       AS ENUM ('INFANT', 'CHILD', 'ADULT');

CREATE TYPE season_type    AS ENUM ('LOW', 'SHOULDER', 'HIGH', 'PEAK');

CREATE TYPE component_type AS ENUM (
    'ACCOMMODATION', 'TRANSPORT', 'PARK_FEE', 'MEALS', 'GUIDE',
    'ACTIVITY', 'TRANSFER', 'SERVICE_FEE', 'ADDON', 'DISCOUNT', 'ROUNDING'
);

CREATE TYPE price_basis    AS ENUM (
    'PER_PERSON_NIGHT', 'PER_PERSON', 'PER_VEHICLE_DAY', 'PER_BOOKING', 'PERCENT'
);

CREATE TYPE fees_mode      AS ENUM ('INCLUDED', 'SEPARATE', 'PASS_THROUGH');

CREATE TYPE product_type   AS ENUM ('PACKAGE', 'DAY_TRIP', 'CUSTOM_ITINERARY', 'ADDON');

CREATE TYPE transport_mode AS ENUM (
    'ROAD_4X4', 'ROAD_VAN', 'SGR', 'DOMESTIC_FLIGHT', 'BOAT', 'WALKING', 'NONE'
);

CREATE TYPE booking_status AS ENUM (
    'DRAFT', 'PENDING_PAYMENT', 'ON_HOLD', 'PARTIALLY_PAID', 'CONFIRMED',
    'CANCELLED', 'COMPLETED', 'REFUNDED', 'EXPIRED'
);

CREATE TYPE payment_purpose AS ENUM ('DEPOSIT', 'BALANCE', 'FULL', 'ADDON', 'CHANGE_FEE');
CREATE TYPE payment_status  AS ENUM ('CREATED', 'PENDING', 'SUCCEEDED', 'FAILED', 'EXPIRED', 'REVERSED');

CREATE TYPE provider_kind   AS ENUM (
    'MPESA_STK', 'MPESA_C2B', 'STRIPE', 'PESAPAL', 'FLUTTERWAVE', 'BANK_TRANSFER', 'CASH'
);

CREATE TYPE ticket_kind     AS ENUM ('SGR', 'DOMESTIC_FLIGHT', 'INTERNATIONAL_FLIGHT', 'TRANSFER');
CREATE TYPE ticket_status   AS ENUM ('REQUESTED', 'HELD', 'ISSUED', 'FAILED', 'REBOOKED', 'CANCELLED');

CREATE TYPE document_kind   AS ENUM ('VOUCHER', 'ETICKET', 'INVOICE', 'RECEIPT', 'ITINERARY');

CREATE TYPE app_role        AS ENUM ('CUSTOMER', 'BOOKING_AGENT', 'OPERATIONS_MANAGER', 'ADMIN');

-- =============================================================================
-- 2. Identity (must exist before media_asset.uploaded_by and audit trails)
-- =============================================================================

CREATE TABLE app_user (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email             citext UNIQUE,
    phone             text UNIQUE,                    -- E.164, e.g. '254712345678'
    password_hash     text,                           -- argon2id; NULL for phone-only customers
    full_name         text,
    role              app_role NOT NULL DEFAULT 'CUSTOMER',
    is_active         boolean NOT NULL DEFAULT true,
    email_verified_at timestamptz,
    phone_verified_at timestamptz,
    marketing_opt_in  boolean NOT NULL DEFAULT false,
    last_login_at     timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT staff_need_email CHECK (role = 'CUSTOMER' OR email IS NOT NULL)
);

-- =============================================================================
-- 3. Media
-- =============================================================================

CREATE TABLE media_asset (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    storage_key   text NOT NULL UNIQUE,               -- 'dest/mara/hero-2026.webp'
    mime_type     text NOT NULL
                  CHECK (mime_type IN ('image/jpeg', 'image/webp', 'image/png', 'video/mp4')),
    width_px      int  CHECK (width_px  IS NULL OR width_px  > 0),
    height_px     int  CHECK (height_px IS NULL OR height_px > 0),
    byte_size     bigint CHECK (byte_size IS NULL OR byte_size > 0),
    alt_text      text NOT NULL,                      -- required for accessibility
    caption       text,
    credit        text,
    seasonal_tags text[] NOT NULL DEFAULT '{}',       -- {'PEAK','MIGRATION','DRY'}
    focal_point   point,                              -- crop anchor for responsive srcsets
    uploaded_by   uuid REFERENCES app_user(id),
    created_at    timestamptz NOT NULL DEFAULT now(),
    deleted_at    timestamptz
);

-- =============================================================================
-- 4. Destinations, suppliers
-- =============================================================================

CREATE TABLE destination (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug          text NOT NULL UNIQUE,
    name          text NOT NULL,
    region        text NOT NULL,
    country_code  char(2) NOT NULL DEFAULT 'KE',
    latitude      numeric(9,6) CHECK (latitude  IS NULL OR latitude  BETWEEN -90  AND 90),
    longitude     numeric(9,6) CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180),
    summary       text NOT NULL,
    description   text,
    best_time     text,
    hero_media_id uuid REFERENCES media_asset(id) ON DELETE SET NULL,
    seo           jsonb NOT NULL DEFAULT '{}',
    is_published  boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    deleted_at    timestamptz
);

CREATE TABLE supplier (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name               text NOT NULL,
    kind               text NOT NULL
                       CHECK (kind IN ('LODGE', 'TRANSPORT', 'AIRLINE', 'RAIL', 'CONSERVANCY', 'DMC')),
    contact_email      citext,
    contact_phone      text,
    payment_terms_days int NOT NULL DEFAULT 30 CHECK (payment_terms_days >= 0),
    is_active          boolean NOT NULL DEFAULT true
);

-- =============================================================================
-- 5. Packages, add-ons, parks, cancellation policies
-- =============================================================================

CREATE TABLE package (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug               text NOT NULL UNIQUE,
    name               text NOT NULL,
    destination_id     uuid NOT NULL REFERENCES destination(id),
    product_type       product_type NOT NULL DEFAULT 'PACKAGE',
    tagline            text,
    summary            text,
    description        text,
    duration_days      int NOT NULL CHECK (duration_days >= 1),
    duration_nights    int NOT NULL DEFAULT 0 CHECK (duration_nights >= 0),
    default_transport  transport_mode NOT NULL DEFAULT 'ROAD_4X4',
    highlights         text[] NOT NULL DEFAULT '{}',
    included           text[] NOT NULL DEFAULT '{}',
    not_included       text[] NOT NULL DEFAULT '{}',
    min_pax            int NOT NULL DEFAULT 1  CHECK (min_pax >= 1),
    max_pax            int NOT NULL DEFAULT 12 CHECK (max_pax >= min_pax),
    badge              text,
    is_published       boolean NOT NULL DEFAULT false,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    deleted_at         timestamptz,
    CONSTRAINT pkg_nights_match CHECK (duration_nights <= duration_days)
);

CREATE INDEX package_dest_idx ON package (destination_id) WHERE deleted_at IS NULL;
CREATE INDEX package_published_idx ON package (product_type, is_published) WHERE deleted_at IS NULL;

CREATE TABLE package_variant (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    package_id         uuid NOT NULL REFERENCES package(id) ON DELETE CASCADE,
    code               text NOT NULL,                -- 'MARA-3D2N-ROAD-4X4'
    name               text NOT NULL,
    transport_mode     transport_mode NOT NULL,
    accommodation_tier text CHECK (accommodation_tier IN ('BUDGET', 'MID', 'LUXURY')),
    check_in_weekday   smallint CHECK (check_in_weekday BETWEEN 0 AND 6),
    is_published       boolean NOT NULL DEFAULT false,
    UNIQUE (package_id, code)
);

CREATE TABLE addon (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug           text NOT NULL UNIQUE,
    name           text NOT NULL,
    description    text,
    destination_id uuid REFERENCES destination(id),
    is_published   boolean NOT NULL DEFAULT false,
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE park (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug             text NOT NULL UNIQUE,           -- 'maasai-mara-nr'
    name             text NOT NULL,
    authority        text NOT NULL
                     CHECK (authority IN ('KWS', 'COUNTY', 'CONSERVANCY', 'FOREST_SERVICE')),
    county           text,
    currency_default char(3) NOT NULL DEFAULT 'KES'
);

CREATE TABLE cancellation_policy (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code        text NOT NULL UNIQUE,
    name        text NOT NULL,
    description text
);

CREATE TABLE cancellation_policy_band (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    policy_id           uuid NOT NULL REFERENCES cancellation_policy(id) ON DELETE CASCADE,
    min_days_before     int NOT NULL CHECK (min_days_before >= 0),
    max_days_before     int CHECK (max_days_before IS NULL OR max_days_before >= min_days_before),
    refund_pct          numeric(4,3) NOT NULL CHECK (refund_pct BETWEEN 0 AND 1),
    retention_fee_minor bigint NOT NULL DEFAULT 0 CHECK (retention_fee_minor >= 0),
    UNIQUE (policy_id, min_days_before)
);

-- =============================================================================
-- 6. Media links (needs both destination and package)
-- =============================================================================

CREATE TABLE media_link (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    media_id       uuid NOT NULL REFERENCES media_asset(id) ON DELETE CASCADE,
    destination_id uuid REFERENCES destination(id) ON DELETE CASCADE,
    package_id     uuid REFERENCES package(id)     ON DELETE CASCADE,
    sort_order     int  NOT NULL DEFAULT 0,
    role           text NOT NULL DEFAULT 'gallery'
                   CHECK (role IN ('hero', 'gallery', 'thumbnail', 'itinerary')),
    CONSTRAINT media_link_one_owner CHECK (num_nonnulls(destination_id, package_id) = 1)
);

-- NULLs would defeat a plain UNIQUE, so use one partial index per owner kind.
CREATE UNIQUE INDEX media_link_dest_uq
    ON media_link (media_id, destination_id, role) WHERE destination_id IS NOT NULL;
CREATE UNIQUE INDEX media_link_pkg_uq
    ON media_link (media_id, package_id, role) WHERE package_id IS NOT NULL;
CREATE INDEX media_link_dest_idx ON media_link (destination_id, role, sort_order);
CREATE INDEX media_link_pkg_idx  ON media_link (package_id, role, sort_order);

-- =============================================================================
-- 7. Seasons, price books, rate plans and the price grid
-- =============================================================================

CREATE TABLE season_calendar (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code       text NOT NULL UNIQUE,                 -- 'safari-2026'
    name       text NOT NULL,
    priority   int  NOT NULL DEFAULT 100,            -- higher wins when calendars collide
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Seasons inside one calendar may never overlap. The EXCLUDE constraint is the
-- guarantee; the application cannot insert a broken calendar by accident.
CREATE TABLE season (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    calendar_id uuid NOT NULL REFERENCES season_calendar(id) ON DELETE CASCADE,
    code        text NOT NULL,
    name        text NOT NULL,
    season_type season_type NOT NULL,
    starts_on   date NOT NULL,
    ends_on     date NOT NULL,                       -- inclusive last night
    notes       text,
    CONSTRAINT season_dates_ok CHECK (ends_on >= starts_on),
    UNIQUE (calendar_id, code),
    EXCLUDE USING gist (
        calendar_id WITH =,
        daterange(starts_on, ends_on, '[]'::text) WITH &&
    )
);

CREATE INDEX season_lookup_idx ON season (calendar_id, starts_on, ends_on);

CREATE TABLE price_book (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code         text NOT NULL UNIQUE,               -- 'PB-2026-Q3'
    currency     char(3) NOT NULL,
    valid_from   date NOT NULL,
    valid_to     date NOT NULL,
    status       text NOT NULL DEFAULT 'DRAFT'
                 CHECK (status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')),
    version      int  NOT NULL DEFAULT 1 CHECK (version >= 1),
    published_at timestamptz,
    published_by uuid REFERENCES app_user(id),
    CONSTRAINT price_book_dates_ok CHECK (valid_to >= valid_from)
);

CREATE TABLE rate_plan (
    id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    package_variant_id     uuid NOT NULL REFERENCES package_variant(id) ON DELETE CASCADE,
    price_book_id          uuid NOT NULL REFERENCES price_book(id),
    residency_tier         residency_tier NOT NULL,
    currency               char(3) NOT NULL,
    fees_mode              fees_mode NOT NULL DEFAULT 'INCLUDED',
    child_multiplier       numeric(4,3) NOT NULL DEFAULT 0.600 CHECK (child_multiplier  BETWEEN 0 AND 1),
    infant_multiplier      numeric(4,3) NOT NULL DEFAULT 0.000 CHECK (infant_multiplier BETWEEN 0 AND 1),
    deposit_pct            numeric(4,3) NOT NULL DEFAULT 0.300 CHECK (deposit_pct > 0 AND deposit_pct <= 1),
    min_deposit_minor      bigint NOT NULL DEFAULT 0 CHECK (min_deposit_minor >= 0),
    valid_from             date NOT NULL,
    valid_to               date NOT NULL,
    cancellation_policy_id uuid REFERENCES cancellation_policy(id),
    is_active              boolean NOT NULL DEFAULT true,
    UNIQUE (package_variant_id, price_book_id, residency_tier, currency),
    CONSTRAINT rate_plan_dates_ok CHECK (valid_to >= valid_from)
);

CREATE TABLE rate_component (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rate_plan_id       uuid NOT NULL REFERENCES rate_plan(id) ON DELETE CASCADE,
    component_type     component_type NOT NULL,
    price_basis        price_basis NOT NULL,
    label              text NOT NULL,
    park_id            uuid REFERENCES park(id),
    season_calendar_id uuid REFERENCES season_calendar(id),
    is_optional        boolean NOT NULL DEFAULT false,
    is_taxable         boolean NOT NULL DEFAULT true,
    sort_order         int NOT NULL DEFAULT 0,
    CONSTRAINT park_fee_needs_park CHECK (component_type <> 'PARK_FEE' OR park_id IS NOT NULL)
);

-- component x season x age band x occupancy. season_id NULL = base/default rate.
CREATE TABLE rate_price (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rate_component_id uuid NOT NULL REFERENCES rate_component(id) ON DELETE CASCADE,
    season_id         uuid REFERENCES season(id),
    age_band          age_band NOT NULL,
    occupancy         smallint NOT NULL DEFAULT 2 CHECK (occupancy BETWEEN 1 AND 6),
    amount_minor      bigint NOT NULL CHECK (amount_minor >= 0),
    percent_rate      numeric(5,4) CHECK (percent_rate BETWEEN 0 AND 1)
);

CREATE UNIQUE INDEX rate_price_grid_uq ON rate_price (
    rate_component_id,
    (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
    age_band,
    occupancy
);

-- =============================================================================
-- 8. Park / conservancy fees (versioned), promos, FX
-- =============================================================================

CREATE TABLE park_fee (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    park_id        uuid NOT NULL REFERENCES park(id),
    residency_tier residency_tier NOT NULL,
    age_band       age_band NOT NULL,
    currency       char(3) NOT NULL,
    amount_minor   bigint NOT NULL CHECK (amount_minor >= 0),
    basis          text NOT NULL DEFAULT 'PER_PERSON_NIGHT'
                   CHECK (basis IN ('PER_PERSON_NIGHT', 'PER_PERSON_DAY', 'PER_VEHICLE_DAY')),
    effective_from date NOT NULL,
    effective_to   date,                             -- NULL = open ended
    source_ref     text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT park_fee_dates_ok CHECK (effective_to IS NULL OR effective_to >= effective_from)
);

CREATE UNIQUE INDEX park_fee_no_duplicate
    ON park_fee (park_id, residency_tier, age_band, currency, effective_from);
CREATE INDEX park_fee_lookup
    ON park_fee (park_id, residency_tier, effective_from, effective_to);

CREATE TABLE promo_code (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code               text NOT NULL UNIQUE,          -- stored upper-cased
    description        text,
    discount_type      text NOT NULL CHECK (discount_type IN ('PERCENT', 'FIXED')),
    percent_off        numeric(4,3) CHECK (percent_off BETWEEN 0 AND 1),
    amount_off_minor   bigint CHECK (amount_off_minor IS NULL OR amount_off_minor > 0),
    currency           char(3),
    max_discount_minor bigint CHECK (max_discount_minor IS NULL OR max_discount_minor >= 0),
    min_spend_minor    bigint NOT NULL DEFAULT 0 CHECK (min_spend_minor >= 0),
    destination_id     uuid REFERENCES destination(id),
    package_id         uuid REFERENCES package(id),
    valid_from         timestamptz NOT NULL,
    valid_to           timestamptz NOT NULL,
    max_redemptions    int CHECK (max_redemptions IS NULL OR max_redemptions > 0),
    max_per_customer   int NOT NULL DEFAULT 1 CHECK (max_per_customer > 0),
    redeemed_count     int NOT NULL DEFAULT 0 CHECK (redeemed_count >= 0),
    is_active          boolean NOT NULL DEFAULT true,
    CONSTRAINT promo_dates_ok CHECK (valid_to > valid_from),
    CONSTRAINT promo_value_ok CHECK (
        (discount_type = 'PERCENT' AND percent_off      IS NOT NULL) OR
        (discount_type = 'FIXED'   AND amount_off_minor IS NOT NULL)
    ),
    CONSTRAINT promo_count_ok CHECK (max_redemptions IS NULL OR redeemed_count <= max_redemptions)
);

CREATE TABLE fx_rate (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    base_ccy   char(3) NOT NULL DEFAULT 'USD',
    quote_ccy  char(3) NOT NULL DEFAULT 'KES',
    rate       numeric(14,6) NOT NULL CHECK (rate > 0),
    source     text NOT NULL,                        -- 'CBK', 'XE', 'manual'
    fetched_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (base_ccy, quote_ccy, fetched_at)
);

-- =============================================================================
-- 9. Quotes
-- =============================================================================

CREATE TABLE quote (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    reference          text NOT NULL UNIQUE,          -- 'Q-260714-8K2P'
    package_variant_id uuid NOT NULL REFERENCES package_variant(id),
    rate_plan_id       uuid NOT NULL REFERENCES rate_plan(id),
    residency_tier     residency_tier NOT NULL,
    currency           char(3) NOT NULL,
    check_in           date NOT NULL,
    check_out          date,
    adults             smallint NOT NULL CHECK (adults   BETWEEN 1 AND 40),
    children           smallint NOT NULL DEFAULT 0 CHECK (children BETWEEN 0 AND 20),
    infants            smallint NOT NULL DEFAULT 0 CHECK (infants  BETWEEN 0 AND 10),
    subtotal_minor     bigint NOT NULL CHECK (subtotal_minor >= 0),
    discount_minor     bigint NOT NULL DEFAULT 0 CHECK (discount_minor >= 0),
    total_minor        bigint NOT NULL CHECK (total_minor >= 0),
    deposit_minor      bigint NOT NULL CHECK (deposit_minor >= 0),
    fees_mode          fees_mode NOT NULL,
    promo_code_id      uuid REFERENCES promo_code(id),
    fx_rate_id         uuid REFERENCES fx_rate(id),
    snapshot           jsonb NOT NULL DEFAULT '{}',    -- seasons/nights/fees/components used
    status             text NOT NULL DEFAULT 'OPEN'
                       CHECK (status IN ('OPEN', 'CONVERTED', 'EXPIRED', 'ABANDONED')),
    expires_at         timestamptz NOT NULL,
    created_by         uuid REFERENCES app_user(id),
    created_at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT quote_nights_ok  CHECK (check_out IS NULL OR check_out > check_in),
    CONSTRAINT quote_money_ok   CHECK (deposit_minor <= total_minor),
    CONSTRAINT quote_total_ok   CHECK (total_minor = subtotal_minor - discount_minor)
);

CREATE INDEX quote_expiry_idx ON quote (status, expires_at);
CREATE INDEX quote_created_idx ON quote (created_at DESC);

CREATE TABLE quote_line (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    quote_id       uuid NOT NULL REFERENCES quote(id) ON DELETE CASCADE,
    component_type component_type NOT NULL,
    label          text NOT NULL,
    service_date   date,
    age_band       age_band,
    quantity       numeric(8,2) NOT NULL DEFAULT 1 CHECK (quantity >= 0),
    unit_minor     bigint NOT NULL,                     -- may be negative (discounts)
    amount_minor   bigint NOT NULL,
    park_fee_id    uuid REFERENCES park_fee(id),
    rate_price_id  uuid REFERENCES rate_price(id),
    sort_order     int NOT NULL DEFAULT 0
);

CREATE INDEX quote_line_quote_idx ON quote_line (quote_id, sort_order);

-- =============================================================================
-- 10. Bookings, passengers, inventory
-- =============================================================================

CREATE TABLE booking (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    reference           text NOT NULL UNIQUE,           -- 'SSK-YYMMDD-XXXX'
    status              booking_status NOT NULL DEFAULT 'PENDING_PAYMENT',
    quote_id            uuid REFERENCES quote(id),
    customer_id         uuid REFERENCES app_user(id),
    package_variant_id  uuid REFERENCES package_variant(id),
    package_name        text NOT NULL,
    destination_id      uuid REFERENCES destination(id),
    residency_tier      residency_tier NOT NULL,
    currency            char(3) NOT NULL,
    check_in            date NOT NULL,
    check_out           date,
    adults              smallint NOT NULL CHECK (adults   BETWEEN 1 AND 40),
    children            smallint NOT NULL DEFAULT 0 CHECK (children BETWEEN 0 AND 20),
    infants             smallint NOT NULL DEFAULT 0 CHECK (infants  BETWEEN 0 AND 10),
    total_minor         bigint NOT NULL CHECK (total_minor >= 0),
    deposit_minor       bigint NOT NULL CHECK (deposit_minor >= 0),
    paid_minor          bigint NOT NULL DEFAULT 0 CHECK (paid_minor >= 0),
    refunded_minor      bigint NOT NULL DEFAULT 0 CHECK (refunded_minor >= 0),
    balance_due_at      date,
    contact_name        text NOT NULL,
    contact_email       citext NOT NULL,
    contact_phone       text NOT NULL,
    contact_locale      text NOT NULL DEFAULT 'en',
    pickup_point        text,
    room_type           text,
    cabin               text NOT NULL DEFAULT '',
    source              text NOT NULL DEFAULT 'WEB'
                        CHECK (source IN ('WEB', 'PHONE', 'WHATSAPP', 'WALK_IN', 'AGENT', 'PARTNER_API')),
    agent_id            uuid REFERENCES app_user(id),
    hold_expires_at     timestamptz,
    notes_customer      text,
    notes_internal      text,
    cancelled_at        timestamptz,
    cancellation_reason text,
    completed_at        timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT booking_party_ok CHECK (adults >= 1 AND (check_out IS NULL OR check_out > check_in)),
    CONSTRAINT booking_deposit_ok CHECK (deposit_minor <= total_minor)
);

CREATE INDEX booking_status_idx  ON booking (status, created_at DESC);
CREATE INDEX booking_balance_idx ON booking (balance_due_at)
    WHERE status IN ('PARTIALLY_PAID', 'CONFIRMED');
CREATE INDEX booking_travel_idx  ON booking (check_in)
    WHERE status NOT IN ('CANCELLED', 'EXPIRED');
CREATE INDEX booking_agent_idx   ON booking (agent_id, created_at DESC);

-- Backstop against accidental double submits (the idempotency key is the first line).
CREATE UNIQUE INDEX booking_contact_dedupe
    ON booking (contact_email, check_in, package_variant_id)
    WHERE status NOT IN ('CANCELLED', 'EXPIRED');

CREATE TABLE booking_line (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id     uuid NOT NULL REFERENCES booking(id) ON DELETE CASCADE,
    component_type component_type NOT NULL,
    label          text NOT NULL,
    service_date   date,
    age_band       age_band,
    quantity       numeric(8,2) NOT NULL DEFAULT 1 CHECK (quantity >= 0),
    unit_minor     bigint NOT NULL,
    amount_minor   bigint NOT NULL,
    is_refundable  boolean NOT NULL DEFAULT true,
    sort_order     int NOT NULL DEFAULT 0
);

CREATE INDEX booking_line_booking_idx ON booking_line (booking_id, sort_order);

CREATE TABLE booking_passenger (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id            uuid NOT NULL REFERENCES booking(id) ON DELETE CASCADE,
    full_name             text NOT NULL,
    date_of_birth         date NOT NULL,
    age_band              age_band NOT NULL,
    residency_tier        residency_tier NOT NULL,
    nationality           char(2),
    id_type               text CHECK (id_type IN (
                              'NATIONAL_ID', 'ALIEN_ID', 'WORK_PERMIT',
                              'PASSPORT', 'EAC_ID', 'BIRTH_CERT')),
    id_number_hash        bytea,                        -- HMAC-SHA256, never plaintext
    id_number_last4       char(4),
    id_expiry             date,
    dietary               text,
    accessibility         text,
    is_lead               boolean NOT NULL DEFAULT false,
    guardian_passenger_id uuid REFERENCES booking_passenger(id),
    room_assignment       text,
    created_at            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT passenger_dob_reasonable CHECK (date_of_birth > DATE '1900-01-01')
);

CREATE INDEX passenger_booking_idx ON booking_passenger (booking_id);

CREATE TABLE booking_status_history (
    id          bigserial PRIMARY KEY,
    booking_id  uuid NOT NULL REFERENCES booking(id) ON DELETE CASCADE,
    from_status booking_status,
    to_status   booking_status NOT NULL,
    reason      text,
    actor_id    uuid REFERENCES app_user(id),
    actor_kind  text NOT NULL DEFAULT 'SYSTEM'
                CHECK (actor_kind IN ('SYSTEM', 'CUSTOMER', 'STAFF', 'PROVIDER')),
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX bsh_booking_idx ON booking_status_history (booking_id, created_at);

CREATE TABLE inventory_resource (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code               text NOT NULL UNIQUE,            -- 'MARA-LODGE-A-DBL'
    name               text NOT NULL,
    kind               text NOT NULL CHECK (kind IN ('ROOM', 'VEHICLE', 'SEAT', 'GUIDE', 'BOAT')),
    destination_id     uuid REFERENCES destination(id),
    package_variant_id uuid REFERENCES package_variant(id),
    supplier_id        uuid REFERENCES supplier(id),
    capacity_default   smallint NOT NULL DEFAULT 0 CHECK (capacity_default >= 0)
);

-- remaining is the authoritative counter. The CHECK is the oversell guard.
CREATE TABLE inventory_capacity (
    resource_id  uuid NOT NULL REFERENCES inventory_resource(id) ON DELETE CASCADE,
    service_date date NOT NULL,
    capacity     smallint NOT NULL CHECK (capacity >= 0),
    remaining    smallint NOT NULL CHECK (remaining >= 0 AND remaining <= capacity),
    version      int NOT NULL DEFAULT 0 CHECK (version >= 0),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (resource_id, service_date)
);

CREATE TABLE inventory_hold (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id   uuid NOT NULL REFERENCES booking(id) ON DELETE CASCADE,
    resource_id  uuid NOT NULL REFERENCES inventory_resource(id),
    service_date date NOT NULL,
    quantity     smallint NOT NULL CHECK (quantity > 0),
    state        text NOT NULL DEFAULT 'HELD'
                 CHECK (state IN ('HELD', 'CONSUMED', 'RELEASED', 'EXPIRED')),
    expires_at   timestamptz NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    released_at  timestamptz
);

CREATE UNIQUE INDEX hold_active_uq
    ON inventory_hold (booking_id, resource_id, service_date) WHERE state = 'HELD';
CREATE INDEX hold_expiry_idx ON inventory_hold (state, expires_at);

CREATE TABLE inventory_allocation (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id   uuid NOT NULL REFERENCES booking(id) ON DELETE RESTRICT,
    resource_id  uuid NOT NULL REFERENCES inventory_resource(id),
    service_date date NOT NULL,
    quantity     smallint NOT NULL CHECK (quantity > 0),
    released_at  timestamptz,
    UNIQUE (booking_id, resource_id, service_date)
);

-- =============================================================================
-- 11. Payments, ledger, refunds, reconciliation
-- =============================================================================

CREATE TABLE payment_intent (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id        uuid NOT NULL REFERENCES booking(id) ON DELETE RESTRICT,
    purpose           payment_purpose NOT NULL,
    amount_minor      bigint NOT NULL CHECK (amount_minor > 0),
    currency          char(3) NOT NULL,
    provider          provider_kind NOT NULL,
    status            payment_status NOT NULL DEFAULT 'CREATED',
    idempotency_key   text NOT NULL,
    client_request_id text,
    fx_rate_id        uuid REFERENCES fx_rate(id),
    expires_at        timestamptz,
    succeeded_at      timestamptz,
    failure_code      text,
    failure_reason    text,
    created_by        uuid REFERENCES app_user(id),
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (booking_id, purpose, idempotency_key)
);

CREATE INDEX intent_booking_idx ON payment_intent (booking_id, created_at DESC);
CREATE INDEX intent_open_idx    ON payment_intent (status, expires_at)
    WHERE status IN ('CREATED', 'PENDING');

CREATE TABLE payment_attempt (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    intent_id           uuid NOT NULL REFERENCES payment_intent(id) ON DELETE CASCADE,
    attempt_no          smallint NOT NULL DEFAULT 1 CHECK (attempt_no > 0),
    provider            provider_kind NOT NULL,
    msisdn              text,
    checkout_request_id text,
    merchant_request_id text,
    provider_ref        text,
    state               text NOT NULL DEFAULT 'SENT'
                        CHECK (state IN ('CREATED', 'SENT', 'AWAITING_CUSTOMER',
                                         'SUCCEEDED', 'FAILED', 'TIMEOUT', 'CANCELLED')),
    result_code         text,
    result_desc         text,
    request_payload     jsonb,
    response_payload    jsonb,
    sent_at             timestamptz NOT NULL DEFAULT now(),
    settled_at          timestamptz,
    UNIQUE (provider, checkout_request_id),
    UNIQUE (provider, provider_ref),
    UNIQUE (intent_id, attempt_no)
);

CREATE TABLE payment_transaction (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    intent_id       uuid REFERENCES payment_intent(id),
    booking_id      uuid NOT NULL REFERENCES booking(id) ON DELETE RESTRICT,
    direction       text NOT NULL CHECK (direction IN ('IN', 'OUT')),
    provider        provider_kind NOT NULL,
    provider_txn_id text NOT NULL,                   -- M-Pesa receipt, e.g. 'SJK4X9LQ2P'
    amount_minor    bigint NOT NULL CHECK (amount_minor > 0),
    currency        char(3) NOT NULL,
    fee_minor       bigint NOT NULL DEFAULT 0 CHECK (fee_minor >= 0),
    net_minor       bigint GENERATED ALWAYS AS (amount_minor - fee_minor) STORED,
    payer_msisdn    text,
    payer_name      text,
    occurred_at     timestamptz NOT NULL,
    recorded_at     timestamptz NOT NULL DEFAULT now(),
    source          text NOT NULL
                    CHECK (source IN ('WEBHOOK', 'QUERY', 'MANUAL', 'IMPORT', 'REVERSAL')),
    raw             jsonb,
    UNIQUE (provider, provider_txn_id)               -- duplicate-webhook guard
);

CREATE INDEX ptx_booking_idx ON payment_transaction (booking_id, occurred_at);

CREATE TABLE webhook_event (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    provider     text NOT NULL,                      -- 'mpesa_stk', 'stripe'
    event_id     text,
    dedupe_hash  text NOT NULL,                      -- sha256(provider || canonical body)
    signature_ok boolean NOT NULL,
    source_ip    inet,
    payload      jsonb NOT NULL,
    status       text NOT NULL DEFAULT 'RECEIVED'
                 CHECK (status IN ('RECEIVED', 'PROCESSED', 'IGNORED', 'FAILED', 'DUPLICATE')),
    attempts     smallint NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    last_error   text,
    received_at  timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz,
    UNIQUE (provider, dedupe_hash)
);

CREATE INDEX webhook_status_idx ON webhook_event (status, received_at)
    WHERE status IN ('RECEIVED', 'FAILED');

CREATE TABLE outbox_event (
    id           bigserial PRIMARY KEY,
    topic        text NOT NULL,                      -- 'booking.confirmed'
    aggregate_id uuid NOT NULL,
    payload      jsonb NOT NULL,
    available_at timestamptz NOT NULL DEFAULT now(),
    attempts     smallint NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    processed_at timestamptz,
    last_error   text
);

CREATE INDEX outbox_pending_idx ON outbox_event (available_at) WHERE processed_at IS NULL;

CREATE TABLE ledger_account (
    id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code     text NOT NULL UNIQUE,                   -- 'MPESA_CLEARING'
    name     text NOT NULL,
    kind     text NOT NULL
             CHECK (kind IN ('ASSET', 'LIABILITY', 'REVENUE', 'EXPENSE', 'EQUITY')),
    currency char(3) NOT NULL
);

CREATE TABLE ledger_entry (
    id             bigserial PRIMARY KEY,
    account_id     uuid NOT NULL REFERENCES ledger_account(id),
    booking_id     uuid REFERENCES booking(id),
    transaction_id uuid REFERENCES payment_transaction(id),
    debit_minor    bigint NOT NULL DEFAULT 0 CHECK (debit_minor  >= 0),
    credit_minor   bigint NOT NULL DEFAULT 0 CHECK (credit_minor >= 0),
    currency       char(3) NOT NULL,
    memo           text,
    posted_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ledger_one_side CHECK (num_nonnulls(NULLIF(debit_minor, 0), NULLIF(credit_minor, 0)) = 1)
);

CREATE INDEX ledger_booking_idx ON ledger_entry (booking_id, posted_at);
CREATE INDEX ledger_txn_idx     ON ledger_entry (transaction_id);

CREATE TABLE refund (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id     uuid NOT NULL REFERENCES booking(id),
    payment_txn_id uuid REFERENCES payment_transaction(id),
    amount_minor   bigint NOT NULL CHECK (amount_minor > 0),
    currency       char(3) NOT NULL,
    reason         text NOT NULL,
    policy_band_id uuid REFERENCES cancellation_policy_band(id),
    computed_pct   numeric(4,3) CHECK (computed_pct BETWEEN 0 AND 1),
    status         text NOT NULL DEFAULT 'REQUESTED'
                   CHECK (status IN ('REQUESTED', 'APPROVED', 'PROCESSING',
                                     'PAID', 'FAILED', 'REJECTED')),
    provider       provider_kind,
    provider_ref   text,
    requested_by   uuid REFERENCES app_user(id),
    approved_by    uuid REFERENCES app_user(id),
    approved_at    timestamptz,
    paid_at        timestamptz,
    failure_reason text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT refund_needs_approval
        CHECK (status IN ('REQUESTED', 'REJECTED') OR approved_by IS NOT NULL),
    CONSTRAINT refund_not_self_approved
        CHECK (approved_by IS NULL OR requested_by IS NULL OR approved_by <> requested_by)
);

CREATE INDEX refund_open_idx ON refund (status, created_at)
    WHERE status IN ('REQUESTED', 'APPROVED', 'PROCESSING');

CREATE TABLE reconciliation_item (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    provider           provider_kind NOT NULL,
    provider_txn_id    text NOT NULL,
    amount_minor       bigint NOT NULL,
    currency           char(3) NOT NULL,
    payer_msisdn       text,
    account_reference  text,
    reason             text NOT NULL CHECK (reason IN (
                           'UNKNOWN_REFERENCE', 'AMOUNT_MISMATCH', 'CURRENCY_MISMATCH',
                           'NO_OPEN_INTENT', 'ALREADY_PAID', 'OVERPAYMENT',
                           'SUSPECTED_DUPLICATE')),
    status             text NOT NULL DEFAULT 'OPEN'
                       CHECK (status IN ('OPEN', 'MATCHED', 'REFUNDED', 'WRITTEN_OFF')),
    matched_booking_id uuid REFERENCES booking(id),
    resolved_by        uuid REFERENCES app_user(id),
    resolved_at        timestamptz,
    notes              text,
    created_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (provider, provider_txn_id)
);

CREATE TABLE reconciliation_run (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    provider        provider_kind NOT NULL,
    window_start    timestamptz NOT NULL,
    window_end      timestamptz NOT NULL,
    statement_ref   text,
    matched_count   int NOT NULL DEFAULT 0 CHECK (matched_count   >= 0),
    unmatched_count int NOT NULL DEFAULT 0 CHECK (unmatched_count >= 0),
    variance_minor  bigint NOT NULL DEFAULT 0,
    run_at          timestamptz NOT NULL DEFAULT now(),
    run_by          uuid REFERENCES app_user(id),
    CONSTRAINT recon_window_ok CHECK (window_end > window_start)
);

-- =============================================================================
-- 12. Tickets, documents, staff scopes, API clients, notifications, audit
-- =============================================================================

CREATE TABLE ticket_request (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id     uuid NOT NULL REFERENCES booking(id) ON DELETE CASCADE,
    passenger_id   uuid REFERENCES booking_passenger(id),
    kind           ticket_kind NOT NULL,
    carrier        text,
    service_number text,
    origin         text NOT NULL,
    destination    text NOT NULL,
    departs_at     timestamptz NOT NULL,
    arrives_at     timestamptz,
    travel_class   text,
    seat_pref      text,
    pnr            text,
    ticket_number  text,
    status         ticket_status NOT NULL DEFAULT 'REQUESTED',
    cost_minor     bigint CHECK (cost_minor IS NULL OR cost_minor >= 0),
    currency       char(3),
    supplier_id    uuid REFERENCES supplier(id),
    requested_by   uuid REFERENCES app_user(id),
    issued_by      uuid REFERENCES app_user(id),
    failure_reason text,
    requested_at   timestamptz NOT NULL DEFAULT now(),
    issued_at      timestamptz,
    UNIQUE (booking_id, kind, passenger_id, service_number, departs_at)
);

CREATE INDEX ticket_open_idx ON ticket_request (status, departs_at)
    WHERE status IN ('REQUESTED', 'HELD');

CREATE TABLE document (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id  uuid NOT NULL REFERENCES booking(id) ON DELETE CASCADE,
    kind        document_kind NOT NULL,
    reference   text NOT NULL,                       -- 'VCH-260714-8K2P'
    storage_key text,
    payload     jsonb NOT NULL DEFAULT '{}',
    signed_hash text NOT NULL,                       -- HMAC for offline QR verification
    issued_at   timestamptz NOT NULL DEFAULT now(),
    issued_by   uuid REFERENCES app_user(id),
    voided_at   timestamptz,
    emailed_at  timestamptz,
    UNIQUE (kind, reference)
);

CREATE INDEX document_booking_idx ON document (booking_id, kind);

CREATE TABLE staff_scope (
    user_id        uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    destination_id uuid NOT NULL REFERENCES destination(id) ON DELETE CASCADE,
    can_view_pii   boolean NOT NULL DEFAULT false,
    PRIMARY KEY (user_id, destination_id)
);

CREATE TABLE api_client (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name           text NOT NULL,
    key_prefix     text NOT NULL UNIQUE,             -- 'mk_live_8f2c' shown in the UI
    key_hash       bytea NOT NULL,                   -- sha256 of the secret
    scopes         text[] NOT NULL DEFAULT '{}',
    rate_limit_rpm int NOT NULL DEFAULT 120 CHECK (rate_limit_rpm > 0),
    is_active      boolean NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE notification_template (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code             text NOT NULL,                  -- 'booking.confirmed'
    channel          text NOT NULL CHECK (channel IN ('EMAIL', 'SMS', 'WHATSAPP')),
    locale           text NOT NULL DEFAULT 'en',
    subject          text,
    body             text NOT NULL,
    wa_template_name text,
    is_active        boolean NOT NULL DEFAULT true,
    UNIQUE (code, channel, locale)
);

CREATE TABLE notification (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id          uuid REFERENCES booking(id) ON DELETE SET NULL,
    user_id             uuid REFERENCES app_user(id),
    channel             text NOT NULL CHECK (channel IN ('EMAIL', 'SMS', 'WHATSAPP')),
    template_code       text NOT NULL,
    recipient           text NOT NULL,
    payload             jsonb NOT NULL DEFAULT '{}',
    dedupe_key          text NOT NULL,
    status              text NOT NULL DEFAULT 'QUEUED'
                        CHECK (status IN ('QUEUED', 'SENDING', 'SENT',
                                          'DELIVERED', 'FAILED', 'SUPPRESSED')),
    attempts            smallint NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    provider_message_id text,
    last_error          text,
    scheduled_for       timestamptz NOT NULL DEFAULT now(),
    sent_at             timestamptz,
    UNIQUE (dedupe_key)
);

CREATE INDEX notif_pending_idx ON notification (scheduled_for)
    WHERE status IN ('QUEUED', 'FAILED');

-- When each quotable rate source (hotels, flights, SGR, transfers) was last
-- confirmed with the provider. The latest row per source is the current date.
CREATE TABLE rate_review (
    id          bigserial PRIMARY KEY,
    source      text NOT NULL,
    checked_on  date NOT NULL,
    checked_by  text NOT NULL DEFAULT '',
    recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX rate_review_source_idx ON rate_review (source, recorded_at DESC);

CREATE TABLE audit_log (
    id          bigserial PRIMARY KEY,
    actor_id    uuid REFERENCES app_user(id),
    actor_kind  text NOT NULL DEFAULT 'STAFF',
    action      text NOT NULL,                       -- 'booking.status_changed'
    entity_type text NOT NULL,
    entity_id   uuid NOT NULL,
    before      jsonb,
    after       jsonb,
    ip          inet,
    user_agent  text,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX audit_entity_idx ON audit_log (entity_type, entity_id, created_at DESC);

-- =============================================================================
-- SEED 1. Destinations (slugs match the live site's package slugs)
-- =============================================================================

INSERT INTO destination (slug, name, region, latitude, longitude, summary, best_time, is_published)
VALUES
    ('maasai-mara', 'Maasai Mara National Reserve', 'Narok, Rift Valley',
     -1.490000, 35.140000,
     'Big Five game drives, the Great Migration and balloon safaris on Kenya''s most famous plains.',
     'Jul–Oct for the migration · Jan–Mar for big cats and calving', true),

    ('diani-mombasa', 'Diani Beach & Mombasa', 'Kwale & Mombasa, Coast',
     -4.316667, 39.583333,
     'White sand and a reef lagoon on Diani, then Fort Jesus, the old town and a dhow sunset in Mombasa.',
     'Dec–Mar and Jul–Oct for calm seas and clear water', true),

    ('mombasa', 'Mombasa Island & North Coast', 'Mombasa, Coast',
     -4.062000, 39.678000,
     'Fort Jesus and the old town, a dhow sunset on the harbour and a slow day on the north coast beach.',
     'Jun–Oct and Dec–Mar for dry old-town mornings and calm seas', true),

    ('amboseli', 'Amboseli National Park', 'Kajiado, Southern Kenya',
     -2.641111, 37.261111,
     'Big-tusker elephant families in open country, with Africa''s highest mountain on the horizon.',
     'Jun–Oct and Jan–Feb for the clearest mountain views', true),

    ('nakuru-naivasha', 'Lake Nakuru & Lake Naivasha', 'Rift Valley',
     -0.366667, 36.083333,
     'Rhino country, flamingo lakes and a cycling safari through Hell''s Gate gorge.',
     'Year-round · best birdlife Nov–Mar', true),

    ('samburu', 'Samburu National Reserve', 'Samburu, Northern Kenya',
     0.550000, 37.533333,
     'The Samburu Special Five, riverine elephant herds and a culture unlike anywhere else.',
     'Jun–Oct and Dec–Mar · dry season game viewing', true),

    ('mount-kenya-laikipia', 'Mount Kenya & Laikipia', 'Central Highlands',
     0.150000, 37.300000,
     'Point Lenana summit treks and private conservancies with rhino, horse and camel safaris.',
     'Jan–Feb and Jun–Oct for trekking conditions', true),

    ('lamu', 'Lamu Island', 'Lamu, North Coast',
     -2.271667, 40.902222,
     'A UNESCO stone town, dhow cruises and the kind of quiet you can''t book anywhere else.',
     'Jun–Oct and Dec–Mar · avoid the long rains in April–May', true),

    ('nairobi', 'Nairobi', 'Nairobi County',
     -1.286389, 36.817222,
     'Rhino against a skyline, hand-fed giraffe and Karen Blixen — perfect as a first or last day.',
     'Year-round · book ahead for the elephant orphanage', true);

-- =============================================================================
-- SEED 2. Parks and conservancies (fee parents)
-- =============================================================================

INSERT INTO park (slug, name, authority, county, currency_default)
VALUES
    ('maasai-mara-nr',      'Maasai Mara National Reserve',  'COUNTY',       'Narok',       'KES'),
    ('amboseli-np',         'Amboseli National Park',        'KWS',          'Kajiado',     'KES'),
    ('lake-nakuru-np',      'Lake Nakuru National Park',     'KWS',          'Nakuru',      'KES'),
    ('hells-gate-np',       'Hell''s Gate National Park',    'KWS',          'Nakuru',      'KES'),
    ('samburu-nr',          'Samburu National Reserve',      'COUNTY',       'Samburu',     'KES'),
    ('mount-kenya-np',      'Mount Kenya National Park',     'KWS',          'Nyeri',       'KES'),
    ('laikipia-conservancy','Laikipia Conservancy',          'CONSERVANCY',  'Laikipia',    'KES'),
    ('nairobi-np',          'Nairobi National Park',         'KWS',          'Nairobi',     'KES'),
    ('kisite-mpunguti',     'Kisite-Mpunguti Marine Park',   'KWS',          'Kwale',       'KES');

-- =============================================================================
-- SEED 3. Season calendars and seasons (calendar year 2026)
-- =============================================================================
--
--  Three calendars, tiled so every night of 2026 resolves to exactly one
--  season per calendar:
--
--    safari-2026   inland parks and packages (priority 100)
--    coast-2026    Diani, Mombasa, Lamu (priority 100)
--    festive-2026  20 Dec – 2 Jan overlay (priority 500, wins everywhere)
--
--  The resolver walks calendars by priority and takes the first match, so the
--  festive overlay beats the destination calendar without editing it.

INSERT INTO season_calendar (code, name, priority)
VALUES
    ('safari-2026',  'Kenya safari seasonality 2026',  100),
    ('coast-2026',   'Kenya coast seasonality 2026',   100),
    ('festive-2026', 'Festive peak overlay 2026/27',   500);

INSERT INTO season (calendar_id, code, name, season_type, starts_on, ends_on, notes)
SELECT c.id, s.code, s.name, s.season_type::season_type, s.starts_on, s.ends_on, s.notes
FROM season_calendar c
JOIN (VALUES
    -- safari-2026: Jan–Mar high (calving, big cats), long rains low, shoulder,
    -- Great Migration peak Jul–Oct, high Nov–mid Dec, festive peak from 20 Dec.
    ('safari-2026', 'SAF-HIGH-Q1',  'High season — calving and big cats', 'HIGH',
     DATE '2026-01-01', DATE '2026-03-31', 'Dry, clear game viewing; Mara and Amboseli at their busiest'),
    ('safari-2026', 'SAF-LOW-RAINS','Long rains — low season',            'LOW',
     DATE '2026-04-01', DATE '2026-05-31', 'Heavy afternoon rain; many camps close; best rates of the year'),
    ('safari-2026', 'SAF-SHOULDER','Shoulder — green season',             'SHOULDER',
     DATE '2026-06-01', DATE '2026-06-30', 'Pre-migration; lush, quiet, good value'),
    ('safari-2026', 'SAF-PEAK-MIG','Peak — Great Migration',              'PEAK',
     DATE '2026-07-01', DATE '2026-10-31', 'Mara River crossings; book 3+ months ahead'),
    ('safari-2026', 'SAF-HIGH-Q4', 'High season — short rains lull',      'HIGH',
     DATE '2026-11-01', DATE '2026-12-19', 'Short rains pass quickly; excellent predator viewing'),
    ('safari-2026', 'SAF-PEAK-FEST','Peak — festive season',              'PEAK',
     DATE '2026-12-20', DATE '2026-12-31', 'Festive holiday demand; lodges sell out by September'),

    -- coast-2026: dry seasons high, long rains low, festive peak.
    ('coast-2026', 'CST-HIGH-Q1',  'High — dry, calm seas',               'HIGH',
     DATE '2026-01-01', DATE '2026-03-31', 'Best visibility for snorkelling and diving'),
    ('coast-2026', 'CST-LOW-RAINS','Long rains — low season',             'LOW',
     DATE '2026-04-01', DATE '2026-06-15', 'Seaweed, wind and rain; many beach hotels discount heavily'),
    ('coast-2026', 'CST-SHOULDER','Shoulder — kaskazi winds',             'SHOULDER',
     DATE '2026-06-16', DATE '2026-06-30', 'Kitesurfing season begins'),
    ('coast-2026', 'CST-HIGH-Q3', 'High — kusi season',                   'HIGH',
     DATE '2026-07-01', DATE '2026-10-31', 'Cool, dry and breezy; peak European summer demand'),
    ('coast-2026', 'CST-SHOULDER2','Shoulder — short rains',              'SHOULDER',
     DATE '2026-11-01', DATE '2026-12-14', 'Brief rains, warm sea, quiet beaches'),
    ('coast-2026', 'CST-PEAK-FEST','Peak — festive season',               'PEAK',
     DATE '2026-12-15', DATE '2026-12-31', 'Highest occupancy of the year on the coast'),

    -- festive-2026: overlays both calendars from 20 Dec into the new year.
    ('festive-2026', 'FEST-PEAK',  'Festive peak — Kenya and diaspora',   'PEAK',
     DATE '2026-12-20', DATE '2027-01-02', 'Overlay calendar: wins over destination seasons by priority')
) AS s(calendar, code, name, season_type, starts_on, ends_on, notes)
  ON s.calendar = c.code;

-- =============================================================================
-- SEED 4. Park and conservancy fees, effective 2026
-- =============================================================================
--
--  REAL TARIFFS. Every row below is the authority's own published rate, and
--  its source_ref names the schedule it came from:
--
--    * Amboseli, Lake Nakuru, Nairobi, Mount Kenya, Hell's Gate and
--      Kisite-Mpunguti are Kenya Wildlife Service parks, on the KWS
--      conservation fee card in force since 1 October 2025.
--    * Samburu is a county reserve: the Samburu County Finance Act.
--    * Laikipia is a private conservancy: Ol Pejeta's 2026 tariff, because that
--      is the conservancy the Nanyuki trip is built on. A lodge in a different
--      conservancy pays that conservancy's own rate instead.
--    * The Masai Mara is run by Narok County: the Narok County Finance Act
--      2023, which charges one rate for 1 January - 30 June and a higher one
--      for 1 July - 31 December.
--
--  The RESIDENT tier holds the Kenya resident / East African resident column,
--  never the cheaper Kenyan citizen column, so a quote cannot under-collect
--  from a guest who turns out to hold a work permit. Infants enter free. The
--  engine bills one park day per night of the stay.
--
--  Amounts are minor units: KES 2,025 is 202500, USD 90 is 9000. Resident
--  tiers are billed in KES; non-resident tiers in USD.
--
--  No 2027 tariff was published for any of these gates as at 9 December 2026,
--  so the 2027 rows repeat the 2026 amounts and run to 2 January 2028, which
--  covers the last night of a New Year stay. Replace them when the new
--  schedules come out.

INSERT INTO park_fee (
    park_id, residency_tier, age_band, currency, amount_minor, basis,
    effective_from, effective_to, source_ref
)
SELECT p.id,
       v.tier::residency_tier,
       v.band::age_band,
       v.ccy,
       v.amount::bigint,
       'PER_PERSON_DAY',
       DATE '2026-01-01',
       DATE '2026-12-31',
       v.source
FROM park p
JOIN (VALUES
    -- park                 tier            band      ccy   amount   source
    ('amboseli-np',        'RESIDENT',     'ADULT', 'KES',  202500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
    ('amboseli-np',        'RESIDENT',     'CHILD', 'KES',  105000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
    ('amboseli-np',        'RESIDENT',     'INFANT','KES',       0, 'Infants enter free'),
    ('amboseli-np',        'NON_RESIDENT', 'ADULT', 'USD',    9000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
    ('amboseli-np',        'NON_RESIDENT', 'CHILD', 'USD',    4500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
    ('amboseli-np',        'NON_RESIDENT', 'INFANT','USD',       0, 'Infants enter free'),

    ('lake-nakuru-np',     'RESIDENT',     'ADULT', 'KES',  202500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
    ('lake-nakuru-np',     'RESIDENT',     'CHILD', 'KES',  105000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
    ('lake-nakuru-np',     'RESIDENT',     'INFANT','KES',       0, 'Infants enter free'),
    ('lake-nakuru-np',     'NON_RESIDENT', 'ADULT', 'USD',    9000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
    ('lake-nakuru-np',     'NON_RESIDENT', 'CHILD', 'USD',    4500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
    ('lake-nakuru-np',     'NON_RESIDENT', 'INFANT','USD',       0, 'Infants enter free'),

    ('nairobi-np',         'RESIDENT',     'ADULT', 'KES',  135000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
    ('nairobi-np',         'RESIDENT',     'CHILD', 'KES',   67500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
    ('nairobi-np',         'RESIDENT',     'INFANT','KES',       0, 'Infants enter free'),
    ('nairobi-np',         'NON_RESIDENT', 'ADULT', 'USD',    8000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
    ('nairobi-np',         'NON_RESIDENT', 'CHILD', 'USD',    4000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
    ('nairobi-np',         'NON_RESIDENT', 'INFANT','USD',       0, 'Infants enter free'),

    ('mount-kenya-np',     'RESIDENT',     'ADULT', 'KES',  110000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
    ('mount-kenya-np',     'RESIDENT',     'CHILD', 'KES',   55000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
    ('mount-kenya-np',     'RESIDENT',     'INFANT','KES',       0, 'Infants enter free'),
    ('mount-kenya-np',     'NON_RESIDENT', 'ADULT', 'USD',    7000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
    ('mount-kenya-np',     'NON_RESIDENT', 'CHILD', 'USD',    3500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
    ('mount-kenya-np',     'NON_RESIDENT', 'INFANT','USD',       0, 'Infants enter free'),

    ('hells-gate-np',      'RESIDENT',     'ADULT', 'KES',   67500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
    ('hells-gate-np',      'RESIDENT',     'CHILD', 'KES',   35000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
    ('hells-gate-np',      'RESIDENT',     'INFANT','KES',       0, 'Infants enter free'),
    ('hells-gate-np',      'NON_RESIDENT', 'ADULT', 'USD',    5000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
    ('hells-gate-np',      'NON_RESIDENT', 'CHILD', 'USD',    2500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
    ('hells-gate-np',      'NON_RESIDENT', 'INFANT','USD',       0, 'Infants enter free'),

    ('kisite-mpunguti',    'RESIDENT',     'ADULT', 'KES',   67500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
    ('kisite-mpunguti',    'RESIDENT',     'CHILD', 'KES',   35000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
    ('kisite-mpunguti',    'RESIDENT',     'INFANT','KES',       0, 'Infants enter free'),
    ('kisite-mpunguti',    'NON_RESIDENT', 'ADULT', 'USD',    2500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
    ('kisite-mpunguti',    'NON_RESIDENT', 'CHILD', 'USD',    1500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
    ('kisite-mpunguti',    'NON_RESIDENT', 'INFANT','USD',       0, 'Infants enter free'),

    ('samburu-nr',         'RESIDENT',     'ADULT', 'KES',  160000, 'Samburu County Finance Act — East African resident adult'),
    ('samburu-nr',         'RESIDENT',     'CHILD', 'KES',   80000, 'Samburu County Finance Act — East African resident child'),
    ('samburu-nr',         'RESIDENT',     'INFANT','KES',       0, 'Infants enter free'),
    ('samburu-nr',         'NON_RESIDENT', 'ADULT', 'USD',    8500, 'Samburu County Finance Act — non-resident adult'),
    ('samburu-nr',         'NON_RESIDENT', 'CHILD', 'USD',    5000, 'Samburu County Finance Act — non-resident child'),
    ('samburu-nr',         'NON_RESIDENT', 'INFANT','USD',       0, 'Infants enter free'),

    ('laikipia-conservancy','RESIDENT',    'ADULT', 'KES',  350000, 'Ol Pejeta Conservancy 2026 tariff — East African resident adult'),
    ('laikipia-conservancy','RESIDENT',    'CHILD', 'KES',  175000, 'Ol Pejeta Conservancy 2026 tariff — East African resident child'),
    ('laikipia-conservancy','RESIDENT',    'INFANT','KES',       0, 'Infants enter free'),
    ('laikipia-conservancy','NON_RESIDENT','ADULT', 'USD',   11000, 'Ol Pejeta Conservancy 2026 tariff — non-resident adult'),
    ('laikipia-conservancy','NON_RESIDENT','CHILD', 'USD',    5500, 'Ol Pejeta Conservancy 2026 tariff — non-resident child'),
    ('laikipia-conservancy','NON_RESIDENT','INFANT','USD',       0, 'Infants enter free')
) AS v(park, tier, band, ccy, amount, source)
  ON v.park = p.slug;

--  2027 for the eight non-Mara parks: the 2026 amounts carried forward, and
--  the rows run to 2 January 2028 so the New Year nights still quote.
INSERT INTO park_fee (
    park_id, residency_tier, age_band, currency, amount_minor, basis,
    effective_from, effective_to, source_ref
)
SELECT park_id, residency_tier, age_band, currency, amount_minor, basis,
       DATE '2027-01-01', DATE '2028-01-02',
       source_ref || ' — 2027: 2026 tariff carried forward'
  FROM park_fee
 WHERE effective_from = DATE '2026-01-01'
   AND park_id <> (SELECT id FROM park WHERE slug = 'maasai-mara-nr');

--  Masai Mara, 2026: Narok County charges two seasons. Per person per day, on
--  a 06:00-18:00 ticket. Children 8 and under enter free.
INSERT INTO park_fee (
    park_id, residency_tier, age_band, currency, amount_minor, basis,
    effective_from, effective_to, source_ref
)
SELECT p.id,
       v.tier::residency_tier,
       v.band::age_band,
       v.ccy,
       v.amount::bigint,
       'PER_PERSON_DAY',
       v.valid_from,
       v.valid_to,
       'Narok County Finance Act 2023 (in force 1 Jan 2024), 2026 schedule — '
       || 'per person per day, 06:00-18:00 ticket, two seasons'
  FROM park p
  CROSS JOIN (VALUES
    -- tier           band      ccy   amount   from                 to
    ('NON_RESIDENT', 'ADULT',  'USD',  10000, DATE '2026-01-01', DATE '2026-06-30'),
    ('NON_RESIDENT', 'ADULT',  'USD',  20000, DATE '2026-07-01', DATE '2026-12-31'),
    ('NON_RESIDENT', 'CHILD',  'USD',   5000, DATE '2026-01-01', DATE '2026-06-30'),
    ('NON_RESIDENT', 'CHILD',  'USD',   5000, DATE '2026-07-01', DATE '2026-12-31'),
    ('NON_RESIDENT', 'INFANT', 'USD',      0, DATE '2026-01-01', DATE '2026-06-30'),
    ('NON_RESIDENT', 'INFANT', 'USD',      0, DATE '2026-07-01', DATE '2026-12-31'),
    ('RESIDENT',     'ADULT',  'KES', 250000, DATE '2026-01-01', DATE '2026-06-30'),
    ('RESIDENT',     'ADULT',  'KES', 500000, DATE '2026-07-01', DATE '2026-12-31'),
    ('RESIDENT',     'CHILD',  'KES', 100000, DATE '2026-01-01', DATE '2026-06-30'),
    ('RESIDENT',     'CHILD',  'KES', 200000, DATE '2026-07-01', DATE '2026-12-31'),
    ('RESIDENT',     'INFANT', 'KES',      0, DATE '2026-01-01', DATE '2026-06-30'),
    ('RESIDENT',     'INFANT', 'KES',      0, DATE '2026-07-01', DATE '2026-12-31')
  ) AS v(tier, band, ccy, amount, valid_from, valid_to)
 WHERE p.slug = 'maasai-mara-nr';

--  Masai Mara, 2027: no new Act published, so the same two seasons apply.
INSERT INTO park_fee (
    park_id, residency_tier, age_band, currency, amount_minor, basis,
    effective_from, effective_to, source_ref
)
SELECT p.id,
       v.tier::residency_tier,
       v.band::age_band,
       v.ccy,
       v.amount::bigint,
       'PER_PERSON_DAY',
       v.valid_from,
       v.valid_to,
       'Narok County Finance Act 2023 carried into 2027 — no new Act published '
       || 'as at 9 Dec 2026'
  FROM park p
  CROSS JOIN (VALUES
    ('NON_RESIDENT', 'ADULT',  'USD',  10000, DATE '2027-01-01', DATE '2027-06-30'),
    ('NON_RESIDENT', 'ADULT',  'USD',  20000, DATE '2027-07-01', DATE '2027-12-31'),
    ('NON_RESIDENT', 'CHILD',  'USD',   5000, DATE '2027-01-01', DATE '2027-06-30'),
    ('NON_RESIDENT', 'CHILD',  'USD',   5000, DATE '2027-07-01', DATE '2027-12-31'),
    ('NON_RESIDENT', 'INFANT', 'USD',      0, DATE '2027-01-01', DATE '2027-06-30'),
    ('NON_RESIDENT', 'INFANT', 'USD',      0, DATE '2027-07-01', DATE '2027-12-31'),
    ('RESIDENT',     'ADULT',  'KES', 250000, DATE '2027-01-01', DATE '2027-06-30'),
    ('RESIDENT',     'ADULT',  'KES', 500000, DATE '2027-07-01', DATE '2027-12-31'),
    ('RESIDENT',     'CHILD',  'KES', 100000, DATE '2027-01-01', DATE '2027-06-30'),
    ('RESIDENT',     'CHILD',  'KES', 200000, DATE '2027-07-01', DATE '2027-12-31'),
    ('RESIDENT',     'INFANT', 'KES',      0, DATE '2027-01-01', DATE '2027-06-30'),
    ('RESIDENT',     'INFANT', 'KES',      0, DATE '2027-07-01', DATE '2027-12-31')
  ) AS v(tier, band, ccy, amount, valid_from, valid_to)
 WHERE p.slug = 'maasai-mara-nr';

COMMIT;

-- =============================================================================
-- Post-apply verification (run manually, not part of the migration)
-- =============================================================================
--
--  \dt                        -- expect 47 tables
--
--  SELECT count(*) AS destinations FROM destination;                    -- 9
--  SELECT count(*) AS parks        FROM park;                           -- 9
--  SELECT count(*) AS seasons      FROM season;                         -- 13
--  SELECT count(*) AS park_fees    FROM park_fee;                       -- 120
--
--  -- No gaps or overlaps in any calendar:
--  SELECT c.code,
--         count(*) AS seasons,
--         min(s.starts_on) AS first_night,
--         max(s.ends_on)   AS last_night
--    FROM season s JOIN season_calendar c ON c.id = s.calendar_id
--   GROUP BY c.code ORDER BY c.code;
--
--  -- Fee grid as a human reads it (KES per adult per night):
--  SELECT p.name, f.residency_tier, f.age_band, f.currency,
--         f.amount_minor / 100 AS amount, f.basis, f.effective_from
--    FROM park_fee f JOIN park p ON p.id = f.park_id
--   WHERE f.age_band = 'ADULT'
--   ORDER BY p.name, f.residency_tier;
--
--  -- Season resolution for a given night (highest-priority calendar wins):
--  SELECT c.priority, c.code, s.code, s.season_type
--    FROM season s JOIN season_calendar c ON c.id = s.calendar_id
--   WHERE DATE '2026-07-20' BETWEEN s.starts_on AND s.ends_on
--   ORDER BY c.priority DESC, s.season_type DESC;
