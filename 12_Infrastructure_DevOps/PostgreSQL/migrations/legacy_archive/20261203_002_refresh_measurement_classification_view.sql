-- Keep the classified Gold view aligned with the additive fact-table columns.
-- Preserve the existing view column order and append the newer location fields.
BEGIN;

CREATE OR REPLACE VIEW public.fact_hourly_measurements_classified AS
SELECT
    f.window_start,
    f.window_end,
    f.date_key,
    f.source_key,
    f.governorate_key,
    f.metric_key,
    f.average_value,
    f.minimum_value,
    f.maximum_value,
    f.measurement_count,
    f.latitude,
    f.longitude,
    f.latitude_count,
    f.longitude_count,
    f.updated_at,
    s.source_name,
    CASE
        WHEN s.source_name IN ('openaq', 'esp32_pm_sensor') THEN 'observation'
        WHEN s.source_name IN ('open_meteo_air_quality', 'open_meteo_weather') THEN 'model_output'
        ELSE 'unclassified'
    END AS measurement_class,
    f.avg_latitude,
    f.avg_longitude,
    f.location_count,
    f.source_record_count
FROM public.fact_hourly_measurements AS f
JOIN public.dim_source AS s ON s.source_key = f.source_key;

INSERT INTO public.platform_migrations(version)
VALUES ('20261203_002_refresh_measurement_classification_view')
ON CONFLICT (version) DO NOTHING;

COMMIT;
