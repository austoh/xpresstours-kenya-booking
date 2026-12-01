-- =============================================================================
--  Price the six trips that were quoting on request — flat, all year
-- =============================================================================
--
--  Mombasa and the five staycations had no rate plan, so the booking form fell
--  back to "quote on request" and the daily price check flagged them every
--  morning.
--
--  The owner has not handed over supplier costs for these trips, so nothing
--  here splits a price into room, activities, vehicle and guide — that split
--  would be invented. Instead each plan carries ONE component holding the
--  approved sell price per person sharing:
--
--      Mombasa 3D/2N        KES 21,900 · USD 370
--      Lake Naivasha 2D/1N  KES 13,900 · USD 255
--      Nanyuki 3D/2N        KES 26,500 · USD 480
--      Ngong Hills 1 day    KES  6,900 · USD 130
--      Machakos 2D/1N       KES 12,900 · USD 240
--      Limuru 2D/1N         KES 13,500 · USD 250
--
--  The price rows have season_id NULL, which the engine reads as the base
--  rate for every season: the price does not move with the 2027 season bands.
--  The season calendars loaded for the safaris still cover the dates, so no
--  night is left without a season.
--
--  Children are 60% and infants free, as on the safari plans; the deposit is
--  30%. Replacing these rows with a real cost breakdown later is a matter of
--  adding components and deleting the single line.
--
--  Safe to run twice.
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_staycation_rates_flat.sql
-- =============================================================================

BEGIN;


-- ---------------------------------------------------------------- destinations
INSERT INTO destination (slug, name, region, summary, best_time, is_published)
SELECT v.slug, v.name, v.region, v.summary, v.best_time, true
  FROM (VALUES
    ('naivasha',   'Lake Naivasha',         'Rift Valley',
     'Boat safari, Crescent Island and Hell''s Gate, a two-hour drive from Nairobi.',
     'All year; clearest light Jun–Sep'),
    ('nanyuki',    'Nanyuki & Mount Kenya', 'Laikipia, Mount Kenya',
     'Ol Pejeta, the chimpanzee sanctuary and the Ngare Ndare canopy walk below the mountain.',
     'Jun–Oct and Jan–Feb for clear mountain mornings'),
    ('ngong-hills','Ngong Hills',           'Kajiado, near Nairobi',
     'A guided ridge walk an hour from the city, with the Rift Valley falling away on both sides.',
     'Jun–Oct and Dec–Mar for dry paths'),
    ('machakos',   'Machakos & Mua Hills',  'Machakos, Eastern Kenya',
     'Iveti forest, the People''s Park and a slow lunch in the hills an hour from Nairobi.',
     'All year; cool mornings are best'),
    ('limuru',     'Limuru & Tigoni',       'Kiambu, Central Kenya',
     'Tea estate tour and tasting, the Brackenhurst forest and a farm lunch in the highlands.',
     'All year; tea picking runs Mar–Oct')
  ) AS v(slug, name, region, summary, best_time)
 WHERE NOT EXISTS (SELECT 1 FROM destination d WHERE d.slug = v.slug);


-- -------------------------------------------------------------------- packages
--  Mombasa's package and variant already exist (db/add_mombasa_city_break.sql).
INSERT INTO package (slug, name, destination_id, product_type, tagline, summary,
                     duration_days, duration_nights, default_transport, is_published)
SELECT v.slug, v.name, d.id, v.ptype::product_type, v.tagline, v.summary,
       v.days, v.nights, v.transport::transport_mode, true
  FROM (VALUES
    ('naivasha',   'Lake Naivasha',         'PACKAGE',  'Boat safari, Crescent Island and Hell''s Gate', 'Priced flat for the year; quoted to the guest''s dates.', 2, 1, 'ROAD_VAN'),
    ('nanyuki',    'Nanyuki & Mount Kenya', 'PACKAGE',  'Ol Pejeta, the chimps and the canopy walk',      'Priced flat for the year; quoted to the guest''s dates.', 3, 2, 'ROAD_4X4'),
    ('ngong-hills','Ngong Hills',           'DAY_TRIP', 'A guided ridge walk above the Rift Valley',       'Priced flat for the year; quoted to the guest''s date.',  1, 0, 'ROAD_VAN'),
    ('machakos',   'Machakos & Mua Hills',  'PACKAGE',  'Iveti forest and a slow lunch in the hills',      'Priced flat for the year; quoted to the guest''s dates.', 2, 1, 'ROAD_VAN'),
    ('limuru',     'Limuru & Tigoni',       'PACKAGE',  'Tea estate, Brackenhurst forest and a farm lunch','Priced flat for the year; quoted to the guest''s dates.', 2, 1, 'ROAD_VAN')
  ) AS v(slug, name, ptype, tagline, summary, days, nights, transport)
  JOIN destination d ON d.slug = v.slug
 WHERE NOT EXISTS (SELECT 1 FROM package p WHERE p.slug = v.slug);


-- -------------------------------------------------------------------- variants
INSERT INTO package_variant (package_id, code, name, transport_mode, accommodation_tier, is_published)
SELECT p.id, v.code, v.vname, v.mode::transport_mode, 'MID', true
  FROM (VALUES
    ('mombasa',   'MOMBASA-3D2N-SGR',    'Mombasa 3D/2N — SGR',                    'SGR'),
    ('naivasha',  'NAIVASHA-2D1N-ROAD',  'Lake Naivasha 2D/1N — road',             'ROAD_VAN'),
    ('nanyuki',   'NANYUKI-3D2N-ROAD',   'Nanyuki & Mount Kenya 3D/2N — road',     'ROAD_4X4'),
    ('ngong-hills','NGONG-1D-HIKE',      'Ngong Hills 1 day — hike',               'ROAD_VAN'),
    ('machakos',  'MACHAKOS-2D1N-ROAD',  'Machakos & Mua Hills 2D/1N — road',      'ROAD_VAN'),
    ('limuru',    'LIMURU-2D1N-ROAD',    'Limuru & Tigoni 2D/1N — road',           'ROAD_VAN')
  ) AS v(slug, code, vname, mode)
  JOIN package p ON p.slug = v.slug
 WHERE NOT EXISTS (
       SELECT 1 FROM package_variant pv
        WHERE pv.package_id = p.id AND pv.code = v.code);


-- ----------------------------------------------------------------- rate plans
--  One resident plan in KES and one international plan in USD per trip, on the
--  same price books the safaris use, valid until 2 January 2028.
INSERT INTO rate_plan (package_variant_id, price_book_id, residency_tier, currency, fees_mode,
                       child_multiplier, infant_multiplier, deposit_pct, min_deposit_minor,
                       valid_from, valid_to, is_active)
SELECT pv.id, pb.id, t.tier::residency_tier, t.cur, 'INCLUDED'::fees_mode,
       0.600, 0.000, 0.300, 0, DATE '2026-01-01', DATE '2028-01-02', true
  FROM package_variant pv
  CROSS JOIN (VALUES
    ('RESIDENT',     'KES', 'PB-2026'),
    ('NON_RESIDENT', 'USD', 'PB-2026-USD')
  ) AS t(tier, cur, book)
  JOIN price_book pb ON pb.code = t.book
 WHERE pv.code IN ('MOMBASA-3D2N-SGR', 'NAIVASHA-2D1N-ROAD', 'NANYUKI-3D2N-ROAD',
                   'NGONG-1D-HIKE', 'MACHAKOS-2D1N-ROAD', 'LIMURU-2D1N-ROAD')
   AND NOT EXISTS (
       SELECT 1 FROM rate_plan pl
        WHERE pl.package_variant_id = pv.id
          AND pl.residency_tier = t.tier::residency_tier
          AND pl.currency::text = t.cur);


-- ---------------------------------------------------------------- the one line
--  The whole per-person price sits in a single component, so the quote shows
--  exactly the approved figure and nothing claims to know how it splits.
INSERT INTO rate_component (rate_plan_id, component_type, price_basis, label,
                            is_optional, is_taxable, sort_order)
SELECT pl.id, 'ACCOMMODATION'::component_type, 'PER_PERSON'::price_basis, l.label,
       false, true, 10
  FROM package_variant pv
  JOIN rate_plan pl ON pl.package_variant_id = pv.id
  JOIN (VALUES
    ('MOMBASA-3D2N-SGR',   'Mombasa city break — three days, per person sharing'),
    ('NAIVASHA-2D1N-ROAD', 'Lake Naivasha — two days, per person sharing'),
    ('NANYUKI-3D2N-ROAD',  'Nanyuki & Mount Kenya — three days, per person sharing'),
    ('NGONG-1D-HIKE',      'Ngong Hills — one day, per person'),
    ('MACHAKOS-2D1N-ROAD', 'Machakos & Mua Hills — two days, per person sharing'),
    ('LIMURU-2D1N-ROAD',   'Limuru & Tigoni — two days, per person sharing')
  ) AS l(code, label) ON l.code = pv.code
 WHERE NOT EXISTS (SELECT 1 FROM rate_component rc WHERE rc.rate_plan_id = pl.id);


-- ---------------------------------------------------------------- the price
--  season_id NULL = the base rate, applied to every season, so the price holds
--  all year. Per person sharing: occupancy 2, the engine's default.
INSERT INTO rate_price (rate_component_id, season_id, age_band, occupancy, amount_minor)
SELECT rc.id, NULL, 'ADULT'::age_band, 2, (r.amount * 100)::bigint
  FROM rate_component rc
  JOIN rate_plan pl ON pl.id = rc.rate_plan_id
  JOIN package_variant pv ON pv.id = pl.package_variant_id
  JOIN (VALUES
    ('MOMBASA-3D2N-SGR',   'KES', 21900), ('MOMBASA-3D2N-SGR',   'USD', 370),
    ('NAIVASHA-2D1N-ROAD', 'KES', 13900), ('NAIVASHA-2D1N-ROAD', 'USD', 255),
    ('NANYUKI-3D2N-ROAD',  'KES', 26500), ('NANYUKI-3D2N-ROAD',  'USD', 480),
    ('NGONG-1D-HIKE',      'KES',  6900), ('NGONG-1D-HIKE',      'USD', 130),
    ('MACHAKOS-2D1N-ROAD', 'KES', 12900), ('MACHAKOS-2D1N-ROAD', 'USD', 240),
    ('LIMURU-2D1N-ROAD',   'KES', 13500), ('LIMURU-2D1N-ROAD',   'USD', 250)
  ) AS r(code, cur, amount) ON r.code = pv.code AND r.cur = pl.currency::text
 WHERE NOT EXISTS (SELECT 1 FROM rate_price rp WHERE rp.rate_component_id = rc.id);


COMMIT;
