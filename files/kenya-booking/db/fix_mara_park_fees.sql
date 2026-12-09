-- =============================================================================
--  Masai Mara National Reserve — real entry fees, replacing the placeholders
-- =============================================================================
--
--  db/schema.sql already seeds these figures, so a database built from it on
--  or after 9 December 2026 needs nothing extra. Run this file on a database
--  that was set up before then:
--
--      psql -v ON_ERROR_STOP=1 -d <database> -f db/fix_mara_park_fees.sql
--
--  Safe to run twice: it clears this park's rows and writes them again.
--
--  WHERE THE NUMBERS COME FROM
--  The Mara is not a KWS park. It is run by the County Government of Narok and
--  its fees are set in the Narok County Finance Act 2023, in force since
--  1 January 2024. The schedule charges per person per day, on a ticket that
--  runs 06:00 to 18:00, in two seasons:
--
--      low season   1 January  - 30 June
--      high season  1 July     - 31 December
--
--  Adult rates, 2026:
--      non-resident          USD 100 low   / USD 200 high
--      East African resident KES 2,500 low / KES 5,000 high
--      Kenyan citizen        KES 1,500 low / KES 3,000 high
--      child 9-17            USD 50        / KES 1,000 or 2,000
--      child 8 and under     free
--
--  The RESIDENT tier below uses the East African resident rate, not the Kenyan
--  citizen rate. The citizen rate is lower, and a quote built on it would
--  under-collect from a resident who holds a work permit or lives in Uganda or
--  Tanzania. Switch to the citizen figures only when the booking form asks
--  which of the two the guest is.
--
--  Narok County has published no new Act for 2027, so the 2027 rows repeat the
--  same amounts. Confirm with the county before selling a 2027 date.
--
--  ONE DAY IS CHARGED PER NIGHT. The engine bills the park fee once per night
--  of the stay, so a 2-night trip pays 2 days. That is what the rest of the
--  market does on this route (the 3-day flying safari we benchmarked also
--  charges 2 days' fee for 2 nights). A trip that wants 3 park days for
--  2 nights needs a code change, not a change here.
-- =============================================================================

BEGIN;

-- Clear the placeholder rows for this park only.
DELETE FROM park_fee
 WHERE park_id = (SELECT id FROM park WHERE slug = 'maasai-mara-nr')
   AND amount_minor >= 0;

-- ---------------------------------------------------------------- 2026 rates
INSERT INTO park_fee (park_id, residency_tier, age_band, currency, amount_minor, basis,
                      effective_from, effective_to, source_ref)
SELECT p.id, v.tier::residency_tier, v.band::age_band, v.cur, v.amount, 'PER_PERSON_DAY',
       v.valid_from, v.valid_to,
       'Narok County Finance Act 2023 (in force 1 Jan 2024), 2026 schedule — '
       || 'reads "per person per day", 06:00-18:00 ticket, two seasons'
  FROM park p
  CROSS JOIN (VALUES
        -- tier          band      currency  amount_minor  valid_from    valid_to
        ('NON_RESIDENT', 'ADULT',  'USD',    10000,        DATE '2026-01-01', DATE '2026-06-30'),
        ('NON_RESIDENT', 'ADULT',  'USD',    20000,        DATE '2026-07-01', DATE '2026-12-31'),
        ('NON_RESIDENT', 'CHILD',  'USD',     5000,        DATE '2026-01-01', DATE '2026-06-30'),
        ('NON_RESIDENT', 'CHILD',  'USD',     5000,        DATE '2026-07-01', DATE '2026-12-31'),
        ('NON_RESIDENT', 'INFANT', 'USD',        0,        DATE '2026-01-01', DATE '2026-06-30'),
        ('NON_RESIDENT', 'INFANT', 'USD',        0,        DATE '2026-07-01', DATE '2026-12-31'),
        ('RESIDENT',     'ADULT',  'KES',   250000,        DATE '2026-01-01', DATE '2026-06-30'),
        ('RESIDENT',     'ADULT',  'KES',   500000,        DATE '2026-07-01', DATE '2026-12-31'),
        ('RESIDENT',     'CHILD',  'KES',   100000,        DATE '2026-01-01', DATE '2026-06-30'),
        ('RESIDENT',     'CHILD',  'KES',   200000,        DATE '2026-07-01', DATE '2026-12-31'),
        ('RESIDENT',     'INFANT', 'KES',        0,        DATE '2026-01-01', DATE '2026-06-30'),
        ('RESIDENT',     'INFANT', 'KES',        0,        DATE '2026-07-01', DATE '2026-12-31')
       ) AS v(tier, band, cur, amount, valid_from, valid_to)
 WHERE p.slug = 'maasai-mara-nr'
    ON CONFLICT (park_id, residency_tier, age_band, currency, effective_from) DO NOTHING;

-- ---------------------------------------------------------------- 2027 rates
-- Same Act, no new schedule published. Replace these when Narok County
-- publishes one.
INSERT INTO park_fee (park_id, residency_tier, age_band, currency, amount_minor, basis,
                      effective_from, effective_to, source_ref)
SELECT p.id, v.tier::residency_tier, v.band::age_band, v.cur, v.amount, 'PER_PERSON_DAY',
       v.valid_from, v.valid_to,
       'Narok County Finance Act 2023 carried into 2027 — no new Act published as at 9 Dec 2026'
  FROM park p
  CROSS JOIN (VALUES
        ('NON_RESIDENT', 'ADULT',  'USD',    10000,        DATE '2027-01-01', DATE '2027-06-30'),
        ('NON_RESIDENT', 'ADULT',  'USD',    20000,        DATE '2027-07-01', DATE '2027-12-31'),
        ('NON_RESIDENT', 'CHILD',  'USD',     5000,        DATE '2027-01-01', DATE '2027-06-30'),
        ('NON_RESIDENT', 'CHILD',  'USD',     5000,        DATE '2027-07-01', DATE '2027-12-31'),
        ('NON_RESIDENT', 'INFANT', 'USD',        0,        DATE '2027-01-01', DATE '2027-06-30'),
        ('NON_RESIDENT', 'INFANT', 'USD',        0,        DATE '2027-07-01', DATE '2027-12-31'),
        ('RESIDENT',     'ADULT',  'KES',   250000,        DATE '2027-01-01', DATE '2027-06-30'),
        ('RESIDENT',     'ADULT',  'KES',   500000,        DATE '2027-07-01', DATE '2027-12-31'),
        ('RESIDENT',     'CHILD',  'KES',   100000,        DATE '2027-01-01', DATE '2027-06-30'),
        ('RESIDENT',     'CHILD',  'KES',   200000,        DATE '2027-07-01', DATE '2027-12-31'),
        ('RESIDENT',     'INFANT', 'KES',        0,        DATE '2027-01-01', DATE '2027-06-30'),
        ('RESIDENT',     'INFANT', 'KES',        0,        DATE '2027-07-01', DATE '2027-12-31')
       ) AS v(tier, band, cur, amount, valid_from, valid_to)
 WHERE p.slug = 'maasai-mara-nr'
    ON CONFLICT (park_id, residency_tier, age_band, currency, effective_from) DO NOTHING;

COMMIT;

-- ------------------------------------------------------------------ verify
-- Expect 24 rows, no PLACEHOLDER source, and the high season double the low:
--
--   SELECT effective_from, effective_to, residency_tier, age_band, currency,
--          amount_minor / 100 AS amount, source_ref
--     FROM park_fee f JOIN park p ON p.id = f.park_id
--    WHERE p.slug = 'maasai-mara-nr'
--    ORDER BY residency_tier, age_band, currency, effective_from;
