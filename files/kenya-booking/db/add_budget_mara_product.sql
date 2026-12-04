-- =============================================================================
--  New product: Maasai Mara — budget camp (3 days / 2 nights, shared vehicle)
-- =============================================================================
--
--  Apply after db/schema.sql and the seeds:
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/add_budget_mara_product.sql
--
--  Safe to run twice: every insert is guarded by its own unique key.
--
--  Two camp options, both outside the reserve near Ololaimutia Gate:
--
--    A. MARA-BUDGET-3D2N            Olailepo Mara Camp, KES 4,950 pp/n full board
--    B. MARA-BUDGET-OLMORAN-3D2N    Ol Moran Tented Camp, KES 8,250 pp/n full board
--
--  The published variant is A, the cheaper camp, because it is the one that
--  makes the 34,500 price work. B is quotable by variant code for a guest who
--  wants Ol Moran; it costs the same to the guest and 3,300 less in margin, so
--  treat it as the camp you offer when A is full.
--
--  Build, resident, per person, 2 nights:
--    A  beds 2 x 4,950 = 9,900 + park 2 x 2,000 = 4,000
--       + shared seat 9,500 = 23,400 + 3% (700) = 24,100   -> 30.1% margin at 34,500
--    B  beds 2 x 8,250 = 16,500 + 4,000 + 9,500 = 30,000
--       + 3% (900) = 30,900                               -> 10.4% margin at 34,500
--
--  Non-resident, per person, using the US$200 Mara park fee per night:
--    A  beds 2 x 80 = 160 + park 400 + seat 75 = 635 + 3% (19) = 654
--    B  beds 2 x 113 = 226 + 400 + 75 = 701 + 3% (21) = 722
--
--  The shared vehicle is one seat price per person for the whole trip, not a
--  vehicle-day charge: that is what makes a budget trip affordable for two
--  people, and it is also why the trip can only run on fixed departure days —
--  a seat has to fill before the vehicle goes. The engine cannot enforce
--  departure days; the booking form should carry the dates once the operator
--  confirms them.
-- =============================================================================

BEGIN;

-- ---------------------------------------------------------------- 1. product
INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, badge, is_published
)
SELECT 'maasai-mara-budget',
       'Maasai Mara — Budget Camp',
       d.id,
       'PACKAGE',
       'The same reserve and the same gate, in a simple tent and a shared 4x4.',
       'Three days in the Mara on a budget: a full-board tent outside the reserve, park fees included, and a seat in a shared safari vehicle.',
       3, 2, 'ROAD_VAN', 'Budget', true
  FROM destination d
 WHERE d.slug = 'maasai-mara'
    ON CONFLICT (slug) DO NOTHING;

-- ----------------------------------------------------------------- 2. variants
INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, v.code, v.name, 'ROAD_4X4'::transport_mode, 'BUDGET', v.published
  FROM package p
  CROSS JOIN (VALUES
        ('MARA-BUDGET-3D2N',         'Maasai Mara budget 3D/2N — Olailepo Mara Camp',   true),
        ('MARA-BUDGET-OLMORAN-3D2N', 'Maasai Mara budget 3D/2N — Ol Moran Tented Camp', false)
       ) AS v(code, name, published)
 WHERE p.slug = 'maasai-mara-budget'
    ON CONFLICT (package_id, code) DO NOTHING;

-- ------------------------------------------------------------------- 3. plans
INSERT INTO rate_plan (
    package_variant_id, price_book_id, residency_tier, currency, fees_mode,
    child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
    valid_from, valid_to, is_active
)
SELECT v.id, b.id, t.tier::residency_tier, t.cur,
       'INCLUDED'::fees_mode, 0.600, 0.000, 0.300, 0,
       DATE '2026-03-01', DATE '2028-01-02', true
  FROM package_variant v
  CROSS JOIN (VALUES
        ('RESIDENT',     'KES', 'PB-2026'),
        ('NON_RESIDENT', 'USD', 'PB-2026-USD')
       ) AS t(tier, cur, book)
  JOIN price_book b ON b.code = t.book
 WHERE v.code IN ('MARA-BUDGET-3D2N', 'MARA-BUDGET-OLMORAN-3D2N')
    ON CONFLICT (package_variant_id, price_book_id, residency_tier, currency) DO NOTHING;

-- -------------------------------------------------------------- 4. components
INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label, park_id, sort_order)
SELECT rp.id, v.component_type::component_type, v.price_basis::price_basis, v.label,
       CASE WHEN v.component_type = 'PARK_FEE'
            THEN (SELECT id FROM park WHERE slug = 'maasai-mara-nr')
       END,
       v.sort_order
  FROM (VALUES
        ('ACCOMMODATION', 'PER_PERSON_NIGHT', 'Camp — full board',                        10),
        ('TRANSPORT',     'PER_PERSON',       'Shared 4x4 — seat in the vehicle, Nairobi return', 20),
        ('PARK_FEE',      'PER_PERSON_NIGHT', 'Maasai Mara entry',                          30),
        ('SERVICE_FEE',   'PERCENT',          'Booking service fee',                        50)
       ) AS v(component_type, price_basis, label, sort_order)
  JOIN rate_plan rp
    ON rp.package_variant_id IN (SELECT id FROM package_variant
                                  WHERE code IN ('MARA-BUDGET-3D2N', 'MARA-BUDGET-OLMORAN-3D2N'))
 WHERE NOT EXISTS (
        SELECT 1 FROM rate_component rc
         WHERE rc.rate_plan_id = rp.id
           AND rc.component_type = v.component_type::component_type
       );

-- ------------------------------------------------------- 5. resident prices
-- Beds: the camp's own rate, held flat all year (both camps publish one
-- resident rate rather than a seasonal card).
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2,
       CASE v.code WHEN 'MARA-BUDGET-3D2N' THEN 495000 ELSE 825000 END
  FROM package_variant v
  JOIN rate_plan pl ON pl.package_variant_id = v.id
                   AND pl.residency_tier = 'RESIDENT'
                   AND pl.currency = 'KES'
  JOIN rate_component rc ON rc.rate_plan_id = pl.id
                        AND rc.component_type = 'ACCOMMODATION'
 WHERE v.code IN ('MARA-BUDGET-3D2N', 'MARA-BUDGET-OLMORAN-3D2N')
    ON CONFLICT DO NOTHING;

-- Shared seat, one price per person for the round trip.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 950000
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id
                        AND rc.component_type = 'TRANSPORT'
 WHERE pl.package_variant_id IN (SELECT id FROM package_variant
                                  WHERE code IN ('MARA-BUDGET-3D2N', 'MARA-BUDGET-OLMORAN-3D2N'))
   AND pl.residency_tier = 'RESIDENT'
   AND pl.currency = 'KES'
    ON CONFLICT DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id
                        AND rc.component_type = 'SERVICE_FEE'
 WHERE pl.package_variant_id IN (SELECT id FROM package_variant
                                  WHERE code IN ('MARA-BUDGET-3D2N', 'MARA-BUDGET-OLMORAN-3D2N'))
   AND pl.residency_tier = 'RESIDENT'
   AND pl.currency = 'KES'
    ON CONFLICT DO NOTHING;

-- --------------------------------------------------- 6. non-resident prices
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2,
       CASE v.code WHEN 'MARA-BUDGET-3D2N' THEN 8000 ELSE 11300 END
  FROM package_variant v
  JOIN rate_plan pl ON pl.package_variant_id = v.id
                   AND pl.residency_tier = 'NON_RESIDENT'
                   AND pl.currency = 'USD'
  JOIN rate_component rc ON rc.rate_plan_id = pl.id
                        AND rc.component_type = 'ACCOMMODATION'
 WHERE v.code IN ('MARA-BUDGET-3D2N', 'MARA-BUDGET-OLMORAN-3D2N')
    ON CONFLICT DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT', 2, 7500
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id
                        AND rc.component_type = 'TRANSPORT'
 WHERE pl.package_variant_id IN (SELECT id FROM package_variant
                                  WHERE code IN ('MARA-BUDGET-3D2N', 'MARA-BUDGET-OLMORAN-3D2N'))
   AND pl.residency_tier = 'NON_RESIDENT'
   AND pl.currency = 'USD'
    ON CONFLICT DO NOTHING;

INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate)
SELECT rc.id, NULL, 'ADULT', 2, 0, 0.0300
  FROM rate_plan pl
  JOIN rate_component rc ON rc.rate_plan_id = pl.id
                        AND rc.component_type = 'SERVICE_FEE'
 WHERE pl.package_variant_id IN (SELECT id FROM package_variant
                                  WHERE code IN ('MARA-BUDGET-3D2N', 'MARA-BUDGET-OLMORAN-3D2N'))
   AND pl.residency_tier = 'NON_RESIDENT'
   AND pl.currency = 'USD'
    ON CONFLICT DO NOTHING;

COMMIT;

-- ------------------------------------------------------------------ verify
-- Resident quote, 2 adults, 2 nights, must total:
--   MARA-BUDGET-3D2N          KES  48,200  (24,100 each)
--   MARA-BUDGET-OLMORAN-3D2N  KES  61,800  (30,900 each)
--
--   SELECT v.code, rc.component_type, rc.label, p.season_id, p.amount_minor
--     FROM rate_price p
--     JOIN rate_component rc ON rc.id = p.rate_component_id
--     JOIN rate_plan pl ON pl.id = rc.rate_plan_id
--     JOIN package_variant v ON v.id = pl.package_variant_id
--    WHERE v.code LIKE 'MARA-BUDGET%'
--      AND pl.residency_tier = 'RESIDENT'
--    ORDER BY v.code, rc.sort_order;
