-- Reconcile the live long-running Compose service inventory with OLTP
-- and add indexes for dashboard history, retention and notification views.
-- Additive / non-destructive: historical service and event rows are preserved.
BEGIN;

CREATE INDEX IF NOT EXISTS ix_service_status_events_observed_at
    ON public.service_status_events(observed_at DESC);

CREATE INDEX IF NOT EXISTS ix_notification_events_open_recent
    ON public.notification_events(first_seen_at DESC)
    WHERE status='open';

CREATE INDEX IF NOT EXISTS ix_notification_deliveries_due
    ON public.notification_deliveries(attempted_at ASC NULLS FIRST, delivery_id)
    WHERE status IN ('pending','failed');

CREATE INDEX IF NOT EXISTS ix_anomaly_alerts_unsuppressed_recent
    ON public.anomaly_alerts(created_at DESC)
    WHERE suppressed_at IS NULL;

CREATE INDEX IF NOT EXISTS ix_control_action_audit_service_recent
    ON public.control_action_audit(service_key, requested_at DESC);

-- Current always-on services in the default Docker Compose runtime.
-- One-shot bootstrap/migration containers and opt-in profiles are not included.
INSERT INTO public.service_registry
    (service_code, service_name, service_category, is_controllable, is_enabled)
VALUES
    ('airflow-meta-postgres', 'Airflow Metadata PostgreSQL', 'database', false, true),
    ('docker-socket-proxy', 'Docker Socket Proxy', 'security', false, true),
    ('streamlit-operations', 'Platform Operations Dashboard', 'dashboard', false, true)
ON CONFLICT (service_code) DO UPDATE SET
    service_name = EXCLUDED.service_name,
    service_category = EXCLUDED.service_category,
    is_controllable = false,
    is_enabled = true;

-- These records are retained for historical audit but are not part of the
-- current default runtime. Optional profiles must be explicitly enabled.
UPDATE public.service_registry
SET is_enabled=false, is_controllable=false,
    service_category='optional',
    service_name=CASE service_code
        WHEN 'spark-silver' THEN 'Spark Silver (optional local-silver profile)'
        WHEN 'source-control-api' THEN 'Source Control API (optional control-api profile)'
        ELSE service_name
    END
WHERE service_code IN ('spark-silver','source-control-api');

-- Retired / removed integrations remain visible in disabled inventory only.
UPDATE public.service_registry
SET is_enabled=false, is_controllable=false, service_category='retired'
WHERE service_code IN (
    'iot-simulator','mqtt','mqtt-kafka-bridge','wokwi-mqtt-bridge',
    'postgres-olap','spark-gold','anomaly-detector'
);

COMMIT;
