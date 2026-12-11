-- Retire the PostgreSQL Gold-loader ledger after the DWH cutover to Delta Gold.
-- The table is exclusively owned by the removed PostgreSQL OLAP loader.
BEGIN;
DROP TABLE IF EXISTS public.processed_gold_batches;
UPDATE public.service_registry
SET is_enabled = false, is_controllable = false,
    service_category = 'legacy', service_name = 'Retired PostgreSQL OLAP'
WHERE service_code = 'postgres-olap';
UPDATE public.service_registry
SET is_enabled = false, is_controllable = false,
    service_category = 'legacy', service_name = 'Anomaly Detector (parked)'
WHERE service_code = 'anomaly-detector';
COMMIT;
