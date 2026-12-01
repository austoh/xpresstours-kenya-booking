-- =============================================================================
--  WEB rate data — the other seven packages the Flask site sells
-- =============================================================================
--
--  Companion to db/schema.sql and db/seed_demo_pricing.sql. The demo seed prices
--  Maasai Mara (the spec's worked example); this one gives the remaining
--  packages a rate plan in both currencies, so the booking form can show an
--  itemised engine quote for every trip the site advertises.
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_web_pricing.sql
--
--  Safe to run twice: every insert is guarded by its unique key or a NOT EXISTS.
--
--  These are PLACEHOLDERS shaped like real rates. Peak nightly accommodation is
--  the site's "from" price divided by the nights, and the seasons are:
--
--      PEAK x1.00 · SHOULDER x0.80 · HIGH x0.735 · LOW x0.576
--      child 60% of adult · vehicle-day 70% of the nightly rate · guide 35%
--
--  Prices are keyed to the season *type*, so every calendar (safari, coast and
--  the festive overlay) resolves — no 2026 date can fall into a pricing gap.
--  Replace the grid with the real tariff before selling anything.
-- =============================================================================

BEGIN;


-- ==========================================================================
--  Diani Beach & Mombasa
-- ==========================================================================

INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'diani-mombasa', 'Diani Beach & Mombasa', d.id, 'PACKAGE',
       'Priced by the quote engine (db/seed_web_pricing.sql)',
       'Rates loaded from db/seed_web_pricing.sql — placeholders, not a tariff.',
       4, 3, 'SGR', true
  FROM destination d
 WHERE d.slug = 'diani-mombasa'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'DIANI-4D3N-SGR', 'Diani Beach 4D/3N — SGR', 'SGR', 'MID', true
  FROM package p
 WHERE p.slug = 'diani-mombasa'
    ON CONFLICT (package_id, code) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'DIANI-4D3N-SGR'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'DIANI-4D3N-SGR'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Beach resort — half board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'SGR & airport transfers', NULL, 20),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Beach resort — half board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'SGR & airport transfers', NULL, 20),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


-- Nightly accommodation by season and age band (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 930000, 558000),
        ('SHOULDER', 744000, 446400),
        ('HIGH', 683550, 410150),
        ('LOW', 535700, 321400)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 650000),
        ('SHOULDER', 520000),
        ('HIGH', 477750),
        ('LOW', 374400)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (KES), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 325000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Nightly accommodation by season and age band (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 15500, 9300),
        ('SHOULDER', 12400, 7440),
        ('HIGH', 11390, 6835),
        ('LOW', 8930, 5360)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 11000),
        ('SHOULDER', 8800),
        ('HIGH', 8085),
        ('LOW', 6335)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (USD), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 5500
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'DIANI-4D3N-SGR')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- ==========================================================================
--  Mombasa Island & North Coast
-- ==========================================================================
--  Package and variant only: no hotel tariff has been agreed yet, so the card
--  and the booking form say "quote on request" until a rate plan is loaded.

INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'mombasa', 'Mombasa Island & North Coast', d.id, 'PACKAGE',
       'Fort Jesus, the old town and the north coast reef',
       'Published before pricing — quoted to the dates until the tariff is loaded.',
       3, 2, 'SGR', true
  FROM destination d
 WHERE d.slug = 'mombasa'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'MOMBASA-3D2N-SGR', 'Mombasa 3D/2N — SGR', 'SGR', 'MID', true
  FROM package p
 WHERE p.slug = 'mombasa'
    ON CONFLICT (package_id, code) DO NOTHING;


-- ==========================================================================
--  Amboseli National Park
-- ==========================================================================

INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'amboseli', 'Amboseli National Park', d.id, 'PACKAGE',
       'Priced by the quote engine (db/seed_web_pricing.sql)',
       'Rates loaded from db/seed_web_pricing.sql — placeholders, not a tariff.',
       3, 2, 'ROAD_4X4', true
  FROM destination d
 WHERE d.slug = 'amboseli'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'AMBOSELI-3D2N-ROAD', 'Amboseli 3D/2N — road', 'ROAD_4X4', 'MID', true
  FROM package p
 WHERE p.slug = 'amboseli'
    ON CONFLICT (package_id, code) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'AMBOSELI-3D2N-ROAD'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'AMBOSELI-3D2N-ROAD'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Road transfers & game drives', NULL, 20),
        ('PARK_FEE', 'PER_PERSON_NIGHT', 'Amboseli park entry', (SELECT id FROM park WHERE slug = 'amboseli-np'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Road transfers & game drives', NULL, 20),
        ('PARK_FEE', 'PER_PERSON_NIGHT', 'Amboseli park entry', (SELECT id FROM park WHERE slug = 'amboseli-np'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


-- Nightly accommodation by season and age band (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 1240000, 744000),
        ('SHOULDER', 992000, 595200),
        ('HIGH', 911400, 546850),
        ('LOW', 714250, 428550)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 870000),
        ('SHOULDER', 696000),
        ('HIGH', 639450),
        ('LOW', 501100)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (KES), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 435000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Nightly accommodation by season and age band (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 26000, 15600),
        ('SHOULDER', 20800, 12480),
        ('HIGH', 19110, 11465),
        ('LOW', 14975, 8985)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 18000),
        ('SHOULDER', 14400),
        ('HIGH', 13230),
        ('LOW', 10370)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (USD), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 9000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'AMBOSELI-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- ==========================================================================
--  Lake Nakuru & Naivasha
-- ==========================================================================

INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'nakuru-naivasha', 'Lake Nakuru & Naivasha', d.id, 'PACKAGE',
       'Priced by the quote engine (db/seed_web_pricing.sql)',
       'Rates loaded from db/seed_web_pricing.sql — placeholders, not a tariff.',
       3, 2, 'ROAD_4X4', true
  FROM destination d
 WHERE d.slug = 'nakuru-naivasha'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'NAKURU-3D2N-ROAD', 'Nakuru & Naivasha 3D/2N — road', 'ROAD_4X4', 'MID', true
  FROM package p
 WHERE p.slug = 'nakuru-naivasha'
    ON CONFLICT (package_id, code) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'NAKURU-3D2N-ROAD'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'NAKURU-3D2N-ROAD'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Road transfers & boat safari', NULL, 20),
        ('PARK_FEE', 'PER_PERSON_NIGHT', 'Lake Nakuru park entry', (SELECT id FROM park WHERE slug = 'lake-nakuru-np'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Road transfers & boat safari', NULL, 20),
        ('PARK_FEE', 'PER_PERSON_NIGHT', 'Lake Nakuru park entry', (SELECT id FROM park WHERE slug = 'lake-nakuru-np'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


-- Nightly accommodation by season and age band (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 1075000, 645000),
        ('SHOULDER', 860000, 516000),
        ('HIGH', 790100, 474050),
        ('LOW', 619200, 371500)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 750000),
        ('SHOULDER', 600000),
        ('HIGH', 551250),
        ('LOW', 432000)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (KES), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 375000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Nightly accommodation by season and age band (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 21500, 12900),
        ('SHOULDER', 17200, 10320),
        ('HIGH', 15800, 9480),
        ('LOW', 12385, 7430)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 15000),
        ('SHOULDER', 12000),
        ('HIGH', 11025),
        ('LOW', 8640)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (USD), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 7500
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAKURU-3D2N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- ==========================================================================
--  Samburu National Reserve
-- ==========================================================================

INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'samburu', 'Samburu National Reserve', d.id, 'PACKAGE',
       'Priced by the quote engine (db/seed_web_pricing.sql)',
       'Rates loaded from db/seed_web_pricing.sql — placeholders, not a tariff.',
       4, 3, 'ROAD_4X4', true
  FROM destination d
 WHERE d.slug = 'samburu'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'SAMBURU-4D3N-ROAD', 'Samburu 4D/3N — road', 'ROAD_4X4', 'MID', true
  FROM package p
 WHERE p.slug = 'samburu'
    ON CONFLICT (package_id, code) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'SAMBURU-4D3N-ROAD'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'SAMBURU-4D3N-ROAD'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Road transfers & game drives', NULL, 20),
        ('PARK_FEE', 'PER_PERSON_NIGHT', 'Samburu park entry', (SELECT id FROM park WHERE slug = 'samburu-nr'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Road transfers & game drives', NULL, 20),
        ('PARK_FEE', 'PER_PERSON_NIGHT', 'Samburu park entry', (SELECT id FROM park WHERE slug = 'samburu-nr'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


-- Nightly accommodation by season and age band (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 1250000, 750000),
        ('SHOULDER', 1000000, 600000),
        ('HIGH', 918750, 551250),
        ('LOW', 720000, 432000)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 875000),
        ('SHOULDER', 700000),
        ('HIGH', 643100),
        ('LOW', 504000)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (KES), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 440000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Nightly accommodation by season and age band (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 26000, 15600),
        ('SHOULDER', 20800, 12480),
        ('HIGH', 19110, 11465),
        ('LOW', 14975, 8985)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 18000),
        ('SHOULDER', 14400),
        ('HIGH', 13230),
        ('LOW', 10370)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (USD), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 9000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'SAMBURU-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- ==========================================================================
--  Mount Kenya & Laikipia
-- ==========================================================================

INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'mount-kenya-laikipia', 'Mount Kenya & Laikipia', d.id, 'PACKAGE',
       'Priced by the quote engine (db/seed_web_pricing.sql)',
       'Rates loaded from db/seed_web_pricing.sql — placeholders, not a tariff.',
       4, 3, 'ROAD_4X4', true
  FROM destination d
 WHERE d.slug = 'mount-kenya-laikipia'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'MK-LAIKIPIA-4D3N-ROAD', 'Mount Kenya & Laikipia 4D/3N — road', 'ROAD_4X4', 'MID', true
  FROM package p
 WHERE p.slug = 'mount-kenya-laikipia'
    ON CONFLICT (package_id, code) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'MK-LAIKIPIA-4D3N-ROAD'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'MK-LAIKIPIA-4D3N-ROAD'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Road transfers & conservancy drives', NULL, 20),
        ('PARK_FEE', 'PER_PERSON_NIGHT', 'Laikipia conservancy fees', (SELECT id FROM park WHERE slug = 'laikipia-conservancy'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Road transfers & conservancy drives', NULL, 20),
        ('PARK_FEE', 'PER_PERSON_NIGHT', 'Laikipia conservancy fees', (SELECT id FROM park WHERE slug = 'laikipia-conservancy'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


-- Nightly accommodation by season and age band (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 1465000, 879000),
        ('SHOULDER', 1172000, 703200),
        ('HIGH', 1076800, 646100),
        ('LOW', 843850, 506300)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 1025000),
        ('SHOULDER', 820000),
        ('HIGH', 753400),
        ('LOW', 590400)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (KES), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 515000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Nightly accommodation by season and age band (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 31500, 18900),
        ('SHOULDER', 25200, 15120),
        ('HIGH', 23150, 13890),
        ('LOW', 18145, 10885)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 22000),
        ('SHOULDER', 17600),
        ('HIGH', 16170),
        ('LOW', 12670)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (USD), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 11000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MK-LAIKIPIA-4D3N-ROAD')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- ==========================================================================
--  Lamu Island
-- ==========================================================================

INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'lamu', 'Lamu Island', d.id, 'PACKAGE',
       'Priced by the quote engine (db/seed_web_pricing.sql)',
       'Rates loaded from db/seed_web_pricing.sql — placeholders, not a tariff.',
       4, 3, 'DOMESTIC_FLIGHT', true
  FROM destination d
 WHERE d.slug = 'lamu'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'LAMU-4D3N-FLY', 'Lamu 4D/3N — fly-in', 'DOMESTIC_FLIGHT', 'MID', true
  FROM package p
 WHERE p.slug = 'lamu'
    ON CONFLICT (package_id, code) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'LAMU-4D3N-FLY'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'LAMU-4D3N-FLY'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Boutique hotel — bed & breakfast', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Flights & boat transfers', NULL, 20),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Boutique hotel — bed & breakfast', NULL, 10),
        ('TRANSPORT', 'PER_VEHICLE_DAY', 'Flights & boat transfers', NULL, 20),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


-- Nightly accommodation by season and age band (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 985000, 591000),
        ('SHOULDER', 788000, 472800),
        ('HIGH', 724000, 434400),
        ('LOW', 567350, 340400)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 690000),
        ('SHOULDER', 552000),
        ('HIGH', 507150),
        ('LOW', 397450)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (KES), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 345000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Nightly accommodation by season and age band (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN v.child ELSE v.adult END
  FROM (VALUES
        ('PEAK', 18500, 11100),
        ('SHOULDER', 14800, 8880),
        ('HIGH', 13600, 8160),
        ('LOW', 10655, 6395)
       ) AS v(stype, adult, child)
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Vehicle-day rate by season (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount
  FROM (VALUES
        ('PEAK', 13000),
        ('SHOULDER', 10400),
        ('HIGH', 9555),
        ('LOW', 7490)
       ) AS v(stype, amount)
  JOIN season s ON s.season_type::text = v.stype
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide (USD), one fee per booking.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 6500
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'LAMU-4D3N-FLY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- ==========================================================================
--  Nairobi National Park
-- ==========================================================================

INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'nairobi', 'Nairobi National Park', d.id, 'DAY_TRIP',
       'Priced by the quote engine (db/seed_web_pricing.sql)',
       'Rates loaded from db/seed_web_pricing.sql — placeholders, not a tariff.',
       1, 0, 'ROAD_4X4', true
  FROM destination d
 WHERE d.slug = 'nairobi'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'NAIROBI-1D-DAY', 'Nairobi National Park 1-day', 'ROAD_4X4', 'MID', true
  FROM package p
 WHERE p.slug = 'nairobi'
    ON CONFLICT (package_id, code) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'NAIROBI-1D-DAY'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'NAIROBI-1D-DAY'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON', 'Half-day game drive', NULL, 10),
        ('TRANSPORT', 'PER_BOOKING', 'Pickup & drop-off', NULL, 20),
        ('PARK_FEE', 'PER_PERSON', 'Nairobi park entry', (SELECT id FROM park WHERE slug = 'nairobi-np'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       v.park_id::uuid, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON', 'Half-day game drive', NULL, 10),
        ('TRANSPORT', 'PER_BOOKING', 'Pickup & drop-off', NULL, 20),
        ('PARK_FEE', 'PER_PERSON', 'Nairobi park entry', (SELECT id FROM park WHERE slug = 'nairobi-np'), 30),
        ('GUIDE', 'PER_BOOKING', 'Professional driver-guide', NULL, 40),
        ('SERVICE_FEE', 'PERCENT', 'Booking service fee', NULL, 50)
       ) AS v(component_type, price_basis, label, park_id, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );


-- Day trip: one per-person price and a flat transfer/pickup cost (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN 240000 ELSE 400000 END
  FROM (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 120000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 120000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (KES).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'RESIDENT'
   AND rp.currency = 'KES'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Day trip: one per-person price and a flat transfer/pickup cost (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, b.band::age_band, 2,
       CASE b.band WHEN 'CHILD' THEN 2500 ELSE 4000 END
  FROM (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 1000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'TRANSPORT'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 1000
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'GUIDE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


-- Booking service fee, 3% of the pre-discount subtotal (USD).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan rp
  JOIN rate_component rc
    ON rc.rate_plan_id = rp.id
   AND rc.component_type = 'SERVICE_FEE'
 WHERE rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'NAIROBI-1D-DAY')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;


COMMIT;

-- Sanity check after loading:
--   SELECT p.slug, rp.residency_tier, rp.currency, count(r.id) AS prices
--     FROM package p
--     JOIN package_variant v ON v.package_id = p.id
--     JOIN rate_plan rp ON rp.package_variant_id = v.id
--     LEFT JOIN rate_component rc ON rc.rate_plan_id = rp.id
--     LEFT JOIN rate_price r ON r.rate_component_id = rc.id
--    GROUP BY 1, 2, 3 ORDER BY 1, 3;
