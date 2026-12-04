-- =============================================================================
--  Maasai Mara 3D/2N — bring the non-safari season rows onto the right tariff
-- =============================================================================
--
--  Apply after db/update_mara_pricing_2026.sql:
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/fix_mara_stray_seasons.sql
--
--  Safe to run twice: it copies values that are already in place the second time.
--
--  Why this exists. A rate plan carries a price row for every season code, not
--  just the ones its own calendar uses — that is how the seed was built, so a
--  plan can answer whatever season the engine resolves for a night. The Mara
--  plan therefore also holds rows keyed to the coast seasons and to the festive
--  overlay, still carrying the old 34,500-tariff numbers:
--
--      coast-2026/2027  ACCOMMODATION  9,800 (low) … 17,000 (peak)
--      festive          ACCOMMODATION 17,000,  TRANSPORT 16,000 per vehicle-day
--
--  Two ways those rows reach a quote:
--
--   1. A tie. Coast and safari calendars both sit at priority 100, so for
--      Jan–Mar, Apr–May and 16–30 June the engine has two seasons with the same
--      priority and the same type. Either can win, and a coast row would then
--      quote 9,800 for a Mara night.
--   2. A higher rank. The festive overlay (priority 500) always wins 20 Dec–2
--      Jan, and coast PEAK beats safari HIGH on 15–19 Dec. Both were quoting the
--      old peak bed and the old 16,000 vehicle-day.
--
--  The fix is not to delete them — 15–19 Dec would then have no row at all and
--  the quote would fail. It is to give each stray row the value of the safari
--  season that would otherwise apply, which is what this file does by copying
--  from that season's own row rather than hardcoding numbers:
--
--      CST-HIGH-Q1     <- SAF-HIGH-Q1      (Jan–Mar)
--      CST-LOW-RAINS   <- SAF-LOW-RAINS    (Apr–May)
--      CST-SHOULDER    <- SAF-SHOULDER     (16–30 Jun)
--      CST-SHOULDER2   <- SAF-HIGH-Q4      (Nov–14 Dec, never decides, kept safe)
--      CST-HIGH-Q3     <- SAF-PEAK-MIG     (Jul–Oct, never decides, kept safe)
--      CST-PEAK-FEST   <- SAF-HIGH-Q4      (decides 15–19 Dec, which is high season)
--      FEST-PEAK       <- SAF-PEAK-MIG     (20 Dec–2 Jan, festive peak)
--
--  CST-PEAK-FEST mapping to high season rather than peak is deliberate: the
--  festive overlay covers 20 Dec–2 Jan at priority 500, so the low-priority
--  coast PEAK row can only ever be selected in the five days before it, 15–19
--  December, which the calendar prices as high season.
--
-- ---------------------------------------------------------------------------
BEGIN;

WITH mapping (target_code, source_code) AS (
    VALUES
        ('CST-HIGH-Q1',   'SAF-HIGH-Q1'),
        ('CST-LOW-RAINS', 'SAF-LOW-RAINS'),
        ('CST-SHOULDER',  'SAF-SHOULDER'),
        ('CST-SHOULDER2', 'SAF-HIGH-Q4'),
        ('CST-HIGH-Q3',   'SAF-PEAK-MIG'),
        ('CST-PEAK-FEST', 'SAF-HIGH-Q4'),
        ('FEST-PEAK',     'SAF-PEAK-MIG')
)
UPDATE rate_price dst
   SET amount_minor  = src.amount_minor,
       percent_rate  = src.percent_rate
  FROM mapping m
  JOIN season target_season ON target_season.code = m.target_code
  JOIN season source_season ON source_season.code = m.source_code
  JOIN rate_price src ON src.season_id = source_season.id
  JOIN rate_component rc_src ON rc_src.id = src.rate_component_id
 WHERE dst.season_id = target_season.id
   AND src.rate_component_id = dst.rate_component_id
   AND src.age_band = dst.age_band
   AND src.occupancy = dst.occupancy
   AND rc_src.rate_plan_id IN (
        SELECT pl.id
          FROM rate_plan pl
          JOIN package_variant v ON v.id = pl.package_variant_id
         WHERE v.code = 'MARA-3D2N-ROAD-4X4'
       );

COMMIT;

-- ------------------------------------------------------------------ verify
-- No accommodation row on this plan should still carry the old tariff. This
-- must return nothing (the check is on ACCOMMODATION only: 900000, 1000000 and
-- 1200000 are the current vehicle-day rates, so they are legitimate transport
-- values, not stale ones):
--
--   SELECT p.amount_minor, count(*)
--     FROM rate_price p
--     JOIN rate_component rc ON rc.id = p.rate_component_id
--     JOIN rate_plan pl ON pl.id = rc.rate_plan_id
--     JOIN package_variant v ON v.id = pl.package_variant_id
--    WHERE v.code = 'MARA-3D2N-ROAD-4X4'
--      AND rc.component_type = 'ACCOMMODATION'
--      AND p.amount_minor IN (980000, 1250000, 1700000)
--    GROUP BY 1;
--
-- Quotes that must hold afterwards, two adults, two nights, resident:
--
--   Apr–May  86,990  (43,495 each)      Jul–Oct  129,000  (64,500 each)
--   Jan–Mar  101,990 (50,995 each)      15–19 Dec 101,990 (50,995 each)
--   June     108,990 (54,495 each)      20–31 Dec 129,000 (64,500 each)
