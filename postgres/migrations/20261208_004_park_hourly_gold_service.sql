-- Park the local hourly Spark Gold service. Monthly Analytics is published by Databricks.
BEGIN;
UPDATE public.service_registry
SET is_enabled = false, is_controllable = false,
    service_category = 'legacy', service_name = 'Legacy hourly Spark Gold (parked)'
WHERE service_code = 'spark-gold';
COMMIT;
