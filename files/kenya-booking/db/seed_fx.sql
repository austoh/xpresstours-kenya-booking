-- =============================================================================
--  Demo FX rates — USD → KES
-- =============================================================================
--
--  ILLUSTRATIVE PLACEHOLDER DATA. These are not real CBK quotes; they exist so
--  a USD-priced quote can be paid over M-Pesa in a demo or a test. In
--  production the nightly job (§4.7) inserts the CBK daily mean here and this
--  file is not loaded.
--
--      psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_fx.sql
--
--  Re-runnable: the (base_ccy, quote_ccy, fetched_at) unique key means a second
--  run adds nothing.
-- =============================================================================

INSERT INTO fx_rate (base_ccy, quote_ccy, rate, source, fetched_at) VALUES
    ('USD', 'KES', 129.100000, 'CBK', TIMESTAMPTZ '2026-11-24 09:00:00+03'),
    ('USD', 'KES', 128.950000, 'CBK', TIMESTAMPTZ '2026-11-25 09:00:00+03'),
    ('USD', 'KES', 129.050000, 'CBK', TIMESTAMPTZ '2026-11-26 09:00:00+03')
ON CONFLICT (base_ccy, quote_ccy, fetched_at) DO NOTHING;
