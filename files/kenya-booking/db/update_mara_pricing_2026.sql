-- =============================================================================
--  Maasai Mara 3D/2N — seasonal selling prices
-- =============================================================================
--
--  Apply after db/schema.sql and the seeds:
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/update_mara_pricing_2026.sql
--
--  Safe to run twice: every statement updates existing rows by key and inserts
--  nothing. A brand new database needs it after schema.sql and the seeds —
--  without it, a reseed puts the old 34,500 tariff back.
--
--  Why this file rather than a change to the seed: the demo seed doubles as the
--  documented worked example (§4.5) that tests/test_pricing.py reproduces line
--  for line. Moving the tariff belongs in its own migration, so the example
--  stays readable and a price change is a recorded event.
--
--  What changes: only the ACCOMMODATION line, in both currencies. Transport,
--  the driver-guide fee, the park tariff and the 3% service fee are untouched.
--
--  The accommodation figure is the SELLING price of the bed, not what Sopa or a
--  camp charges us. It is set so that the finished quote lands on the round
--  shilling figure we publish, at roughly a 15% margin:
--
--    Resident, two sharing, 2 nights — the engine's couple total, then each:
--      LOW      (Apr–May)        4 x 13,115 = 52,460 beds + 18,000 vehicle
--                                  + 8,000 park + 6,000 guide = 84,460
--                                  + 3% (2,530) = 86,990  -> 43,495 each
--      HIGH     (Jan–Mar, Nov–19 Dec)
--                                4 x 16,255 = 65,020 + 20,000 + 14,000
--                                  = 99,020 + 3% (2,970) = 101,990 -> 50,995 each
--      SHOULDER (June)           4 x 17,555 = 70,220 + 21,600 + 14,000
--                                  = 105,820 + 3% (3,170) = 108,990 -> 54,495 each
--      PEAK     (Jul–Oct, 20–31 Dec)
--                                4 x 21,810 = 87,240 + 24,000 + 14,000
--                                  = 125,240 + 3% (3,760) = 129,000 -> 64,500 each
--
--    Published: 43,500 / 51,000 / 54,500 / 64,500. Each quote lands KES 5
--    under the published figure (peak exact) because the fee is rounded once
--    on the couple's total, not per person. It never comes out above it.
--
--    Non-resident, two sharing, 2 nights, quoted in USD
--      LOW      $210.50/night -> $2,000 for two  ($1,000 each)
--      HIGH     $238.00/night -> $2,144 for two  ($1,072 each)
--      SHOULDER $248.50/night -> $2,206 for two  ($1,103 each)
--      PEAK     $298.50/night -> $2,425 for two  ($1,212.50 each)
--
--  Children stay at 60% of the adult bed price. Season codes repeat in the 2026
--  and 2027 calendars, so one statement moves both years.
-- =============================================================================

BEGIN;

-- Resident (KES) — adult and child bed price per night.
UPDATE rate_price p
   SET amount_minor = t.amount
  FROM (VALUES
        ('SAF-LOW-RAINS',  'ADULT', 1311500),   -- 13,115
        ('SAF-HIGH-Q1',    'ADULT', 1625500),   -- 16,255
        ('SAF-HIGH-Q4',    'ADULT', 1625500),   -- 16,255
        ('SAF-SHOULDER',   'ADULT', 1755500),   -- 17,555
        ('SAF-PEAK-MIG',   'ADULT', 2181000),   -- 21,810
        ('SAF-PEAK-FEST',  'ADULT', 2181000),   -- 21,810
        ('SAF-LOW-RAINS',  'CHILD',  787000),   --  7,870
        ('SAF-HIGH-Q1',    'CHILD',  975500),   --  9,755
        ('SAF-HIGH-Q4',    'CHILD',  975500),   --  9,755
        ('SAF-SHOULDER',   'CHILD', 1053500),   -- 10,535
        ('SAF-PEAK-MIG',   'CHILD', 1308500),   -- 13,085
        ('SAF-PEAK-FEST',  'CHILD', 1308500)    -- 13,085
       ) AS t(season_code, band, amount)
  JOIN season s ON s.code = t.season_code
  JOIN rate_plan pl
    ON pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'MARA-3D2N-ROAD-4X4')
   AND pl.residency_tier = 'RESIDENT'
   AND pl.currency = 'KES'
  JOIN rate_component rc
    ON rc.rate_plan_id = pl.id
   AND rc.component_type = 'ACCOMMODATION'
 WHERE p.rate_component_id = rc.id
   AND p.season_id = s.id
   AND p.age_band = t.band::age_band
   AND p.occupancy = 2;

-- Non-resident (USD, amounts in cents) — adult and child bed price per night.
UPDATE rate_price p
   SET amount_minor = t.amount
  FROM (VALUES
        ('SAF-LOW-RAINS',  'ADULT', 21050),     -- $210.50
        ('SAF-HIGH-Q1',    'ADULT', 23800),     -- $238.00
        ('SAF-HIGH-Q4',    'ADULT', 23800),     -- $238.00
        ('SAF-SHOULDER',   'ADULT', 24850),     -- $248.50
        ('SAF-PEAK-MIG',   'ADULT', 29850),     -- $298.50
        ('SAF-PEAK-FEST',  'ADULT', 29850),     -- $298.50
        ('SAF-LOW-RAINS',  'CHILD', 12630),     -- $126.30
        ('SAF-HIGH-Q1',    'CHILD', 14280),     -- $142.80
        ('SAF-HIGH-Q4',    'CHILD', 14280),     -- $142.80
        ('SAF-SHOULDER',   'CHILD', 14910),     -- $149.10
        ('SAF-PEAK-MIG',   'CHILD', 17910),     -- $179.10
        ('SAF-PEAK-FEST',  'CHILD', 17910)      -- $179.10
       ) AS t(season_code, band, amount)
  JOIN season s ON s.code = t.season_code
  JOIN rate_plan pl
    ON pl.package_variant_id = (SELECT id FROM package_variant
                                 WHERE code = 'MARA-3D2N-ROAD-4X4')
   AND pl.residency_tier = 'NON_RESIDENT'
   AND pl.currency = 'USD'
  JOIN rate_component rc
    ON rc.rate_plan_id = pl.id
   AND rc.component_type = 'ACCOMMODATION'
 WHERE p.rate_component_id = rc.id
   AND p.season_id = s.id
   AND p.age_band = t.band::age_band
   AND p.occupancy = 2;

COMMIT;

-- ------------------------------------------------------------------ verify
-- Adult accommodation price per season, both currencies. Expect 13,115 /
-- 16,255 / 17,555 / 21,810 in KES and 21,050 / 23,800 / 24,850 / 29,850 in USD.
--
--   SELECT pl.currency, s.code, p.amount_minor
--     FROM rate_price p
--     JOIN rate_component rc ON rc.id = p.rate_component_id
--     JOIN rate_plan pl ON pl.id = rc.rate_plan_id
--     JOIN season s ON s.id = p.season_id
--    WHERE pl.package_variant_id = (SELECT id FROM package_variant
--                                    WHERE code = 'MARA-3D2N-ROAD-4X4')
--      AND rc.component_type = 'ACCOMMODATION'
--      AND p.age_band = 'ADULT'
--    ORDER BY pl.currency, s.code;
--
-- Resident quote after applying (2 adults, 2 nights, low season) must total
-- KES 43,500 — the figure the site advertises as its from-price in data.py.
