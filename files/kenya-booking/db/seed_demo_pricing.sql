-- =============================================================================
--  DEMO rate data — Maasai Mara 3D/2N road safari
-- =============================================================================
--
--  Companion to db/schema.sql. That file seeds destinations, parks, seasons and
--  park fees; this one adds the one rate plan the spec's worked example (§4.5)
--  needs, so the quote engine can be proven end to end:
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql
--
--  Safe to run twice: every insert is guarded by its unique key or a NOT EXISTS.
--
--  It also loads demo promo codes, including the rejection fixtures the test
--  suite needs (an expired code, an exhausted one, a minimum-spend one and a
--  code scoped to another destination):
--
--      JULY10     10% off any Mara booking, 2026
--      MARA5K     KES 5,000 off, minimum spend KES 50,000
--      CAPPED50   50% off, capped at KES 10,000
--      OLD2025    expired  -> PROMO_EXPIRED
--      GONECODE   5 of 5 used -> PROMO_EXHAUSTED
--      BIGSPEND   minimum spend KES 500,000 -> PROMO_MIN_SPEND
--      AMBOSELI20 Amboseli only -> PROMO_NOT_APPLICABLE on a Mara quote
--
--  The numbers are the illustrative ones from the spec, deliberately chosen so
--  the result is checkable by hand:
--
--      accommodation  2 adults x 17,000 x 2 nights           68,000
--                     1 child  x 10,200 x 2 nights           20,400
--      transport      1 vehicle x 12,000 x 2 days            24,000
--      park fees      2 adults x  2,000 x 2 nights            8,000
--                     1 child  x  1,200 x 2 nights            2,400
--      guide          1 booking                               6,000
--      service fee    3% of 128,800                           3,860
--      ------------------------------------------------------------
--      total                                                132,660 KES
--      deposit (30%, rounded up to KES 10)                   39,800
--      balance                                              92,860
-- =============================================================================

BEGIN;

-- ------------------------------------------------------------------ catalog
INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'maasai-mara', 'Maasai Mara National Reserve', d.id, 'PACKAGE',
       'The Greatest Show on Earth — and you have a front-row seat.',
       'Big Five game drives, the Great Migration and balloon safaris on Kenya''s most famous plains.',
       3, 2, 'ROAD_4X4', true
  FROM destination d
 WHERE d.slug = 'maasai-mara'
    ON CONFLICT (slug) DO NOTHING;

INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'MARA-3D2N-ROAD-4X4', 'Maasai Mara 3D/2N — road in a 4x4', 'ROAD_4X4', 'MID', true
  FROM package p
 WHERE p.slug = 'maasai-mara'
    ON CONFLICT (package_id, code) DO NOTHING;

INSERT INTO price_book (code, currency, valid_from, valid_to, status, published_at)
VALUES ('PB-2026', 'KES', DATE '2026-01-01', DATE '2026-12-31', 'ACTIVE', now())
    ON CONFLICT (code) DO NOTHING;

INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'MARA-3D2N-ROAD-4X4'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;

-- ------------------------------------------------------------------ components
-- Labels here are what the customer sees on the quote, so they are written as
-- customer-facing English, not as enum names.
INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       CASE WHEN v.component_type = 'PARK_FEE'
            THEN (SELECT id FROM park WHERE slug = 'maasai-mara-nr')
       END,
       v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board',                 10),
        ('TRANSPORT',     'PER_VEHICLE_DAY',  '4x4 Land Cruiser with driver-guide',  20),
        ('PARK_FEE',      'PER_PERSON_NIGHT', 'Maasai Mara entry',                   30),
        ('GUIDE',         'PER_BOOKING',      'Professional driver-guide',           40),
        ('SERVICE_FEE',   'PERCENT',          'Booking service fee',                 50)
       ) AS v(component_type, price_basis, label, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MARA-3D2N-ROAD-4X4')
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );

-- ------------------------------------------------------------------ price grid
-- Per person per night, by season and age band (occupancy 2 = sharing).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, v.band::age_band, 2, v.amount::bigint
  FROM (VALUES
        ('SAF-PEAK-MIG',  'ADULT', 1700000),   -- 17,000    Great Migration peak
        ('SAF-PEAK-MIG',  'CHILD', 1020000),   -- 10,200    60% of adult
        ('SAF-HIGH-Q1',   'ADULT', 1250000),   -- 12,500    Jan–Mar
        ('SAF-HIGH-Q1',   'CHILD',  750000),
        ('SAF-HIGH-Q4',   'ADULT', 1250000),   -- 12,500    Nov–mid Dec
        ('SAF-HIGH-Q4',   'CHILD',  750000),
        ('SAF-LOW-RAINS', 'ADULT',  980000),   -- 9,800     Apr–May
        ('SAF-LOW-RAINS', 'CHILD',  588000)
       ) AS v(season, band, amount)
  JOIN rate_component rc
    ON rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'RESIDENT')
   AND rc.component_type = 'ACCOMMODATION'
  JOIN season s ON s.code = v.season
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- One 4x4 per vehicle-day, regardless of how many people are in it.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount::bigint
  FROM (VALUES
        ('SAF-PEAK-MIG', 1200000),             -- 12,000 per vehicle-day
        ('SAF-HIGH-Q1',  1000000),
        ('SAF-HIGH-Q4',  1000000),
        ('SAF-LOW-RAINS', 900000)
       ) AS v(season, amount)
  JOIN rate_component rc
    ON rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'RESIDENT')
   AND rc.component_type = 'TRANSPORT'
  JOIN season s ON s.code = v.season
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- Guide and service fee do not vary by season, so they use base rows
-- (season_id IS NULL) and the engine's fallback chain picks them up.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 600000
  FROM rate_component rc
 WHERE rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'RESIDENT')
   AND rc.component_type = 'GUIDE'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_component rc
 WHERE rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'RESIDENT')
   AND rc.component_type = 'SERVICE_FEE'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- --------------------------------------------- remaining season types
-- The grid above prices the four seasons the worked example uses. The 2026
-- calendar also has a June shoulder, a November shoulder and a festive overlay
-- (priority 500, so it wins wherever it applies), and a quote for one of those
-- dates must not fall into a PRICING_GAP. These rows fill every season type
-- that is still missing; the PEAK/HIGH/LOW rows already seeded are untouched
-- by the ON CONFLICT guard, so the §4.5 example still reproduces exactly.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       (CASE b.band
          WHEN 'CHILD' THEN CASE s.season_type
                              WHEN 'PEAK' THEN 1020000      -- 10,200
                              WHEN 'HIGH' THEN 750000       --  7,500
                              WHEN 'SHOULDER' THEN 816000   --  8,160
                              ELSE 588000                   --  5,880
                            END
          ELSE CASE s.season_type
                 WHEN 'PEAK' THEN 1700000               -- 17,000
                 WHEN 'HIGH' THEN 1250000               -- 12,500
                 WHEN 'SHOULDER' THEN 1360000           -- 13,600
                 ELSE 980000                             --  9,800
               END
        END)::bigint
  FROM season s
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN rate_component rc
    ON rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'RESIDENT')
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2,
       (CASE s.season_type
          WHEN 'PEAK' THEN 1200000          -- 12,000 per vehicle-day
          WHEN 'HIGH' THEN 1000000          -- 10,000
          WHEN 'SHOULDER' THEN 1080000      -- 10,800
          ELSE 900000                       --  9,000
        END)::bigint
  FROM season s
  JOIN rate_component rc
    ON rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'RESIDENT')
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- ---------------------------------------------------- non-resident (USD)
-- The same trip sold to international visitors, priced from its own USD grid —
-- never the KES total divided by an FX rate (§4.5). The non-resident park fees
-- in USD are already seeded by schema.sql. The numbers are chosen so the result
-- is checkable by hand:
--
--      accommodation  2 adults x $210 x 2 nights            840
--                     1 child  x $126 x 2 nights            252
--      transport      1 vehicle x $150 x 2 days             300
--      park fees      2 adults x $200 x 2 nights            800
--                     1 child  x $100 x 2 nights            200
--      guide                                                 60
--      service fee    3% of $2,452, rounded to the dollar     74
--      -----------------------------------------------------------
--      total                                              2,526 USD
--      deposit (30%, rounded up to the dollar)              758
--      balance                                            1,768
INSERT INTO price_book (code, currency, valid_from, valid_to, status, published_at)
VALUES ('PB-2026-USD', 'USD', DATE '2026-01-01', DATE '2026-12-31', 'ACTIVE', now())
    ON CONFLICT (code) DO NOTHING;

INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2026-12-31', true
  FROM package_variant v, price_book b
 WHERE v.code = 'MARA-3D2N-ROAD-4X4'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;

INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       CASE WHEN v.component_type = 'PARK_FEE'
            THEN (SELECT id FROM park WHERE slug = 'maasai-mara-nr')
       END,
       v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Lodge — full board',                 10),
        ('TRANSPORT',     'PER_VEHICLE_DAY',  '4x4 Land Cruiser with driver-guide',  20),
        ('PARK_FEE',      'PER_PERSON_NIGHT', 'Maasai Mara entry',                   30),
        ('GUIDE',         'PER_BOOKING',      'Professional driver-guide',           40),
        ('SERVICE_FEE',   'PERCENT',          'Booking service fee',                 50)
       ) AS v(component_type, price_basis, label, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MARA-3D2N-ROAD-4X4')
   AND rp.residency_tier = 'NON_RESIDENT'
   AND rp.currency = 'USD'
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );

-- USD accommodation grid: adult per person per night, child at the 60% rate.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, v.band::age_band, 2, v.amount::bigint
  FROM (VALUES
        ('SAF-PEAK-MIG',  'ADULT', 21000),     -- $210   Great Migration peak
        ('SAF-PEAK-MIG',  'CHILD', 12600),     -- $126   60% of adult
        ('SAF-HIGH-Q1',   'ADULT', 16000),     -- $160   Jan–Mar
        ('SAF-HIGH-Q1',   'CHILD',  9600),
        ('SAF-HIGH-Q4',   'ADULT', 16000),     -- $160   Nov–mid Dec
        ('SAF-HIGH-Q4',   'CHILD',  9600),
        ('SAF-LOW-RAINS', 'ADULT', 12500),     -- $125   Apr–May
        ('SAF-LOW-RAINS', 'CHILD',  7500)
       ) AS v(season, band, amount)
  JOIN rate_component rc
    ON rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'NON_RESIDENT'
                             AND currency = 'USD')
   AND rc.component_type = 'ACCOMMODATION'
  JOIN season s ON s.code = v.season
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- USD vehicle-day rate.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, v.amount::bigint
  FROM (VALUES
        ('SAF-PEAK-MIG', 15000),                -- $150 per vehicle-day
        ('SAF-HIGH-Q1',  13500),
        ('SAF-HIGH-Q4',  13500),
        ('SAF-LOW-RAINS', 12000)
       ) AS v(season, amount)
  JOIN rate_component rc
    ON rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'NON_RESIDENT'
                             AND currency = 'USD')
   AND rc.component_type = 'TRANSPORT'
  JOIN season s ON s.code = v.season
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- USD guide and 3% service fee: base rows, so the season fallback picks them up.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 6000
  FROM rate_component rc
 WHERE rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'NON_RESIDENT'
                             AND currency = 'USD')
   AND rc.component_type = 'GUIDE'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_component rc
 WHERE rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'NON_RESIDENT'
                             AND currency = 'USD')
   AND rc.component_type = 'SERVICE_FEE'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- The same season-type fill for the non-resident plan, so a USD quote works
-- on a shoulder or festive date too.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, b.band::age_band, 2,
       (CASE b.band
          WHEN 'CHILD' THEN CASE s.season_type
                              WHEN 'PEAK' THEN 12600        -- $126
                              WHEN 'HIGH' THEN 9600         --  $96
                              WHEN 'SHOULDER' THEN 10080    -- $100.80
                              ELSE 7500                     --  $75
                            END
          ELSE CASE s.season_type
                 WHEN 'PEAK' THEN 21000                 -- $210
                 WHEN 'HIGH' THEN 16000                 -- $160
                 WHEN 'SHOULDER' THEN 16800             -- $168
                 ELSE 12500                             -- $125
               END
        END)::bigint
  FROM season s
 CROSS JOIN (VALUES ('ADULT'), ('CHILD')) AS b(band)
  JOIN rate_component rc
    ON rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'NON_RESIDENT'
                             AND currency = 'USD')
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2,
       (CASE s.season_type
          WHEN 'PEAK' THEN 15000            -- $150 per vehicle-day
          WHEN 'HIGH' THEN 13500            -- $135
          WHEN 'SHOULDER' THEN 14400        -- $144
          ELSE 12000                        -- $120
        END)::bigint
  FROM season s
  JOIN rate_component rc
    ON rc.rate_plan_id = (SELECT id FROM rate_plan
                           WHERE package_variant_id = (SELECT id FROM package_variant
                                                        WHERE code = 'MARA-3D2N-ROAD-4X4')
                             AND residency_tier = 'NON_RESIDENT'
                             AND currency = 'USD')
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT (rate_component_id,
                 (COALESCE(season_id, '00000000-0000-0000-0000-000000000000'::uuid)),
                 age_band, occupancy) DO NOTHING;

-- ------------------------------------------------------------------ promos
-- Demo codes that exercise every branch of the promo validator. The good ones
-- are scoped to this package so they cannot quietly discount something else.
-- Windows are in EAT (+03) for readability; the column is timestamptz.
INSERT INTO promo_code (
    code, description, discount_type, percent_off, amount_off_minor, currency,
    max_discount_minor, min_spend_minor, destination_id, package_id,
    valid_from, valid_to, max_redemptions, max_per_customer, redeemed_count, is_active
)
VALUES
    -- 10% off, any Mara booking in 2026.
    ('JULY10', '10% off Maasai Mara safaris', 'PERCENT', 0.100, NULL, NULL,
     NULL, 0,
     (SELECT id FROM destination WHERE slug = 'maasai-mara'),
     (SELECT id FROM package WHERE slug = 'maasai-mara'),
     TIMESTAMPTZ '2026-01-01 00:00:00+03', TIMESTAMPTZ '2026-12-31 23:59:59+03',
     NULL, 1, 0, true),

    -- KES 5,000 off, but only once the quote is worth KES 50,000+.
    ('MARA5K', 'KES 5,000 off Mara trips over KES 50,000', 'FIXED', NULL, 500000, 'KES',
     NULL, 5000000,
     NULL,
     (SELECT id FROM package WHERE slug = 'maasai-mara'),
     TIMESTAMPTZ '2026-01-01 00:00:00+03', TIMESTAMPTZ '2026-12-31 23:59:59+03',
     NULL, 1, 0, true),

    -- Half price, but the giveaway is capped at KES 10,000.
    ('CAPPED50', '50% off, capped at KES 10,000', 'PERCENT', 0.500, NULL, NULL,
     1000000, 0,
     NULL, NULL,
     TIMESTAMPTZ '2026-01-01 00:00:00+03', TIMESTAMPTZ '2026-12-31 23:59:59+03',
     NULL, 1, 0, true),

    -- Rejection fixtures. Kept in the demo seed so the error paths are runnable.
    ('OLD2025', 'Last year''s promotion', 'PERCENT', 0.150, NULL, NULL,
     NULL, 0, NULL, NULL,
     TIMESTAMPTZ '2025-01-01 00:00:00+03', TIMESTAMPTZ '2025-12-31 23:59:59+03',
     NULL, 1, 0, true),

    ('GONECODE', 'Five uses, all taken', 'FIXED', NULL, 100000, 'KES',
     NULL, 0, NULL, NULL,
     TIMESTAMPTZ '2026-01-01 00:00:00+03', TIMESTAMPTZ '2026-12-31 23:59:59+03',
     5, 1, 5, true),

    ('BIGSPEND', 'KES 10,000 off quotes over KES 500,000', 'FIXED', NULL, 1000000, 'KES',
     NULL, 50000000, NULL, NULL,
     TIMESTAMPTZ '2026-01-01 00:00:00+03', TIMESTAMPTZ '2026-12-31 23:59:59+03',
     NULL, 1, 0, true),

    ('AMBOSELI20', '20% off Amboseli only', 'PERCENT', 0.200, NULL, NULL,
     NULL, 0,
     (SELECT id FROM destination WHERE slug = 'amboseli'),
     NULL,
     TIMESTAMPTZ '2026-01-01 00:00:00+03', TIMESTAMPTZ '2026-12-31 23:59:59+03',
     NULL, 1, 0, true)
    ON CONFLICT (code) DO NOTHING;

COMMIT;

-- Sanity check after loading:
--   SELECT rc.component_type, rc.price_basis, count(rp.id) AS prices
--     FROM rate_component rc
--     LEFT JOIN rate_price rp ON rp.rate_component_id = rc.id
--    GROUP BY 1, 2 ORDER BY 1;
