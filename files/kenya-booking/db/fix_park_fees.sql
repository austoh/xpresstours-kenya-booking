-- =============================================================================
--  Real park fees for the other eight parks, replacing the placeholders
-- =============================================================================
--
--  db/schema.sql already seeds these figures, so a database built from it on
--  or after 9 December 2026 needs nothing extra. Run this file on an older
--  database:
--
--      psql -v ON_ERROR_STOP=1 -d <database> -f db/fix_park_fees.sql
--
--  Safe to run twice: it clears the placeholder rows and writes the real ones.
--
--  WHERE THE NUMBERS COME FROM
--
--  Six parks are Kenya Wildlife Service parks, on the KWS conservation fee card
--  in force since 1 October 2025 (kws.go.ke park pages and the KWS fee PDF).
--  Fees are per person per day, and the card has four columns: East African
--  citizen, Kenya resident, African citizen, non-resident. This file uses the
--  Kenya resident column for our RESIDENT tier and the non-resident column for
--  NON_RESIDENT. The resident column is the higher of the two shilling columns,
--  so a quote cannot under-collect from a guest who turns out to hold a work
--  permit rather than a Kenyan ID.
--
--  Samburu is a county reserve, not KWS: the Samburu County Finance Act sets
--  USD 85 for a non-resident adult and KES 1,600 for an East African resident.
--  Older pages still show USD 70 and KES 1,000; those are out of date.
--
--  Laikipia is a private conservancy and each one sets its own fee. The figures
--  here are Ol Pejeta's 2026 tariff (USD 110 adult, KES 3,500 East African
--  resident), because that is the conservancy the Nanyuki trip is built on.
--  CONFIRM THIS before the Laikipia trip is sold: if the lodge is in a different
--  conservancy, its own rate applies and this row is wrong.
--
--  ONE DAY IS CHARGED PER NIGHT, as with the Mara: the engine bills the park fee
--  once per night of the stay.
-- =============================================================================

BEGIN;

-- Clear the placeholder rows for these parks only.
DELETE FROM park_fee
 WHERE park_id IN (
        SELECT id FROM park WHERE slug IN (
            'amboseli-np', 'hells-gate-np', 'kisite-mpunguti', 'laikipia-conservancy',
            'lake-nakuru-np', 'mount-kenya-np', 'nairobi-np', 'samburu-nr'
        )
       )
   AND source_ref ILIKE '%PLACEHOLDER%';

-- ------------------------------------------------------------------ 2026 rates
INSERT INTO park_fee (park_id, residency_tier, age_band, currency, amount_minor, basis,
                      effective_from, effective_to, source_ref)
SELECT p.id, v.tier::residency_tier, v.band::age_band, v.cur, v.amount, 'PER_PERSON_DAY',
       DATE '2026-01-01', DATE '2026-12-31', v.source
  FROM park p
  JOIN (VALUES
        -- park slug            tier            band      cur   amount_minor  source
        ('amboseli-np',        'RESIDENT',     'ADULT',  'KES',  202500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
        ('amboseli-np',        'RESIDENT',     'CHILD',  'KES',  105000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
        ('amboseli-np',        'NON_RESIDENT', 'ADULT',  'USD',    9000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
        ('amboseli-np',        'NON_RESIDENT', 'CHILD',  'USD',    4500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
        ('lake-nakuru-np',     'RESIDENT',     'ADULT',  'KES',  202500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
        ('lake-nakuru-np',     'RESIDENT',     'CHILD',  'KES',  105000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
        ('lake-nakuru-np',     'NON_RESIDENT', 'ADULT',  'USD',    9000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
        ('lake-nakuru-np',     'NON_RESIDENT', 'CHILD',  'USD',    4500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
        ('nairobi-np',         'RESIDENT',     'ADULT',  'KES',  135000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
        ('nairobi-np',         'RESIDENT',     'CHILD',  'KES',   67500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
        ('nairobi-np',         'NON_RESIDENT', 'ADULT',  'USD',    8000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
        ('nairobi-np',         'NON_RESIDENT', 'CHILD',  'USD',    4000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
        ('mount-kenya-np',     'RESIDENT',     'ADULT',  'KES',  110000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
        ('mount-kenya-np',     'RESIDENT',     'CHILD',  'KES',   55000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
        ('mount-kenya-np',     'NON_RESIDENT', 'ADULT',  'USD',    7000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
        ('mount-kenya-np',     'NON_RESIDENT', 'CHILD',  'USD',    3500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
        ('hells-gate-np',      'RESIDENT',     'ADULT',  'KES',   67500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
        ('hells-gate-np',      'RESIDENT',     'CHILD',  'KES',   35000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
        ('hells-gate-np',      'NON_RESIDENT', 'ADULT',  'USD',    5000, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
        ('hells-gate-np',      'NON_RESIDENT', 'CHILD',  'USD',    2500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
        ('kisite-mpunguti',    'RESIDENT',     'ADULT',  'KES',   67500, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident adult'),
        ('kisite-mpunguti',    'RESIDENT',     'CHILD',  'KES',   35000, 'KWS conservation fee card, in force 1 Oct 2025 — Kenya resident child'),
        ('kisite-mpunguti',    'NON_RESIDENT', 'ADULT',  'USD',    2500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident adult'),
        ('kisite-mpunguti',    'NON_RESIDENT', 'CHILD',  'USD',    1500, 'KWS conservation fee card, in force 1 Oct 2025 — non-resident child'),
        ('samburu-nr',         'RESIDENT',     'ADULT',  'KES',  160000, 'Samburu County Finance Act — East African resident adult'),
        ('samburu-nr',         'RESIDENT',     'CHILD',  'KES',   80000, 'Samburu County Finance Act — East African resident child'),
        ('samburu-nr',         'NON_RESIDENT', 'ADULT',  'USD',    8500, 'Samburu County Finance Act — non-resident adult'),
        ('samburu-nr',         'NON_RESIDENT', 'CHILD',  'USD',    5000, 'Samburu County Finance Act — non-resident child'),
        ('laikipia-conservancy','RESIDENT',    'ADULT',  'KES',  350000, 'Ol Pejeta Conservancy 2026 tariff — East African resident adult'),
        ('laikipia-conservancy','RESIDENT',    'CHILD',  'KES',  175000, 'Ol Pejeta Conservancy 2026 tariff — East African resident child'),
        ('laikipia-conservancy','NON_RESIDENT','ADULT',  'USD',   11000, 'Ol Pejeta Conservancy 2026 tariff — non-resident adult'),
        ('laikipia-conservancy','NON_RESIDENT','CHILD',  'USD',    5500, 'Ol Pejeta Conservancy 2026 tariff — non-resident child')
       ) AS v(slug, tier, band, cur, amount, source) ON v.slug = p.slug
    ON CONFLICT (park_id, residency_tier, age_band, currency, effective_from) DO NOTHING;

-- Infants enter free at every one of these gates.
INSERT INTO park_fee (park_id, residency_tier, age_band, currency, amount_minor, basis,
                      effective_from, effective_to, source_ref)
SELECT p.id, v.tier::residency_tier, 'INFANT'::age_band, v.cur, 0, 'PER_PERSON_DAY',
       DATE '2026-01-01', DATE '2026-12-31', 'Infants enter free'
  FROM park p
  JOIN (VALUES
        ('amboseli-np', 'RESIDENT', 'KES'), ('amboseli-np', 'NON_RESIDENT', 'USD'),
        ('lake-nakuru-np', 'RESIDENT', 'KES'), ('lake-nakuru-np', 'NON_RESIDENT', 'USD'),
        ('nairobi-np', 'RESIDENT', 'KES'), ('nairobi-np', 'NON_RESIDENT', 'USD'),
        ('mount-kenya-np', 'RESIDENT', 'KES'), ('mount-kenya-np', 'NON_RESIDENT', 'USD'),
        ('hells-gate-np', 'RESIDENT', 'KES'), ('hells-gate-np', 'NON_RESIDENT', 'USD'),
        ('kisite-mpunguti', 'RESIDENT', 'KES'), ('kisite-mpunguti', 'NON_RESIDENT', 'USD'),
        ('samburu-nr', 'RESIDENT', 'KES'), ('samburu-nr', 'NON_RESIDENT', 'USD'),
        ('laikipia-conservancy', 'RESIDENT', 'KES'), ('laikipia-conservancy', 'NON_RESIDENT', 'USD')
       ) AS v(slug, tier, cur) ON v.slug = p.slug
    ON CONFLICT (park_id, residency_tier, age_band, currency, effective_from) DO NOTHING;

-- ------------------------------------------------------------------ 2027 rates
-- No 2027 tariff has been published for any of these gates. The 2026 figures
-- are carried forward to 2 January 2028, the end of the rate plans, so a 2027
-- quote works. Replace these rows when the new tariffs are published.
INSERT INTO park_fee (park_id, residency_tier, age_band, currency, amount_minor, basis,
                      effective_from, effective_to, source_ref)
SELECT p.id, v.tier::residency_tier, v.band::age_band, v.cur, v.amount, 'PER_PERSON_DAY',
       DATE '2027-01-01', DATE '2028-01-02',
       'Carried forward from the 2026 tariff — no 2027 tariff published as at 9 Dec 2026'
  FROM park p
  JOIN (VALUES
        ('amboseli-np',        'RESIDENT',     'ADULT',  'KES',  202500),
        ('amboseli-np',        'RESIDENT',     'CHILD',  'KES',  105000),
        ('amboseli-np',        'RESIDENT',     'INFANT', 'KES',       0),
        ('amboseli-np',        'NON_RESIDENT', 'ADULT',  'USD',    9000),
        ('amboseli-np',        'NON_RESIDENT', 'CHILD',  'USD',    4500),
        ('amboseli-np',        'NON_RESIDENT', 'INFANT', 'USD',       0),
        ('lake-nakuru-np',     'RESIDENT',     'ADULT',  'KES',  202500),
        ('lake-nakuru-np',     'RESIDENT',     'CHILD',  'KES',  105000),
        ('lake-nakuru-np',     'RESIDENT',     'INFANT', 'KES',       0),
        ('lake-nakuru-np',     'NON_RESIDENT', 'ADULT',  'USD',    9000),
        ('lake-nakuru-np',     'NON_RESIDENT', 'CHILD',  'USD',    4500),
        ('lake-nakuru-np',     'NON_RESIDENT', 'INFANT', 'USD',       0),
        ('nairobi-np',         'RESIDENT',     'ADULT',  'KES',  135000),
        ('nairobi-np',         'RESIDENT',     'CHILD',  'KES',   67500),
        ('nairobi-np',         'RESIDENT',     'INFANT', 'KES',       0),
        ('nairobi-np',         'NON_RESIDENT', 'ADULT',  'USD',    8000),
        ('nairobi-np',         'NON_RESIDENT', 'CHILD',  'USD',    4000),
        ('nairobi-np',         'NON_RESIDENT', 'INFANT', 'USD',       0),
        ('mount-kenya-np',     'RESIDENT',     'ADULT',  'KES',  110000),
        ('mount-kenya-np',     'RESIDENT',     'CHILD',  'KES',   55000),
        ('mount-kenya-np',     'RESIDENT',     'INFANT', 'KES',       0),
        ('mount-kenya-np',     'NON_RESIDENT', 'ADULT',  'USD',    7000),
        ('mount-kenya-np',     'NON_RESIDENT', 'CHILD',  'USD',    3500),
        ('mount-kenya-np',     'NON_RESIDENT', 'INFANT', 'USD',       0),
        ('hells-gate-np',      'RESIDENT',     'ADULT',  'KES',   67500),
        ('hells-gate-np',      'RESIDENT',     'CHILD',  'KES',   35000),
        ('hells-gate-np',      'RESIDENT',     'INFANT', 'KES',       0),
        ('hells-gate-np',      'NON_RESIDENT', 'ADULT',  'USD',    5000),
        ('hells-gate-np',      'NON_RESIDENT', 'CHILD',  'USD',    2500),
        ('hells-gate-np',      'NON_RESIDENT', 'INFANT', 'USD',       0),
        ('kisite-mpunguti',    'RESIDENT',     'ADULT',  'KES',   67500),
        ('kisite-mpunguti',    'RESIDENT',     'CHILD',  'KES',   35000),
        ('kisite-mpunguti',    'RESIDENT',     'INFANT', 'KES',       0),
        ('kisite-mpunguti',    'NON_RESIDENT', 'ADULT',  'USD',    2500),
        ('kisite-mpunguti',    'NON_RESIDENT', 'CHILD',  'USD',    1500),
        ('kisite-mpunguti',    'NON_RESIDENT', 'INFANT', 'USD',       0),
        ('samburu-nr',         'RESIDENT',     'ADULT',  'KES',  160000),
        ('samburu-nr',         'RESIDENT',     'CHILD',  'KES',   80000),
        ('samburu-nr',         'RESIDENT',     'INFANT', 'KES',       0),
        ('samburu-nr',         'NON_RESIDENT', 'ADULT',  'USD',    8500),
        ('samburu-nr',         'NON_RESIDENT', 'CHILD',  'USD',    5000),
        ('samburu-nr',         'NON_RESIDENT', 'INFANT', 'USD',       0),
        ('laikipia-conservancy','RESIDENT',    'ADULT',  'KES',  350000),
        ('laikipia-conservancy','RESIDENT',    'CHILD',  'KES',  175000),
        ('laikipia-conservancy','RESIDENT',    'INFANT', 'KES',       0),
        ('laikipia-conservancy','NON_RESIDENT','ADULT',  'USD',   11000),
        ('laikipia-conservancy','NON_RESIDENT','CHILD',  'USD',    5500),
        ('laikipia-conservancy','NON_RESIDENT','INFANT', 'USD',       0)
       ) AS v(slug, tier, band, cur, amount) ON v.slug = p.slug
    ON CONFLICT (park_id, residency_tier, age_band, currency, effective_from) DO NOTHING;

COMMIT;

-- ------------------------------------------------------------------ verify
-- Expect 8 parks, 8 rows each for 2026 (adult, child, infant x 2 tiers) and 6
-- each for 2027, and no PLACEHOLDER rows left anywhere:
--
--   SELECT p.slug, COUNT(*) FILTER (WHERE effective_from = '2026-01-01') AS y2026,
--          COUNT(*) FILTER (WHERE effective_from = '2027-01-01') AS y2027
--     FROM park_fee f JOIN park p ON p.id = f.park_id
--    GROUP BY p.slug ORDER BY p.slug;
