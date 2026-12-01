-- =============================================================================
--  Add Mombasa as its own short city-and-beach break
-- =============================================================================
--
--  "Diani Beach & Mombasa" stays exactly as it is. This adds Mombasa beside it
--  as a 3 day / 2 night city-and-beach trip, so it can be booked on its own.
--
--  No rate plan yet: the hotel, activity and transfer costs have not been
--  agreed, so the site publishes no from-price for it. The card and the package
--  page say "Quote on request" and the booking form is an enquiry until the
--  tariff is loaded. The daily price check lists it as a trip with no active
--  rate plan, which is the reminder to come back and price it.
--
--  Safe to run twice.
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/add_mombasa_city_break.sql
-- =============================================================================

BEGIN;


INSERT INTO destination (slug, name, region, latitude, longitude, summary, best_time, is_published)
SELECT 'mombasa', 'Mombasa Island & North Coast', 'Mombasa, Coast',
       -4.062000, 39.678000,
       'Fort Jesus and the old town, a dhow sunset on the harbour and a slow day on the north coast beach.',
       'Jun–Oct and Dec–Mar for dry old-town mornings and calm seas', true
 WHERE NOT EXISTS (SELECT 1 FROM destination WHERE slug = 'mombasa');


INSERT INTO package (
    slug, name, destination_id, product_type, tagline, summary,
    duration_days, duration_nights, default_transport, is_published
)
SELECT 'mombasa', 'Mombasa Island & North Coast', d.id, 'PACKAGE',
       'Fort Jesus, the old town and the north coast reef',
       'Published before pricing — quoted to the dates until the tariff is loaded.',
       3, 2, 'SGR', true
  FROM destination d
 WHERE d.slug = 'mombasa'
    ON CONFLICT (slug) DO NOTHING;


INSERT INTO package_variant (
    package_id, code, name, transport_mode, accommodation_tier, is_published
)
SELECT p.id, 'MOMBASA-3D2N-SGR', 'Mombasa 3D/2N — SGR', 'SGR', 'MID', true
  FROM package p
 WHERE p.slug = 'mombasa'
    ON CONFLICT (package_id, code) DO NOTHING;


COMMIT;
