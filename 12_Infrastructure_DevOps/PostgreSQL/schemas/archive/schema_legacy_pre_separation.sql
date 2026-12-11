--
-- PostgreSQL database dump
--

\restrict PjtxquMOGdc8yo8nHY7LIc8bigP2l7WQMIljNltm6jkz8ZkJH1J9U2ItHtdNvZ2

-- Dumped from database version 16.16 (Debian 16.16-1.pgdg13+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: anomaly_alerts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.anomaly_alerts (
    alert_id bigint NOT NULL,
    window_start timestamp with time zone NOT NULL,
    source_key bigint NOT NULL,
    governorate_key bigint NOT NULL,
    metric_key bigint NOT NULL,
    observed_value double precision NOT NULL,
    baseline_median double precision NOT NULL,
    baseline_mad double precision NOT NULL,
    deviation_score double precision NOT NULL,
    severity text NOT NULL,
    message text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    telegram_sent_at timestamp with time zone,
    telegram_message_id text,
    suppressed_at timestamp with time zone,
    suppression_reason text,
    CONSTRAINT anomaly_alerts_baseline_mad_check CHECK ((baseline_mad >= (0)::double precision)),
    CONSTRAINT anomaly_alerts_deviation_score_check CHECK ((deviation_score >= (0)::double precision)),
    CONSTRAINT anomaly_alerts_severity_check CHECK ((severity = ANY (ARRAY['warning'::text, 'critical'::text])))
);


--
-- Name: anomaly_alerts_alert_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.anomaly_alerts_alert_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: anomaly_alerts_alert_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.anomaly_alerts_alert_id_seq OWNED BY public.anomaly_alerts.alert_id;


--
-- Name: control_action_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.control_action_audit (
    action_id bigint NOT NULL,
    requested_at timestamp with time zone DEFAULT now() NOT NULL,
    completed_at timestamp with time zone,
    actor text DEFAULT 'dashboard'::text NOT NULL,
    service_key bigint,
    action text NOT NULL,
    result text NOT NULL,
    request_id text,
    details jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: control_action_audit_action_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.control_action_audit_action_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: control_action_audit_action_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.control_action_audit_action_id_seq OWNED BY public.control_action_audit.action_id;


--
-- Name: dim_date; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dim_date (
    date_key integer NOT NULL,
    date_value date NOT NULL,
    year smallint NOT NULL,
    quarter smallint NOT NULL,
    month smallint NOT NULL,
    day smallint NOT NULL,
    day_of_week smallint NOT NULL,
    month_name character varying(15),
    day_name character varying(10),
    is_weekend boolean
);


--
-- Name: dim_governorate; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dim_governorate (
    governorate_key bigint NOT NULL,
    governorate_name text NOT NULL,
    governorate_code character varying(10),
    governorate_name_ar text,
    governorate_name_en text,
    region_name text,
    centroid_latitude double precision,
    centroid_longitude double precision,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: dim_governorate_governorate_key_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.dim_governorate_governorate_key_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: dim_governorate_governorate_key_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.dim_governorate_governorate_key_seq OWNED BY public.dim_governorate.governorate_key;


--
-- Name: dim_metric; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dim_metric (
    metric_key bigint NOT NULL,
    metric_name text NOT NULL,
    unit text DEFAULT ''::text NOT NULL,
    metric_code character varying(50),
    metric_category text,
    measurement_type text,
    description text,
    aggregation_method text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: dim_metric_metric_key_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.dim_metric_metric_key_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: dim_metric_metric_key_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.dim_metric_metric_key_seq OWNED BY public.dim_metric.metric_key;


--
-- Name: dim_source; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.dim_source (
    source_key bigint NOT NULL,
    source_name text NOT NULL,
    source_code character varying(50),
    source_type text,
    provider_name text,
    source_category text,
    source_url text,
    data_format text,
    update_frequency text,
    timezone text,
    license_name text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: dim_source_source_key_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.dim_source_source_key_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: dim_source_source_key_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.dim_source_source_key_seq OWNED BY public.dim_source.source_key;


--
-- Name: fact_hourly_forecasts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fact_hourly_forecasts (
    forecast_id bigint NOT NULL,
    forecast_issued_at timestamp with time zone NOT NULL,
    forecast_valid_time timestamp with time zone NOT NULL,
    issued_date_key integer,
    valid_date_key integer,
    model_key bigint NOT NULL,
    source_key bigint NOT NULL,
    governorate_key bigint NOT NULL,
    metric_key bigint NOT NULL,
    forecast_value double precision NOT NULL,
    lower_bound double precision,
    upper_bound double precision,
    prediction_quantile double precision DEFAULT 0.5 NOT NULL,
    prediction_run_id text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: fact_hourly_forecasts_forecast_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.fact_hourly_forecasts_forecast_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: fact_hourly_forecasts_forecast_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.fact_hourly_forecasts_forecast_id_seq OWNED BY public.fact_hourly_forecasts.forecast_id;


--
-- Name: fact_hourly_measurements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fact_hourly_measurements (
    window_start timestamp with time zone NOT NULL,
    window_end timestamp with time zone NOT NULL,
    date_key integer NOT NULL,
    source_key bigint NOT NULL,
    governorate_key bigint NOT NULL,
    metric_key bigint NOT NULL,
    average_value double precision NOT NULL,
    minimum_value double precision NOT NULL,
    maximum_value double precision NOT NULL,
    measurement_count bigint NOT NULL,
    latitude double precision,
    longitude double precision,
    latitude_count bigint DEFAULT 0 NOT NULL,
    longitude_count bigint DEFAULT 0 NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    avg_latitude double precision,
    avg_longitude double precision,
    location_count bigint DEFAULT 0 NOT NULL,
    source_record_count bigint,
    CONSTRAINT fact_hourly_measurements_measurement_count_check CHECK ((measurement_count > 0))
);


--
-- Name: fact_hourly_measurements_classified; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.fact_hourly_measurements_classified AS
 SELECT f.window_start,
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
            WHEN (s.source_name = ANY (ARRAY['openaq'::text, 'esp32_pm_sensor'::text])) THEN 'observation'::text
            WHEN (s.source_name = ANY (ARRAY['open_meteo_air_quality'::text, 'open_meteo_weather'::text])) THEN 'model_output'::text
            ELSE 'unclassified'::text
        END AS measurement_class,
    f.avg_latitude,
    f.avg_longitude,
    f.location_count,
    f.source_record_count
   FROM (public.fact_hourly_measurements f
     JOIN public.dim_source s ON ((s.source_key = f.source_key)));


--
-- Name: fact_hourly_risk_assessments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fact_hourly_risk_assessments (
    risk_id bigint NOT NULL,
    assessed_at timestamp with time zone NOT NULL,
    valid_time timestamp with time zone NOT NULL,
    governorate_key bigint NOT NULL,
    metric_key bigint,
    model_key bigint,
    risk_level text NOT NULL,
    risk_score double precision,
    threshold_standard text,
    explanation text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT fact_hourly_risk_assessments_risk_level_check CHECK ((risk_level = ANY (ARRAY['low'::text, 'moderate'::text, 'high'::text, 'very_high'::text, 'hazardous'::text, 'unknown'::text])))
);


--
-- Name: fact_hourly_risk_assessments_risk_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.fact_hourly_risk_assessments_risk_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: fact_hourly_risk_assessments_risk_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.fact_hourly_risk_assessments_risk_id_seq OWNED BY public.fact_hourly_risk_assessments.risk_id;


--
-- Name: ml_model_registry; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ml_model_registry (
    registry_id bigint NOT NULL,
    model_version text NOT NULL,
    trained_at timestamp with time zone NOT NULL,
    artifact_path text NOT NULL,
    metadata jsonb NOT NULL,
    status text NOT NULL,
    registered_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ml_model_registry_status_check CHECK ((status = ANY (ARRAY['qualified_candidate'::text, 'rejected_candidate'::text])))
);


--
-- Name: ml_model_registry_registry_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ml_model_registry_registry_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ml_model_registry_registry_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ml_model_registry_registry_id_seq OWNED BY public.ml_model_registry.registry_id;


--
-- Name: model_evaluations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.model_evaluations (
    evaluation_id bigint NOT NULL,
    model_key bigint NOT NULL,
    evaluation_type text NOT NULL,
    evaluation_start timestamp with time zone,
    evaluation_end timestamp with time zone,
    sample_count bigint,
    mae double precision,
    rmse double precision,
    r2 double precision,
    metrics jsonb DEFAULT '{}'::jsonb NOT NULL,
    evaluated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: model_evaluations_evaluation_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.model_evaluations_evaluation_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: model_evaluations_evaluation_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.model_evaluations_evaluation_id_seq OWNED BY public.model_evaluations.evaluation_id;


--
-- Name: model_registry; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.model_registry (
    model_key bigint NOT NULL,
    model_name text NOT NULL,
    model_version text NOT NULL,
    framework text,
    target_metric text,
    geographic_scope text,
    prediction_horizon interval,
    artifact_uri text,
    is_active boolean DEFAULT true NOT NULL,
    deployment_status text DEFAULT 'research'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: model_registry_model_key_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.model_registry_model_key_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: model_registry_model_key_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.model_registry_model_key_seq OWNED BY public.model_registry.model_key;


--
-- Name: notification_deliveries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_deliveries (
    delivery_id bigint NOT NULL,
    notification_id bigint NOT NULL,
    recipient_id bigint NOT NULL,
    channel text DEFAULT 'telegram'::text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    attempt_count integer DEFAULT 0 NOT NULL,
    attempted_at timestamp with time zone,
    sent_at timestamp with time zone,
    external_message_id text,
    last_error text,
    CONSTRAINT notification_deliveries_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'sent'::text, 'failed'::text, 'suppressed'::text])))
);


--
-- Name: notification_deliveries_delivery_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.notification_deliveries_delivery_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notification_deliveries_delivery_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.notification_deliveries_delivery_id_seq OWNED BY public.notification_deliveries.delivery_id;


--
-- Name: notification_delivery_attempts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_delivery_attempts (
    attempt_id bigint NOT NULL,
    delivery_id bigint NOT NULL,
    attempted_at timestamp with time zone DEFAULT now() NOT NULL,
    outcome text NOT NULL,
    error_type text,
    response_code integer
);


--
-- Name: notification_delivery_attempts_attempt_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.notification_delivery_attempts_attempt_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notification_delivery_attempts_attempt_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.notification_delivery_attempts_attempt_id_seq OWNED BY public.notification_delivery_attempts.attempt_id;


--
-- Name: notification_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_events (
    notification_id bigint NOT NULL,
    event_key text NOT NULL,
    category text NOT NULL,
    severity text NOT NULL,
    title text NOT NULL,
    message text NOT NULL,
    source_component text,
    status text DEFAULT 'open'::text NOT NULL,
    dedupe_key text,
    first_seen_at timestamp with time zone DEFAULT now() NOT NULL,
    last_seen_at timestamp with time zone DEFAULT now() NOT NULL,
    resolved_at timestamp with time zone,
    metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT notification_events_severity_check CHECK ((severity = ANY (ARRAY['critical'::text, 'warning'::text, 'info'::text]))),
    CONSTRAINT notification_events_status_check CHECK ((status = ANY (ARRAY['open'::text, 'resolved'::text, 'suppressed'::text])))
);


--
-- Name: notification_events_notification_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.notification_events_notification_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notification_events_notification_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.notification_events_notification_id_seq OWNED BY public.notification_events.notification_id;


--
-- Name: notification_preferences; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_preferences (
    preference_id bigint NOT NULL,
    recipient_id bigint NOT NULL,
    category text NOT NULL,
    min_severity text DEFAULT 'warning'::text NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    cooldown_seconds integer DEFAULT 900 NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT notification_preferences_cooldown_seconds_check CHECK ((cooldown_seconds >= 0)),
    CONSTRAINT notification_preferences_min_severity_check CHECK ((min_severity = ANY (ARRAY['critical'::text, 'warning'::text, 'info'::text, 'off'::text])))
);


--
-- Name: notification_preferences_preference_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.notification_preferences_preference_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notification_preferences_preference_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.notification_preferences_preference_id_seq OWNED BY public.notification_preferences.preference_id;


--
-- Name: notification_recipients; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_recipients (
    recipient_id bigint NOT NULL,
    channel text NOT NULL,
    recipient_ref text NOT NULL,
    display_name text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT notification_recipients_channel_check CHECK ((channel = 'telegram'::text))
);


--
-- Name: notification_recipients_recipient_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.notification_recipients_recipient_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: notification_recipients_recipient_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.notification_recipients_recipient_id_seq OWNED BY public.notification_recipients.recipient_id;


--
-- Name: platform_migrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_migrations (
    version text NOT NULL,
    applied_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: processed_gold_batches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.processed_gold_batches (
    batch_id bigint NOT NULL,
    row_count bigint NOT NULL,
    source_path text NOT NULL,
    processed_at timestamp with time zone DEFAULT now() NOT NULL,
    run_id text,
    status text DEFAULT 'completed'::text NOT NULL,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    input_row_count bigint,
    inserted_count bigint,
    updated_count bigint,
    rejected_count bigint DEFAULT 0 NOT NULL,
    error_message text,
    checksum text,
    pipeline_name text,
    target_table text,
    retry_count integer DEFAULT 0 NOT NULL,
    schema_version text,
    event_time_min timestamp with time zone,
    event_time_max timestamp with time zone
);


--
-- Name: service_registry; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_registry (
    service_key bigint NOT NULL,
    service_code text NOT NULL,
    service_name text NOT NULL,
    service_category text NOT NULL,
    is_controllable boolean DEFAULT false NOT NULL,
    is_enabled boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: service_registry_service_key_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.service_registry_service_key_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: service_registry_service_key_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.service_registry_service_key_seq OWNED BY public.service_registry.service_key;


--
-- Name: service_status_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_status_events (
    event_id bigint NOT NULL,
    service_key bigint NOT NULL,
    observed_at timestamp with time zone DEFAULT now() NOT NULL,
    state text NOT NULL,
    health_status text,
    cpu_percent double precision,
    memory_bytes bigint,
    restart_count bigint,
    details jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: service_status_events_event_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.service_status_events_event_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: service_status_events_event_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.service_status_events_event_id_seq OWNED BY public.service_status_events.event_id;


--
-- Name: anomaly_alerts alert_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_alerts ALTER COLUMN alert_id SET DEFAULT nextval('public.anomaly_alerts_alert_id_seq'::regclass);


--
-- Name: control_action_audit action_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.control_action_audit ALTER COLUMN action_id SET DEFAULT nextval('public.control_action_audit_action_id_seq'::regclass);


--
-- Name: dim_governorate governorate_key; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_governorate ALTER COLUMN governorate_key SET DEFAULT nextval('public.dim_governorate_governorate_key_seq'::regclass);


--
-- Name: dim_metric metric_key; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_metric ALTER COLUMN metric_key SET DEFAULT nextval('public.dim_metric_metric_key_seq'::regclass);


--
-- Name: dim_source source_key; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_source ALTER COLUMN source_key SET DEFAULT nextval('public.dim_source_source_key_seq'::regclass);


--
-- Name: fact_hourly_forecasts forecast_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts ALTER COLUMN forecast_id SET DEFAULT nextval('public.fact_hourly_forecasts_forecast_id_seq'::regclass);


--
-- Name: fact_hourly_risk_assessments risk_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_risk_assessments ALTER COLUMN risk_id SET DEFAULT nextval('public.fact_hourly_risk_assessments_risk_id_seq'::regclass);


--
-- Name: ml_model_registry registry_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_model_registry ALTER COLUMN registry_id SET DEFAULT nextval('public.ml_model_registry_registry_id_seq'::regclass);


--
-- Name: model_evaluations evaluation_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.model_evaluations ALTER COLUMN evaluation_id SET DEFAULT nextval('public.model_evaluations_evaluation_id_seq'::regclass);


--
-- Name: model_registry model_key; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.model_registry ALTER COLUMN model_key SET DEFAULT nextval('public.model_registry_model_key_seq'::regclass);


--
-- Name: notification_deliveries delivery_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries ALTER COLUMN delivery_id SET DEFAULT nextval('public.notification_deliveries_delivery_id_seq'::regclass);


--
-- Name: notification_delivery_attempts attempt_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_delivery_attempts ALTER COLUMN attempt_id SET DEFAULT nextval('public.notification_delivery_attempts_attempt_id_seq'::regclass);


--
-- Name: notification_events notification_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_events ALTER COLUMN notification_id SET DEFAULT nextval('public.notification_events_notification_id_seq'::regclass);


--
-- Name: notification_preferences preference_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences ALTER COLUMN preference_id SET DEFAULT nextval('public.notification_preferences_preference_id_seq'::regclass);


--
-- Name: notification_recipients recipient_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_recipients ALTER COLUMN recipient_id SET DEFAULT nextval('public.notification_recipients_recipient_id_seq'::regclass);


--
-- Name: service_registry service_key; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_registry ALTER COLUMN service_key SET DEFAULT nextval('public.service_registry_service_key_seq'::regclass);


--
-- Name: service_status_events event_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_status_events ALTER COLUMN event_id SET DEFAULT nextval('public.service_status_events_event_id_seq'::regclass);


--
-- Name: anomaly_alerts anomaly_alerts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_alerts
    ADD CONSTRAINT anomaly_alerts_pkey PRIMARY KEY (alert_id);


--
-- Name: control_action_audit control_action_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.control_action_audit
    ADD CONSTRAINT control_action_audit_pkey PRIMARY KEY (action_id);


--
-- Name: dim_date dim_date_date_value_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_date
    ADD CONSTRAINT dim_date_date_value_key UNIQUE (date_value);


--
-- Name: dim_date dim_date_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_date
    ADD CONSTRAINT dim_date_pkey PRIMARY KEY (date_key);


--
-- Name: dim_governorate dim_governorate_governorate_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_governorate
    ADD CONSTRAINT dim_governorate_governorate_name_key UNIQUE (governorate_name);


--
-- Name: dim_governorate dim_governorate_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_governorate
    ADD CONSTRAINT dim_governorate_pkey PRIMARY KEY (governorate_key);


--
-- Name: dim_metric dim_metric_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_metric
    ADD CONSTRAINT dim_metric_pkey PRIMARY KEY (metric_key);


--
-- Name: dim_source dim_source_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_source
    ADD CONSTRAINT dim_source_pkey PRIMARY KEY (source_key);


--
-- Name: dim_source dim_source_source_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_source
    ADD CONSTRAINT dim_source_source_name_key UNIQUE (source_name);


--
-- Name: fact_hourly_forecasts fact_hourly_forecasts_forecast_issued_at_forecast_valid_tim_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts
    ADD CONSTRAINT fact_hourly_forecasts_forecast_issued_at_forecast_valid_tim_key UNIQUE (forecast_issued_at, forecast_valid_time, model_key, source_key, governorate_key, metric_key, prediction_quantile);


--
-- Name: fact_hourly_forecasts fact_hourly_forecasts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts
    ADD CONSTRAINT fact_hourly_forecasts_pkey PRIMARY KEY (forecast_id);


--
-- Name: fact_hourly_measurements fact_hourly_measurements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_measurements
    ADD CONSTRAINT fact_hourly_measurements_pkey PRIMARY KEY (window_start, source_key, governorate_key, metric_key);


--
-- Name: fact_hourly_risk_assessments fact_hourly_risk_assessments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_risk_assessments
    ADD CONSTRAINT fact_hourly_risk_assessments_pkey PRIMARY KEY (risk_id);


--
-- Name: ml_model_registry ml_model_registry_model_version_trained_at_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_model_registry
    ADD CONSTRAINT ml_model_registry_model_version_trained_at_key UNIQUE (model_version, trained_at);


--
-- Name: ml_model_registry ml_model_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ml_model_registry
    ADD CONSTRAINT ml_model_registry_pkey PRIMARY KEY (registry_id);


--
-- Name: model_evaluations model_evaluations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.model_evaluations
    ADD CONSTRAINT model_evaluations_pkey PRIMARY KEY (evaluation_id);


--
-- Name: model_registry model_registry_model_name_model_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.model_registry
    ADD CONSTRAINT model_registry_model_name_model_version_key UNIQUE (model_name, model_version);


--
-- Name: model_registry model_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.model_registry
    ADD CONSTRAINT model_registry_pkey PRIMARY KEY (model_key);


--
-- Name: notification_deliveries notification_deliveries_notification_id_recipient_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries
    ADD CONSTRAINT notification_deliveries_notification_id_recipient_id_key UNIQUE (notification_id, recipient_id);


--
-- Name: notification_deliveries notification_deliveries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries
    ADD CONSTRAINT notification_deliveries_pkey PRIMARY KEY (delivery_id);


--
-- Name: notification_delivery_attempts notification_delivery_attempts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_delivery_attempts
    ADD CONSTRAINT notification_delivery_attempts_pkey PRIMARY KEY (attempt_id);


--
-- Name: notification_events notification_events_event_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_events
    ADD CONSTRAINT notification_events_event_key_key UNIQUE (event_key);


--
-- Name: notification_events notification_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_events
    ADD CONSTRAINT notification_events_pkey PRIMARY KEY (notification_id);


--
-- Name: notification_preferences notification_preferences_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_pkey PRIMARY KEY (preference_id);


--
-- Name: notification_preferences notification_preferences_recipient_id_category_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_recipient_id_category_key UNIQUE (recipient_id, category);


--
-- Name: notification_recipients notification_recipients_channel_recipient_ref_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_recipients
    ADD CONSTRAINT notification_recipients_channel_recipient_ref_key UNIQUE (channel, recipient_ref);


--
-- Name: notification_recipients notification_recipients_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_recipients
    ADD CONSTRAINT notification_recipients_pkey PRIMARY KEY (recipient_id);


--
-- Name: platform_migrations platform_migrations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_migrations
    ADD CONSTRAINT platform_migrations_pkey PRIMARY KEY (version);


--
-- Name: processed_gold_batches processed_gold_batches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.processed_gold_batches
    ADD CONSTRAINT processed_gold_batches_pkey PRIMARY KEY (batch_id);


--
-- Name: service_registry service_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_registry
    ADD CONSTRAINT service_registry_pkey PRIMARY KEY (service_key);


--
-- Name: service_registry service_registry_service_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_registry
    ADD CONSTRAINT service_registry_service_code_key UNIQUE (service_code);


--
-- Name: service_status_events service_status_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_status_events
    ADD CONSTRAINT service_status_events_pkey PRIMARY KEY (event_id);


--
-- Name: anomaly_alerts uq_anomaly_alert_series_hour; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_alerts
    ADD CONSTRAINT uq_anomaly_alert_series_hour UNIQUE (window_start, source_key, governorate_key, metric_key);


--
-- Name: dim_metric uq_dim_metric_name_unit; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.dim_metric
    ADD CONSTRAINT uq_dim_metric_name_unit UNIQUE (metric_name, unit);


--
-- Name: idx_anomaly_alerts_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_anomaly_alerts_pending ON public.anomaly_alerts USING btree (created_at, alert_id) WHERE (telegram_sent_at IS NULL);


--
-- Name: idx_anomaly_alerts_pending_v2; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_anomaly_alerts_pending_v2 ON public.anomaly_alerts USING btree (created_at, alert_id) WHERE ((telegram_sent_at IS NULL) AND (suppressed_at IS NULL));


--
-- Name: idx_fact_hourly_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_fact_hourly_date ON public.fact_hourly_measurements USING btree (date_key, window_start);


--
-- Name: idx_fact_hourly_metric; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_fact_hourly_metric ON public.fact_hourly_measurements USING btree (metric_key, window_start);


--
-- Name: idx_forecasts_valid_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_forecasts_valid_time ON public.fact_hourly_forecasts USING btree (forecast_valid_time, governorate_key, metric_key);


--
-- Name: idx_notification_events_recent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_notification_events_recent ON public.notification_events USING btree (first_seen_at DESC);


--
-- Name: idx_service_status_recent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_service_status_recent ON public.service_status_events USING btree (service_key, observed_at DESC);


--
-- Name: uq_dim_governorate_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_dim_governorate_code ON public.dim_governorate USING btree (governorate_code) WHERE (governorate_code IS NOT NULL);


--
-- Name: uq_dim_metric_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_dim_metric_code ON public.dim_metric USING btree (metric_code) WHERE (metric_code IS NOT NULL);


--
-- Name: uq_dim_source_source_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_dim_source_source_code ON public.dim_source USING btree (source_code) WHERE (source_code IS NOT NULL);


--
-- Name: anomaly_alerts anomaly_alerts_governorate_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_alerts
    ADD CONSTRAINT anomaly_alerts_governorate_key_fkey FOREIGN KEY (governorate_key) REFERENCES public.dim_governorate(governorate_key);


--
-- Name: anomaly_alerts anomaly_alerts_metric_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_alerts
    ADD CONSTRAINT anomaly_alerts_metric_key_fkey FOREIGN KEY (metric_key) REFERENCES public.dim_metric(metric_key);


--
-- Name: anomaly_alerts anomaly_alerts_source_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anomaly_alerts
    ADD CONSTRAINT anomaly_alerts_source_key_fkey FOREIGN KEY (source_key) REFERENCES public.dim_source(source_key);


--
-- Name: control_action_audit control_action_audit_service_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.control_action_audit
    ADD CONSTRAINT control_action_audit_service_key_fkey FOREIGN KEY (service_key) REFERENCES public.service_registry(service_key);


--
-- Name: fact_hourly_forecasts fact_hourly_forecasts_governorate_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts
    ADD CONSTRAINT fact_hourly_forecasts_governorate_key_fkey FOREIGN KEY (governorate_key) REFERENCES public.dim_governorate(governorate_key);


--
-- Name: fact_hourly_forecasts fact_hourly_forecasts_issued_date_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts
    ADD CONSTRAINT fact_hourly_forecasts_issued_date_key_fkey FOREIGN KEY (issued_date_key) REFERENCES public.dim_date(date_key);


--
-- Name: fact_hourly_forecasts fact_hourly_forecasts_metric_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts
    ADD CONSTRAINT fact_hourly_forecasts_metric_key_fkey FOREIGN KEY (metric_key) REFERENCES public.dim_metric(metric_key);


--
-- Name: fact_hourly_forecasts fact_hourly_forecasts_model_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts
    ADD CONSTRAINT fact_hourly_forecasts_model_key_fkey FOREIGN KEY (model_key) REFERENCES public.model_registry(model_key);


--
-- Name: fact_hourly_forecasts fact_hourly_forecasts_source_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts
    ADD CONSTRAINT fact_hourly_forecasts_source_key_fkey FOREIGN KEY (source_key) REFERENCES public.dim_source(source_key);


--
-- Name: fact_hourly_forecasts fact_hourly_forecasts_valid_date_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_forecasts
    ADD CONSTRAINT fact_hourly_forecasts_valid_date_key_fkey FOREIGN KEY (valid_date_key) REFERENCES public.dim_date(date_key);


--
-- Name: fact_hourly_measurements fact_hourly_measurements_date_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_measurements
    ADD CONSTRAINT fact_hourly_measurements_date_key_fkey FOREIGN KEY (date_key) REFERENCES public.dim_date(date_key);


--
-- Name: fact_hourly_measurements fact_hourly_measurements_governorate_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_measurements
    ADD CONSTRAINT fact_hourly_measurements_governorate_key_fkey FOREIGN KEY (governorate_key) REFERENCES public.dim_governorate(governorate_key);


--
-- Name: fact_hourly_measurements fact_hourly_measurements_metric_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_measurements
    ADD CONSTRAINT fact_hourly_measurements_metric_key_fkey FOREIGN KEY (metric_key) REFERENCES public.dim_metric(metric_key);


--
-- Name: fact_hourly_measurements fact_hourly_measurements_source_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_measurements
    ADD CONSTRAINT fact_hourly_measurements_source_key_fkey FOREIGN KEY (source_key) REFERENCES public.dim_source(source_key);


--
-- Name: fact_hourly_risk_assessments fact_hourly_risk_assessments_governorate_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_risk_assessments
    ADD CONSTRAINT fact_hourly_risk_assessments_governorate_key_fkey FOREIGN KEY (governorate_key) REFERENCES public.dim_governorate(governorate_key);


--
-- Name: fact_hourly_risk_assessments fact_hourly_risk_assessments_metric_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_risk_assessments
    ADD CONSTRAINT fact_hourly_risk_assessments_metric_key_fkey FOREIGN KEY (metric_key) REFERENCES public.dim_metric(metric_key);


--
-- Name: fact_hourly_risk_assessments fact_hourly_risk_assessments_model_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fact_hourly_risk_assessments
    ADD CONSTRAINT fact_hourly_risk_assessments_model_key_fkey FOREIGN KEY (model_key) REFERENCES public.model_registry(model_key);


--
-- Name: model_evaluations model_evaluations_model_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.model_evaluations
    ADD CONSTRAINT model_evaluations_model_key_fkey FOREIGN KEY (model_key) REFERENCES public.model_registry(model_key);


--
-- Name: notification_deliveries notification_deliveries_notification_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries
    ADD CONSTRAINT notification_deliveries_notification_id_fkey FOREIGN KEY (notification_id) REFERENCES public.notification_events(notification_id);


--
-- Name: notification_deliveries notification_deliveries_recipient_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_deliveries
    ADD CONSTRAINT notification_deliveries_recipient_id_fkey FOREIGN KEY (recipient_id) REFERENCES public.notification_recipients(recipient_id);


--
-- Name: notification_delivery_attempts notification_delivery_attempts_delivery_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_delivery_attempts
    ADD CONSTRAINT notification_delivery_attempts_delivery_id_fkey FOREIGN KEY (delivery_id) REFERENCES public.notification_deliveries(delivery_id);


--
-- Name: notification_preferences notification_preferences_recipient_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_recipient_id_fkey FOREIGN KEY (recipient_id) REFERENCES public.notification_recipients(recipient_id);


--
-- Name: service_status_events service_status_events_service_key_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_status_events
    ADD CONSTRAINT service_status_events_service_key_fkey FOREIGN KEY (service_key) REFERENCES public.service_registry(service_key);


--
-- PostgreSQL database dump complete
--

\unrestrict PjtxquMOGdc8yo8nHY7LIc8bigP2l7WQMIljNltm6jkz8ZkJH1J9U2ItHtdNvZ2


-- Baseline only the pre-ledger historical correction. Current platform
-- migrations intentionally remain pending so fresh installs also receive
-- their operational seed data and any post-snapshot initialization.
INSERT INTO public.platform_migrations(version)
VALUES ('20261123_resolve_unknown_openaq_governorates')
ON CONFLICT (version) DO NOTHING;
