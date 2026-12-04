-- =============================================================================
--  New product: Nanyuki — Kicheche Laikipia (premium, 3 days / 2 nights)
-- =============================================================================
--
--  Apply after db/schema.sql and the seeds:
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/add_kicheche_nanyuki_product.sql
--
--  Safe to run twice: every insert is guarded by its own unique key.
--
--  The trip is a separate product, not a variant of the budget Nanyuki trip:
--  different property, different price, six tents and a conservancy fee that
--  is a fifth of the ticket on its own.
--
--  Prices are per person, two sharing, built from four lines:
--    beds (which carry Kicheche's rack rate plus the US$187 conservancy fee),
--    4x4 for two vehicle-days on the road from Nairobi,
--    the driver-guide fee, and the 3% booking service fee.
--
--  Resident, per person, 2 nights:
--    REGULAR (Mar–Jun, Nov–19 Dec)
--        4 x 109,034 = 436,136 + 60,000 vehicle + 6,000 guide = 502,136
--        + 3% (15,060) = 517,196 -> 258,598 each
--    MID (Jan–Feb)
--        4 x 121,170 = 484,680 + 66,000 = 550,680 + 3% (16,520) = 567,200
--        -> 283,600 each
--    PEAK (Jul–Oct, festive)
--        4 x 151,811 = 607,244 + 78,000 = 685,244 + 3% (20,560) = 705,804
--        -> 352,902 each
--
--  Non-resident, per person, 2 nights: $1,998 regular, $2,198 mid, $2,737.50 peak.
--
--  Which season the engine picks. It resolves one season per night for the whole
--  calendar, so this plan is mapped onto the existing safari seasons:
--
--    LOW (Apr–May) and SHOULDER (Jun)  -> regular rate
--    HIGH (Jan–Mar, Nov–19 Dec)        -> mid rate, the safe side of the split
--    PEAK (Jul–Oct) and FEST (Dec 20–31) -> peak rate
--
--  The one approximation: March and 1–19 December are sold at the January price
--  because the engine cannot split a season. Kicheche's own rack is US$650 in
--  Jan–Feb and US$570 in March and November, so those weeks carry a slightly
--  higher margin rather than a loss. Splitting them would need a per-product
--  season calendar, which the engine does not have yet.
--
--  The camp shuts 10 April – 22 May each year. app.py refuses those dates
--  through the package's "closed_ranges"; the engine alone would price them.
-- =============================================================================

BEGIN;

-- ---------------------------------------------------------------- 1. product
INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, badge, is_published
)
SELECT 'nanyuki-kicheche',
       'Nanyuki — Kicheche Laikipia',
       d.id,
       'PACKAGE',
       'Six tents inside Ol Pejeta''s wilderness zone, the mountain behind you and a waterhole in front.',
       'A small, quiet camp inside Ol Pejeta: full board, a private guide, night drives and canoeing, with the conservancy fee in the price.',
       3, 2, 'ROAD_4X4', 'Premium', true
  FROM destination d
 WHERE d.slug = 'nanyuki'
    ON CONFLICT (slug) DO NOTHING;

-- ----------------------------------------------------------------- 2. variant
INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'NANYUKI-KICHECHE-3D2N',
       'Nanyuki — Kicheche Laikipia 3D/2N — road in a 4x4',
       'ROAD_4X4', 'LUXURY', true
  FROM package p
 WHERE p.slug = 'nanyuki-kicheche'
    ON CONFLICT (package_id, code) DO NOTHING;

-- ------------------------------------------------------------------- 3. plans
INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'RESIDENT', 'KES', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-03-01', DATE '2028-01-02', true
  FROM package_variant v, price_book b
 WHERE v.code = 'NANYUKI-KICHECHE-3D2N'
   AND b.code = 'PB-2026'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;

INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, 'NON_RESIDENT', 'USD', 'INCLUDED', 0.600, 0.000, 0.300, 0,
       DATE '2026-03-01', DATE '2028-01-02', true
  FROM package_variant v, price_book b
 WHERE v.code = 'NANYUKI-KICHECHE-3D2N'
   AND b.code = 'PB-2026-USD'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;

-- -------------------------------------------------------------- 4. components
INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label, v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Kicheche Laikipia — full board, fees included', 10),
        ('TRANSPORT',     'PER_VEHICLE_DAY',  '4x4 Land Cruiser with driver-guide',            20),
        ('GUIDE',         'PER_BOOKING',      'Professional driver-guide',                     40),
        ('SERVICE_FEE',   'PERCENT',          'Booking service fee',                           50)
       ) AS v(component_type, price_basis, label, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );

-- ------------------------------------------------- 5. resident prices (KES)
-- Beds, per person per night. Season codes repeat in the 2026 and 2027
-- calendars, so this covers both years in one pass.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, t.amount
  FROM (VALUES
        ('SAF-LOW-RAINS',  10903400),   -- 109,034
        ('SAF-SHOULDER',   10903400),   -- 109,034
        ('SAF-HIGH-Q1',    12117000),   -- 121,170
        ('SAF-HIGH-Q4',    12117000),   -- 121,170
        ('SAF-PEAK-MIG',   15181100),   -- 151,811
        ('SAF-PEAK-FEST',  15181100)    -- 151,811
       ) AS t(season_code, amount)
  JOIN season s ON s.code = t.season_code
  JOIN rate_plan pl
    ON pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
   AND pl.residency_tier = 'RESIDENT'
   AND pl.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = pl.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT DO NOTHING;

-- Vehicle-day rate (KES): two days on the road, Nairobi return.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, t.amount
  FROM (VALUES
        ('SAF-LOW-RAINS',  3000000),    -- 30,000
        ('SAF-SHOULDER',   3000000),
        ('SAF-HIGH-Q1',    3000000),
        ('SAF-HIGH-Q4',    3000000),
        ('SAF-PEAK-MIG',   3600000),    -- 36,000
        ('SAF-PEAK-FEST',  3600000)
       ) AS t(season_code, amount)
  JOIN season s ON s.code = t.season_code
  JOIN rate_plan pl
    ON pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
   AND pl.residency_tier = 'RESIDENT'
   AND pl.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = pl.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT DO NOTHING;

-- Guide and the 3% fee: base rows, so the season fallback picks them up.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 600000
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id AND rc.component_type = 'GUIDE'
 WHERE pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
   AND pl.residency_tier = 'RESIDENT'
   AND pl.currency = 'KES'
    ON CONFLICT DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id AND rc.component_type = 'SERVICE_FEE'
 WHERE pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
   AND pl.residency_tier = 'RESIDENT'
   AND pl.currency = 'KES'
    ON CONFLICT DO NOTHING;

-- ------------------------------------------- 6. non-resident prices (USD)
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, t.amount
  FROM (VALUES
        ('SAF-LOW-RAINS',   83500),     -- $835.00
        ('SAF-SHOULDER',    83500),
        ('SAF-HIGH-Q1',     93200),     -- $932.00
        ('SAF-HIGH-Q4',     93200),
        ('SAF-PEAK-MIG',   116400),     -- $1,164.00
        ('SAF-PEAK-FEST',  116400)
       ) AS t(season_code, amount)
  JOIN season s ON s.code = t.season_code
  JOIN rate_plan pl
    ON pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
   AND pl.residency_tier = 'NON_RESIDENT'
   AND pl.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = pl.id
   AND rc.component_type = 'ACCOMMODATION'
    ON CONFLICT DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, s.id, 'ADULT', 2, t.amount
  FROM (VALUES
        ('SAF-LOW-RAINS',   24000),     -- $240 per vehicle-day
        ('SAF-SHOULDER',    24000),
        ('SAF-HIGH-Q1',     24000),
        ('SAF-HIGH-Q4',     24000),
        ('SAF-PEAK-MIG',    30000),     -- $300
        ('SAF-PEAK-FEST',   30000)
       ) AS t(season_code, amount)
  JOIN season s ON s.code = t.season_code
  JOIN rate_plan pl
    ON pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
   AND pl.residency_tier = 'NON_RESIDENT'
   AND pl.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = pl.id
   AND rc.component_type = 'TRANSPORT'
    ON CONFLICT DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 6000
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id AND rc.component_type = 'GUIDE'
 WHERE pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
   AND pl.residency_tier = 'NON_RESIDENT'
   AND pl.currency = 'USD'
    ON CONFLICT DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id AND rc.component_type = 'SERVICE_FEE'
 WHERE pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'NANYUKI-KICHECHE-3D2N')
   AND pl.residency_tier = 'NON_RESIDENT'
   AND pl.currency = 'USD'
    ON CONFLICT DO NOTHING;

COMMIT;

-- ------------------------------------------------------------------ verify
--   SELECT pl.currency, s.code, rp2.amount_minor
--     FROM rate_price rp2
--     JOIN rate_component rc ON rc.id = rp2.rate_component_id
--     JOIN rate_plan pl ON pl.id = rc.rate_plan_id
--     JOIN season s ON s.id = rp2.season_id
--    WHERE pl.package_variant_id = (SELECT id FROM package_variant
--                                    WHERE code = 'NANYUKI-KICHECHE-3D2N')
--      AND rc.component_type = 'ACCOMMODATION'
--    ORDER BY pl.currency, s.code;
--
-- A resident quote for 7–9 July 2026 (peak, 2 adults, 2 nights) must total
-- KES 705,804, or 352,902 each. A regular-season date — say 5 November 2026 —
-- must total KES 567,200, or 283,600 each, because HIGH uses the mid price.
