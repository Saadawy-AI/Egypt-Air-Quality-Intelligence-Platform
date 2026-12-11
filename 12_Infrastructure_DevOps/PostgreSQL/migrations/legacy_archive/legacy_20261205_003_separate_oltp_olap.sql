-- Separate OLTP operational state from OLAP analytical facts and dimensions.
-- Safe on both existing installations and clean installs using postgres/oltp/schema.sql.
BEGIN;

CREATE TABLE IF NOT EXISTS public.processed_gold_batches (
    batch_id bigint PRIMARY KEY,
    row_count bigint NOT NULL DEFAULT 0 CHECK (row_count >= 0),
    status text NOT NULL DEFAULT 'processing'
        CHECK (status IN ('processing', 'completed', 'failed')),
    started_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    error_message text,
    retry_count integer NOT NULL DEFAULT 0 CHECK (retry_count >= 0)
);

ALTER TABLE public.processed_gold_batches
    ADD COLUMN IF NOT EXISTS row_count bigint NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'processing',
    ADD COLUMN IF NOT EXISTS started_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS completed_at timestamptz,
    ADD COLUMN IF NOT EXISTS error_message text,
    ADD COLUMN IF NOT EXISTS retry_count integer NOT NULL DEFAULT 0;

ALTER TABLE public.anomaly_alerts
    ADD COLUMN IF NOT EXISTS source_code text,
    ADD COLUMN IF NOT EXISTS source_name text,
    ADD COLUMN IF NOT EXISTS governorate_code text,
    ADD COLUMN IF NOT EXISTS governorate_name text,
    ADD COLUMN IF NOT EXISTS metric_code text,
    ADD COLUMN IF NOT EXISTS metric_name text,
    ADD COLUMN IF NOT EXISTS unit text;

DO $$
BEGIN
    IF to_regclass('public.dim_source') IS NOT NULL
       AND EXISTS (
           SELECT 1 FROM information_schema.columns
           WHERE table_schema='public' AND table_name='anomaly_alerts'
             AND column_name='source_key'
       ) THEN
        EXECUTE $sql$
            UPDATE public.anomaly_alerts a
            SET source_code = COALESCE(s.source_code, 'unknown'),
                source_name = COALESCE(s.source_name, 'Unknown source')
            FROM public.dim_source s
            WHERE a.source_key = s.source_key
              AND a.source_code IS NULL
        $sql$;
    END IF;

    IF to_regclass('public.dim_governorate') IS NOT NULL
       AND EXISTS (
           SELECT 1 FROM information_schema.columns
           WHERE table_schema='public' AND table_name='anomaly_alerts'
             AND column_name='governorate_key'
       ) THEN
        EXECUTE $sql$
            UPDATE public.anomaly_alerts a
            SET governorate_code = COALESCE(g.governorate_code, 'unknown'),
                governorate_name = COALESCE(
                    g.governorate_name_en, g.governorate_name, 'Unknown governorate'
                )
            FROM public.dim_governorate g
            WHERE a.governorate_key = g.governorate_key
              AND a.governorate_code IS NULL
        $sql$;
    END IF;

    IF to_regclass('public.dim_metric') IS NOT NULL
       AND EXISTS (
           SELECT 1 FROM information_schema.columns
           WHERE table_schema='public' AND table_name='anomaly_alerts'
             AND column_name='metric_key'
       ) THEN
        EXECUTE $sql$
            UPDATE public.anomaly_alerts a
            SET metric_code = COALESCE(m.metric_code, 'unknown'),
                metric_name = COALESCE(m.metric_name, 'Unknown metric'),
                unit = COALESCE(m.unit, '')
            FROM public.dim_metric m
            WHERE a.metric_key = m.metric_key
              AND a.metric_code IS NULL
        $sql$;
    END IF;
END
$$;

UPDATE public.anomaly_alerts
SET source_code = COALESCE(source_code, 'unknown'),
    source_name = COALESCE(source_name, 'Unknown source'),
    governorate_code = COALESCE(governorate_code, 'unknown'),
    governorate_name = COALESCE(governorate_name, 'Unknown governorate'),
    metric_code = COALESCE(metric_code, 'unknown'),
    metric_name = COALESCE(metric_name, 'Unknown metric'),
    unit = COALESCE(unit, '');

ALTER TABLE public.anomaly_alerts
    ALTER COLUMN source_code SET NOT NULL,
    ALTER COLUMN source_name SET NOT NULL,
    ALTER COLUMN governorate_code SET NOT NULL,
    ALTER COLUMN governorate_name SET NOT NULL,
    ALTER COLUMN metric_code SET NOT NULL,
    ALTER COLUMN metric_name SET NOT NULL,
    ALTER COLUMN unit SET DEFAULT '';

DO $$
DECLARE
    fk record;
BEGIN
    IF to_regclass('public.anomaly_alerts') IS NOT NULL THEN
        FOR fk IN
            SELECT conname
            FROM pg_constraint
            WHERE conrelid = 'public.anomaly_alerts'::regclass
              AND contype = 'f'
        LOOP
            EXECUTE format(
                'ALTER TABLE public.anomaly_alerts DROP CONSTRAINT %I',
                fk.conname
            );
        END LOOP;
    END IF;
END
$$;

ALTER TABLE public.anomaly_alerts
    DROP COLUMN IF EXISTS source_key,
    DROP COLUMN IF EXISTS governorate_key,
    DROP COLUMN IF EXISTS metric_key;

WITH ranked AS (
    SELECT ctid,
           row_number() OVER (
               PARTITION BY window_start, source_code, governorate_code, metric_code
               ORDER BY created_at DESC, alert_id DESC
           ) AS rn
    FROM public.anomaly_alerts
)
DELETE FROM public.anomaly_alerts a
USING ranked r
WHERE a.ctid = r.ctid AND r.rn > 1;

CREATE UNIQUE INDEX IF NOT EXISTS uq_anomaly_alerts_series_window
    ON public.anomaly_alerts (
        window_start, source_code, governorate_code, metric_code
    );

-- These are legacy analytical facts/dimensions. Their authoritative replacements
-- live in egypt_air_warehouse (core/weather/forecasting/ml).
DROP TABLE IF EXISTS public.fact_hourly_risk_assessments CASCADE;
DROP TABLE IF EXISTS public.fact_hourly_forecasts CASCADE;
DROP TABLE IF EXISTS public.fact_hourly_measurements CASCADE;
DROP TABLE IF EXISTS public.model_evaluations CASCADE;
DROP TABLE IF EXISTS public.ml_model_registry CASCADE;
DROP TABLE IF EXISTS public.dim_source CASCADE;
DROP TABLE IF EXISTS public.dim_governorate CASCADE;
DROP TABLE IF EXISTS public.dim_metric CASCADE;
DROP TABLE IF EXISTS public.dim_date CASCADE;

COMMIT;
