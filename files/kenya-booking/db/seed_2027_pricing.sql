-- =============================================================================
--  2027 rate data — keep automatic quotes working after 31 December 2026
-- =============================================================================
--
--  Apply after db/schema.sql and the 2026 seeds:
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_2027_pricing.sql
--
--  The site's engine loads the newest active plan for a variant, residency tier
--  and currency, then checks the travel date against that plan's validity. A
--  second, newer plan would therefore shadow the 2026 one and break December
--  2026 quotes. So instead of a parallel plan, this file:
--
--    1. carries the existing plans and price books through 2 January 2028
--       (the end of the festive season, so New Year stays that finish on
--        2 January still price);
--    2. adds the 2027 season calendars and seasons, mirroring 2026 dates;
--    3. copies every seasonal rate to the matching 2027 season;
--    4. adds the 2027 park and conservancy fees at the same amounts.
--
--  Amounts are deliberately unchanged: this is the same tariff carried into
--  another year, not a price increase. When the 2027 tariff is agreed, change
--  the amounts on the new season rows (or add a new price book and archive the
--  old plan) rather than editing history.
--
--  Safe to run twice: every insert is guarded by its unique key.
-- =============================================================================

BEGIN;


-- ==========================================================================
--  1. 2027 season calendars, mirroring the 2026 ones
-- ==========================================================================

INSERT INTO season_calendar (code, name, priority) VALUES
    ('safari-2027', 'Kenya safari seasonality 2027', 100),
    ('coast-2027',  'Kenya coast seasonality 2027',  100),
    ('festive-2027','Festive peak overlay 2027/28',  500)
ON CONFLICT (code) DO NOTHING;


INSERT INTO season (calendar_id, code, name, season_type, starts_on, ends_on, notes)
SELECT new_calendar.id, s.code, s.name, s.season_type,
       (s.starts_on + INTERVAL '1 year')::date,
       (s.ends_on   + INTERVAL '1 year')::date,
       s.notes
  FROM season s
  JOIN season_calendar old_calendar ON old_calendar.id = s.calendar_id
  JOIN season_calendar new_calendar
    ON new_calendar.code = replace(old_calendar.code, '-2026', '-2027')
 WHERE old_calendar.code IN ('safari-2026', 'coast-2026', 'festive-2026')
ON CONFLICT (calendar_id, code) DO NOTHING;


-- ==========================================================================
--  2. Carry the existing plans through the 2027 season
-- ==========================================================================

UPDATE rate_plan
   SET valid_to = DATE '2028-01-02'
 WHERE valid_to = DATE '2026-12-31';

UPDATE price_book
   SET valid_to = DATE '2028-01-02'
 WHERE valid_to = DATE '2026-12-31';


-- ==========================================================================
--  3. Park and conservancy fees for 2027, at the same amounts
-- ==========================================================================

INSERT INTO park_fee (
    park_id, residency_tier, age_band, currency, amount_minor, basis,
    effective_from, effective_to, source_ref
)
SELECT park_id, residency_tier, age_band, currency, amount_minor, basis,
       DATE '2027-01-01', DATE '2027-12-31', source_ref
  FROM park_fee
 WHERE effective_from = DATE '2026-01-01'
   AND effective_to   = DATE '2026-12-31'
ON CONFLICT (park_id, residency_tier, age_band, currency, effective_from) DO NOTHING;

-- The festive season runs to 2 January, so the last night of a New Year stay
-- falls in 2028. The same daily fee applies, and without it those quotes stop
-- with "no park fee for 2028-01-01".
INSERT INTO park_fee (
    park_id, residency_tier, age_band, currency, amount_minor, basis,
    effective_from, effective_to, source_ref
)
SELECT park_id, residency_tier, age_band, currency, amount_minor, basis,
       DATE '2028-01-01', DATE '2028-01-02', source_ref
  FROM park_fee
 WHERE effective_from = DATE '2027-01-01'
ON CONFLICT (park_id, residency_tier, age_band, currency, effective_from) DO NOTHING;


-- ==========================================================================
--  4. Copy every seasonal rate onto the matching 2027 season
-- ==========================================================================
--  Season codes repeat across the year calendars (SAF-HIGH-Q1, CST-LOW-RAINS,
--  FEST-PEAK...), so the matching season is the same code in the new calendar.
--  Base rows (season_id IS NULL) already apply to every date and are not copied.

INSERT INTO rate_price (
    rate_component_id, season_id, age_band, occupancy, amount_minor, percent_rate
)
SELECT rp.rate_component_id, new_season.id, rp.age_band, rp.occupancy,
       rp.amount_minor, rp.percent_rate
  FROM rate_price rp
  JOIN season old_season ON old_season.id = rp.season_id
  JOIN season_calendar old_calendar ON old_calendar.id = old_season.calendar_id
  JOIN season_calendar new_calendar
    ON new_calendar.code = replace(old_calendar.code, '-2026', '-2027')
  JOIN season new_season
    ON new_season.calendar_id = new_calendar.id
   AND new_season.code = old_season.code
 WHERE old_calendar.code IN ('safari-2026', 'coast-2026', 'festive-2026')
ON CONFLICT DO NOTHING;

COMMIT;
