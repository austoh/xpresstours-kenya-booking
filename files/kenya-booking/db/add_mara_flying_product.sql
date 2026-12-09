-- =============================================================================
--  New variant: Maasai Mara — 3 days / 2 nights, FLYING (Mara Serena)
-- =============================================================================
--
--  Apply after db/schema.sql, db/seed_web_pricing.sql and the seeds:
--
--      psql -v ON_ERROR_STOP=1 -d <database> -f db/add_mara_flying_product.sql
--
--  Safe to run twice: every insert is guarded.
--
--  This adds the flying option to the existing "Maasai Mara National Reserve"
--  package as a second variant, so the road trip (MARA-3D2N-ROAD-4X4) keeps its
--  price and a guest who does not want to fly is not affected.
--
--  The difference from the road variant is the transport line:
--
--      road    TRANSPORT  PER_VEHICLE_DAY   one 4x4, priced per day
--      flying  TRANSPORT  PER_PERSON        a seat on the Wilson – Mara flight,
--                                           both ways, priced per season
--
--  The lodge's driver-guide does the game drives inside the full-board rate, so
--  there is no separate GUIDE line on the flying variant.
--
--  The variant is created UNPUBLISHED and with no prices. Do not publish it
--  until the lodge's net rate and the airline's fare are in this file: with no
--  price the engine refuses to quote (PRICING_GAP), which is the correct
--  behaviour, but nothing must reach the website in that state.
-- =============================================================================

BEGIN;

-- ----------------------------------------------------------------- 1. variant
INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id,
       'MARA-3D2N-FLY',
       'Maasai Mara 3D/2N — flying to Mara Serena',
       'DOMESTIC_FLIGHT'::transport_mode,
       'LUXURY',
       false
  FROM package p
 WHERE p.slug = 'maasai-mara'
    ON CONFLICT (package_id, code) DO NOTHING;

-- ------------------------------------------------------------------- 2. plans
INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, t.tier::residency_tier, t.cur,
       'INCLUDED'::fees_mode, 0.600, 0.000, 0.300, 0,
       DATE '2026-01-01', DATE '2028-01-02', true
  FROM package_variant v
  CROSS JOIN (VALUES
        ('RESIDENT',     'KES', 'PB-2026'),
        ('NON_RESIDENT', 'USD', 'PB-2026-USD')
       ) AS t(tier, cur, book)
  JOIN price_book b ON b.code = t.book
 WHERE v.code = 'MARA-3D2N-FLY'
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;

-- -------------------------------------------------------------- 3. components
INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       CASE WHEN v.component_type = 'PARK_FEE'
            THEN (SELECT id FROM park WHERE slug = 'maasai-mara-nr')
       END,
       v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Mara Serena — full board, per person per night', 10),
        ('TRANSPORT',     'PER_PERSON',       'Return flight Wilson — Mara Serena, per person',   20),
        ('PARK_FEE',      'PER_PERSON_NIGHT', 'Maasai Mara entry',                               30),
        ('SERVICE_FEE',   'PERCENT',          'Booking service fee',                             50)
       ) AS v(component_type, price_basis, label, sort_order)
  JOIN rate_plan rp ON rp.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MARA-3D2N-FLY')
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );

-- ------------------------------------------------------------- 4. service fee
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id
                        AND rc.component_type = 'SERVICE_FEE'
 WHERE pl.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MARA-3D2N-FLY')
    ON CONFLICT DO NOTHING;

COMMIT;

-- ------------------------------------------------------------------ 5. prices
-- Fill these in when Serena sends over its net rate and the airline sends its
-- fare. One row per season per component. Season codes: SAF-HIGH-Q1,
-- SAF-LOW-RAINS, SAF-SHOULDER, SAF-PEAK-MIG, SAF-HIGH-Q4, SAF-PEAK-FEST
-- (repeat for 2027: the 2027 rows have the same codes).
--
-- Residence tier must match the plan: RESIDENT prices in KES, NON_RESIDENT in USD.
--
-- Template — replace the amounts and uncomment:
--
-- INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
-- SELECT rc.id, s.id, 'ADULT', 2, :amount_minor
--   FROM rate_plan pl
--   JOIN rate_component rc ON rc.rate_plan_id = pl.id AND rc.component_type = :component
--   JOIN season s ON s.code = :season_code AND s.starts_on >= :year_start AND s.starts_on < :year_end
--  WHERE pl.package_variant_id = (SELECT id FROM package_variant WHERE code = 'MARA-3D2N-FLY')
--    AND pl.residency_tier = :tier
--    AND NOT EXISTS (SELECT 1 FROM rate_price p
--                     WHERE p.rate_component_id = rc.id AND p.season_id = s.id);
--
-- The 2026 Mara park fee already exists and this variant reads it through the
-- PARK_FEE component, so nothing extra is needed for it — but it is stamped
-- PLACEHOLDER in the park_fee table and must be replaced with the authority
-- tariff before this trip is sold.
