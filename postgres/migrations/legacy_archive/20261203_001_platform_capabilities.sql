-- Additive, backwards-compatible platform capabilities migration.
-- Existing fact tables and historical rows are intentionally preserved.
BEGIN;

ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS source_code VARCHAR(50);
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS source_type TEXT;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS provider_name TEXT;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS source_category TEXT;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS source_url TEXT;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS data_format TEXT;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS update_frequency TEXT;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS timezone TEXT;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS license_name TEXT;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE dim_source ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS uq_dim_source_source_code ON dim_source(source_code) WHERE source_code IS NOT NULL;

ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS governorate_code VARCHAR(10);
ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS governorate_name_ar TEXT;
ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS governorate_name_en TEXT;
ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS region_name TEXT;
ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS centroid_latitude DOUBLE PRECISION;
ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS centroid_longitude DOUBLE PRECISION;
ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE dim_governorate ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS uq_dim_governorate_code ON dim_governorate(governorate_code) WHERE governorate_code IS NOT NULL;

ALTER TABLE dim_metric ADD COLUMN IF NOT EXISTS metric_code VARCHAR(50);
ALTER TABLE dim_metric ADD COLUMN IF NOT EXISTS metric_category TEXT;
ALTER TABLE dim_metric ADD COLUMN IF NOT EXISTS measurement_type TEXT;
ALTER TABLE dim_metric ADD COLUMN IF NOT EXISTS description TEXT;
ALTER TABLE dim_metric ADD COLUMN IF NOT EXISTS aggregation_method TEXT;
ALTER TABLE dim_metric ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE dim_metric ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE dim_metric ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS uq_dim_metric_code ON dim_metric(metric_code) WHERE metric_code IS NOT NULL;

ALTER TABLE dim_date ADD COLUMN IF NOT EXISTS month_name VARCHAR(15);
ALTER TABLE dim_date ADD COLUMN IF NOT EXISTS day_name VARCHAR(10);
ALTER TABLE dim_date ADD COLUMN IF NOT EXISTS is_weekend BOOLEAN;
UPDATE dim_date SET month_name=to_char(date_value,'FMMonth'), day_name=to_char(date_value,'FMDay'),
 is_weekend=(EXTRACT(ISODOW FROM date_value) IN (6,7))
WHERE month_name IS NULL OR day_name IS NULL OR is_weekend IS NULL;

ALTER TABLE fact_hourly_measurements ADD COLUMN IF NOT EXISTS avg_latitude DOUBLE PRECISION;
ALTER TABLE fact_hourly_measurements ADD COLUMN IF NOT EXISTS avg_longitude DOUBLE PRECISION;
ALTER TABLE fact_hourly_measurements ADD COLUMN IF NOT EXISTS location_count BIGINT NOT NULL DEFAULT 0;
UPDATE fact_hourly_measurements SET avg_latitude=latitude, avg_longitude=longitude,
 location_count=GREATEST(latitude_count,longitude_count)
WHERE avg_latitude IS NULL AND latitude IS NOT NULL OR avg_longitude IS NULL AND longitude IS NOT NULL;
ALTER TABLE fact_hourly_measurements ADD COLUMN IF NOT EXISTS source_record_count BIGINT;

ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS run_id TEXT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'completed';
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS input_row_count BIGINT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS inserted_count BIGINT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS updated_count BIGINT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS rejected_count BIGINT NOT NULL DEFAULT 0;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS error_message TEXT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS checksum TEXT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS pipeline_name TEXT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS target_table TEXT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS retry_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS schema_version TEXT;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS event_time_min TIMESTAMPTZ;
ALTER TABLE processed_gold_batches ADD COLUMN IF NOT EXISTS event_time_max TIMESTAMPTZ;
UPDATE processed_gold_batches SET completed_at=processed_at, started_at=processed_at,
 input_row_count=row_count, inserted_count=row_count WHERE completed_at IS NULL;

CREATE TABLE IF NOT EXISTS model_registry (
 model_key BIGSERIAL PRIMARY KEY, model_name TEXT NOT NULL, model_version TEXT NOT NULL,
 framework TEXT, target_metric TEXT, geographic_scope TEXT, prediction_horizon INTERVAL,
 artifact_uri TEXT, is_active BOOLEAN NOT NULL DEFAULT TRUE, deployment_status TEXT NOT NULL DEFAULT 'research',
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(model_name,model_version)
);
CREATE TABLE IF NOT EXISTS model_evaluations (
 evaluation_id BIGSERIAL PRIMARY KEY, model_key BIGINT NOT NULL REFERENCES model_registry(model_key),
 evaluation_type TEXT NOT NULL, evaluation_start TIMESTAMPTZ, evaluation_end TIMESTAMPTZ,
 sample_count BIGINT, mae DOUBLE PRECISION, rmse DOUBLE PRECISION, r2 DOUBLE PRECISION,
 metrics JSONB NOT NULL DEFAULT '{}'::jsonb, evaluated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS fact_hourly_forecasts (
 forecast_id BIGSERIAL PRIMARY KEY, forecast_issued_at TIMESTAMPTZ NOT NULL,
 forecast_valid_time TIMESTAMPTZ NOT NULL, issued_date_key INTEGER REFERENCES dim_date(date_key),
 valid_date_key INTEGER REFERENCES dim_date(date_key),
 model_key BIGINT NOT NULL REFERENCES model_registry(model_key),
 source_key BIGINT REFERENCES dim_source(source_key),
 governorate_key BIGINT NOT NULL REFERENCES dim_governorate(governorate_key),
 metric_key BIGINT NOT NULL REFERENCES dim_metric(metric_key),
 forecast_value DOUBLE PRECISION NOT NULL, lower_bound DOUBLE PRECISION,
 upper_bound DOUBLE PRECISION, prediction_quantile DOUBLE PRECISION,
 prediction_run_id TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(forecast_issued_at,forecast_valid_time,model_key,source_key,governorate_key,metric_key,prediction_quantile)
);
CREATE INDEX IF NOT EXISTS idx_forecasts_valid_time ON fact_hourly_forecasts(forecast_valid_time,governorate_key,metric_key);
CREATE TABLE IF NOT EXISTS fact_hourly_risk_assessments (
 risk_id BIGSERIAL PRIMARY KEY, assessed_at TIMESTAMPTZ NOT NULL,
 valid_time TIMESTAMPTZ NOT NULL, governorate_key BIGINT NOT NULL REFERENCES dim_governorate(governorate_key),
 metric_key BIGINT REFERENCES dim_metric(metric_key), model_key BIGINT REFERENCES model_registry(model_key),
 risk_level TEXT NOT NULL CHECK(risk_level IN ('low','moderate','high','very_high','hazardous','unknown')),
 risk_score DOUBLE PRECISION, threshold_standard TEXT, explanation TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS service_registry (
 service_key BIGSERIAL PRIMARY KEY, service_code TEXT NOT NULL UNIQUE,
 service_name TEXT NOT NULL, service_category TEXT NOT NULL,
 is_controllable BOOLEAN NOT NULL DEFAULT FALSE, is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS service_status_events (
 event_id BIGSERIAL PRIMARY KEY, service_key BIGINT NOT NULL REFERENCES service_registry(service_key),
 observed_at TIMESTAMPTZ NOT NULL DEFAULT now(), state TEXT NOT NULL,
 health_status TEXT, cpu_percent DOUBLE PRECISION, memory_bytes BIGINT,
 restart_count BIGINT, details JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_service_status_recent ON service_status_events(service_key,observed_at DESC);
CREATE TABLE IF NOT EXISTS control_action_audit (
 action_id BIGSERIAL PRIMARY KEY, requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 completed_at TIMESTAMPTZ, actor TEXT NOT NULL DEFAULT 'dashboard',
 service_key BIGINT REFERENCES service_registry(service_key),
 action TEXT NOT NULL, result TEXT NOT NULL, request_id TEXT,
 details JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS notification_recipients (
 recipient_id BIGSERIAL PRIMARY KEY, channel TEXT NOT NULL CHECK(channel IN ('telegram')),
 recipient_ref TEXT NOT NULL, display_name TEXT, is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE(channel,recipient_ref)
);
CREATE TABLE IF NOT EXISTS notification_preferences (
 preference_id BIGSERIAL PRIMARY KEY, recipient_id BIGINT NOT NULL REFERENCES notification_recipients(recipient_id),
 category TEXT NOT NULL, min_severity TEXT NOT NULL DEFAULT 'warning'
 CHECK(min_severity IN ('critical','warning','info','off')),
 enabled BOOLEAN NOT NULL DEFAULT TRUE, cooldown_seconds INTEGER NOT NULL DEFAULT 900 CHECK(cooldown_seconds>=0),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE(recipient_id,category)
);
CREATE TABLE IF NOT EXISTS notification_events (
 notification_id BIGSERIAL PRIMARY KEY, event_key TEXT NOT NULL UNIQUE,
 category TEXT NOT NULL, severity TEXT NOT NULL CHECK(severity IN ('critical','warning','info')),
 title TEXT NOT NULL, message TEXT NOT NULL, source_component TEXT,
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','resolved','suppressed')),
 dedupe_key TEXT, first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(), resolved_at TIMESTAMPTZ,
 metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_notification_events_recent ON notification_events(first_seen_at DESC);
CREATE TABLE IF NOT EXISTS notification_deliveries (
 delivery_id BIGSERIAL PRIMARY KEY, notification_id BIGINT NOT NULL REFERENCES notification_events(notification_id),
 recipient_id BIGINT NOT NULL REFERENCES notification_recipients(recipient_id),
 channel TEXT NOT NULL DEFAULT 'telegram', status TEXT NOT NULL DEFAULT 'pending'
 CHECK(status IN ('pending','sent','failed','suppressed')),
 attempt_count INTEGER NOT NULL DEFAULT 0, attempted_at TIMESTAMPTZ,
 sent_at TIMESTAMPTZ, external_message_id TEXT, last_error TEXT,
 UNIQUE(notification_id,recipient_id)
);
CREATE TABLE IF NOT EXISTS notification_delivery_attempts (
 attempt_id BIGSERIAL PRIMARY KEY, delivery_id BIGINT NOT NULL REFERENCES notification_deliveries(delivery_id),
 attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(), outcome TEXT NOT NULL,
 error_type TEXT, response_code INTEGER
);
CREATE TABLE IF NOT EXISTS platform_migrations (
 version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO service_registry(service_code,service_name,service_category,is_controllable) VALUES
 ('postgres','PostgreSQL','database',false),('kafka','Kafka','streaming',false),
 ('mqtt','MQTT Broker','iot',false),('mqtt-kafka-bridge','MQTT-Kafka Bridge','iot',false),
 ('spark-master','Spark Master','processing',false),('spark-worker','Spark Worker','processing',false),
 ('spark-bronze','Spark Bronze','processing',false),('spark-silver','Spark Silver','processing',false),
 ('spark-gold','Spark Gold','processing',false),('airflow-api-server','Airflow API','orchestration',false),
 ('airflow-scheduler','Airflow Scheduler','orchestration',false),('streamlit','Streamlit','dashboard',false),
 ('anomaly-detector','Anomaly Detector','monitoring',false),('source-control-api','Source Control API','control',false),
 
ON CONFLICT(service_code) DO NOTHING;

ALTER TABLE fact_hourly_forecasts ALTER COLUMN source_key SET NOT NULL;
UPDATE fact_hourly_forecasts SET prediction_quantile=0.5 WHERE prediction_quantile IS NULL;
ALTER TABLE fact_hourly_forecasts ALTER COLUMN prediction_quantile SET DEFAULT 0.5;
ALTER TABLE fact_hourly_forecasts ALTER COLUMN prediction_quantile SET NOT NULL;

INSERT INTO platform_migrations(version) VALUES ('20261203_001_platform_capabilities') ON CONFLICT DO NOTHING;
COMMIT;
