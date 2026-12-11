"""Read-only cross-layer EAQI health checks used by Airflow.

This module deliberately contains no Spark work and no Databricks write API calls.
It checks orchestration, broker connectivity, configured Jobs metadata, and the
validated products consumed by Streamlit.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.request import urlopen
from zoneinfo import ZoneInfo

EXPECTED_DATABRICKS_JOBS = {
    "DATABRICKS_BRONZE_JOB_ID": "eaqi-bronze-serverless-incremental",
    "DATABRICKS_SILVER_JOB_ID": "eaqi-silver-serverless-incremental",
    "DATABRICKS_AQI_GOLD_JOB_ID": "eaqi-governorate-aqi-gold-publish-once",
    "DATABRICKS_AQI_EXPORT_JOB_ID": "eaqi-governorate-aqi-snapshot-export-once",
    "DATABRICKS_CAMS_ANALYTICS_SILVER_JOB_ID": "eaqi-cams-hourly-to-monthly-silver-v2",
    "DATABRICKS_MONTHLY_ANALYTICS_GOLD_JOB_ID": "eaqi-governorate-monthly-analytics-publish-once",
    "DATABRICKS_MONTHLY_ANALYTICS_EXPORT_JOB_ID": "eaqi-governorate-ranking-snapshot-export-once",
}
REQUIRED_EVENTHUB_TOPICS = {
    "air-quality",
    "weather",
    "openaq-measurements",
}
REQUIRED_LOCAL_KAFKA_TOPICS = {
    "air-quality",
    "weather",
    "openaq-measurements",
    "silver-batch-notifications",
}
EXPECTED_GOVERNORATES = 27


def _parse_datetime(value: Any, timezone_name: str = "Africa/Cairo") -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A required timestamp is missing.")
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(timezone_name))
    return parsed.astimezone(timezone.utc)


def _read_json(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    if not source.is_file():
        raise RuntimeError(f"Required published snapshot is missing: {source}")
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Published snapshot is unreadable: {source.name}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"Published snapshot must be a JSON object: {source.name}")
    return value


def validate_aqi_snapshot(
    snapshot: dict[str, Any],
    *,
    now: datetime | None = None,
    required_future_hours: int = 48,
) -> dict[str, Any]:
    """Validate the exact AQI dashboard contract, freshness, and 27-governorate horizon."""
    if snapshot.get("validation_status") != "passed":
        raise RuntimeError("AQI snapshot validation_status is not passed.")

    current = snapshot.get("current") or []
    codes = {str(row.get("governorate_code")) for row in current}
    if len(current) != EXPECTED_GOVERNORATES or len(codes) != EXPECTED_GOVERNORATES:
        raise RuntimeError("AQI current snapshot must contain 27 unique governorates.")

    timezone_name = str(snapshot.get("reporting_timezone") or "Africa/Cairo")
    latest_model_hour = _parse_datetime(
        snapshot.get("latest_common_model_hour_cairo"), timezone_name
    )

    by_governorate: dict[str, set[datetime]] = {code: set() for code in codes}
    for row in snapshot.get("series") or []:
        code = str(row.get("governorate_code"))
        if code not in by_governorate:
            continue
        if row.get("is_forecast") is not True or row.get("is_complete") is not True:
            continue
        event_time = _parse_datetime(
            row.get("event_time_cairo") or row.get("event_time_utc_iso"),
            timezone_name,
        )
        if event_time > latest_model_hour:
            by_governorate[code].add(event_time)

    if any(len(hours) < required_future_hours for hours in by_governorate.values()):
        minimum = min((len(hours) for hours in by_governorate.values()), default=0)
        raise RuntimeError(
            f"AQI future horizon is incomplete: minimum {minimum}/{required_future_hours} "
            "complete hourly instants per governorate."
        )

    common_hours = (
        set.intersection(*by_governorate.values()) if by_governorate else set()
    )
    if len(common_hours) < required_future_hours:
        raise RuntimeError(
            f"AQI snapshot has only {len(common_hours)}/{required_future_hours} "
            "common future hourly instants across all 27 governorates."
        )

    expected_hours = {
        latest_model_hour + timedelta(hours=offset)
        for offset in range(1, required_future_hours + 1)
    }
    missing_hours = expected_hours - common_hours
    if missing_hours:
        raise RuntimeError(
            f"AQI first {required_future_hours}-hour forecast window has "
            f"{len(missing_hours)} missing common hourly instants."
        )

    retrieval = snapshot.get("earliest_retrieval_cairo") or snapshot.get(
        "latest_retrieval_cairo"
    )
    retrieved_at = _parse_datetime(retrieval, timezone_name)
    current_time = now or datetime.now(ZoneInfo(timezone_name))
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=ZoneInfo(timezone_name))
    current_time = current_time.astimezone(timezone.utc)
    age_minutes = (current_time - retrieved_at).total_seconds() / 60
    freshness_limit = float(snapshot.get("source_freshness_threshold_minutes") or 180)
    if age_minutes < -5 or age_minutes > freshness_limit:
        raise RuntimeError(
            f"AQI source data is stale or future-dated ({age_minutes:.1f} minutes; "
            f"limit {freshness_limit:.0f})."
        )

    return {
        "status": "healthy",
        "governorates": len(codes),
        "series_rows": len(snapshot.get("series") or []),
        "common_future_hours": len(common_hours),
        "minimum_governorate_future_hours": min(map(len, by_governorate.values())),
        "source_age_minutes": round(age_minutes, 1),
        "freshness_limit_minutes": freshness_limit,
    }


def check_aqi_snapshot(
    path: str | Path = "/opt/eaqi-analytics/aqi_snapshot.json",
) -> dict[str, Any]:
    return validate_aqi_snapshot(_read_json(path))


def validate_monthly_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    if snapshot.get("validation_status") != "passed":
        raise RuntimeError("Monthly ranking snapshot validation_status is not passed.")
    ranking = snapshot.get("ranking") or []
    codes = {str(row.get("governorate_code")) for row in ranking}
    fact_rows = (snapshot.get("counts") or {}).get("fact_rows")
    if len(ranking) != EXPECTED_GOVERNORATES or len(codes) != EXPECTED_GOVERNORATES:
        raise RuntimeError("Monthly ranking must contain 27 unique governorates.")
    if fact_rows != 324:
        raise RuntimeError(f"Monthly Gold fact_rows must equal 324, got {fact_rows!r}.")
    return {"status": "healthy", "governorates": len(ranking), "fact_rows": fact_rows}


def check_monthly_snapshot(
    path: str | Path = "/opt/eaqi-analytics/ranking_snapshot.json",
) -> dict[str, Any]:
    return validate_monthly_snapshot(_read_json(path))


def validate_cams_eac4_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    if snapshot.get("validation_status") != "passed":
        raise RuntimeError("CAMS EAC4 snapshot validation_status is not passed.")
    if snapshot.get("independent_monthly_verification") != "passed":
        raise RuntimeError("CAMS EAC4 independent monthly verification is not passed.")
    expected = {"hourly": 6696, "daily": 837, "monthly": 27}
    actual = {
        "hourly": len(snapshot.get("hourly") or []),
        "daily": len(snapshot.get("daily") or []),
        "monthly": len(snapshot.get("monthly") or []),
    }
    if actual != expected or snapshot.get("counts") != expected:
        raise RuntimeError(f"CAMS EAC4 snapshot row counts are invalid: {actual!r}.")
    return {"status": "healthy", "counts": actual}


def check_cams_eac4_snapshot(
    path: str | Path = "/opt/eaqi-analytics/cams_eac4_snapshot.json",
) -> dict[str, Any]:
    return validate_cams_eac4_snapshot(_read_json(path))


def check_airflow_control_plane(
    health_url: str = "http://airflow-api-server:8080/api/v2/monitor/health",
) -> dict[str, Any]:
    try:
        with urlopen(health_url, timeout=10) as response:
            health = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(
            f"Airflow health endpoint is unavailable: {type(exc).__name__}."
        ) from exc
    components = ("metadatabase", "scheduler", "triggerer", "dag_processor")
    statuses = {name: (health.get(name) or {}).get("status") for name in components}
    unhealthy = [name for name, status in statuses.items() if status != "healthy"]
    if unhealthy:
        raise RuntimeError(f"Airflow components are not healthy: {unhealthy!r}.")
    return {"status": "healthy", "components": statuses}


def check_streamlit_dashboard(
    health_url: str = "http://streamlit:8501/_stcore/health",
) -> dict[str, Any]:
    """Read the main Streamlit health endpoint over the shared application network."""
    try:
        with urlopen(health_url, timeout=10) as response:
            body = response.read(128).decode("utf-8", errors="replace").strip().lower()
            status_code = getattr(response, "status", 200)
    except Exception as exc:
        raise RuntimeError(
            f"Streamlit dashboard health endpoint is unavailable: {type(exc).__name__}."
        ) from exc
    if status_code != 200 or body != "ok":
        raise RuntimeError(
            f"Streamlit dashboard health check returned HTTP {status_code} and body {body!r}."
        )
    return {"status": "healthy", "http_status": status_code}


def _check_topics(
    bootstrap_servers: str,
    required_topics: set[str],
    *,
    security: dict[str, Any] | None = None,
    admin_client_class=None,
    client_id: str,
) -> dict[str, Any]:
    if admin_client_class is None:
        from kafka import KafkaAdminClient

        admin_client_class = KafkaAdminClient
    admin = admin_client_class(
        bootstrap_servers=bootstrap_servers,
        **(security or {}),
        request_timeout_ms=15000,
        client_id=client_id,
    )
    try:
        available = set(admin.list_topics())
    finally:
        admin.close()
    missing = sorted(required_topics - available)
    if missing:
        raise RuntimeError(
            f"Required Kafka-compatible topics are missing: {missing!r}."
        )
    return {"status": "healthy", "required_topics": sorted(required_topics)}


def check_local_kafka_topics() -> dict[str, Any]:
    from ingestion.config.kafka_security import (
        default_bootstrap_servers,
        kafka_python_security_config,
    )

    return _check_topics(
        default_bootstrap_servers(),
        REQUIRED_LOCAL_KAFKA_TOPICS,
        security=kafka_python_security_config(),
        client_id="eaqi-airflow-project-health-local",
    )


def check_eventhubs_topics(connection=None, admin_client_class=None) -> dict[str, Any]:
    """Read production Event Hubs Kafka metadata; never publishes or changes topics."""
    if connection is None:
        from airflow.hooks.base import BaseHook

        connection_id = os.getenv(
            "EVENTHUBS_AIRFLOW_CONNECTION_ID", "eaqi_eventhubs_kafka"
        )
        connection = BaseHook.get_connection(connection_id)

    namespace = (
        (connection.host or "").strip().lower().removesuffix(".servicebus.windows.net")
    )
    sas_connection_string = connection.password or ""
    if (
        not re.fullmatch(r"[a-z0-9-]{6,50}", namespace)
        or "Endpoint=sb://" not in sas_connection_string
        or "SharedAccessKeyName=" not in sas_connection_string
        or "SharedAccessKey=" not in sas_connection_string
    ):
        raise RuntimeError("The configured Event Hubs Airflow connection is invalid.")

    security = {
        "security_protocol": "SASL_SSL",
        "sasl_mechanism": "PLAIN",
        "sasl_plain_username": "$ConnectionString",
        "sasl_plain_password": sas_connection_string,
    }
    return _check_topics(
        f"{namespace}.servicebus.windows.net:9093",
        REQUIRED_EVENTHUB_TOPICS,
        security=security,
        admin_client_class=admin_client_class,
        client_id="eaqi-airflow-project-health-eventhubs",
    )


def check_databricks_jobs_readiness(
    environ: dict[str, str] | None = None,
    request=None,
) -> dict[str, Any]:
    """Read configured Jobs metadata only. It intentionally cannot submit or start a Job."""
    env = os.environ if environ is None else environ
    if request is None:
        from databricks_jobs import _request

        request = _request

    jobs = {}
    for variable, expected_name in EXPECTED_DATABRICKS_JOBS.items():
        job_id = str(env.get(variable, "")).strip()
        if not job_id.isdigit():
            raise RuntimeError(
                f"{variable} is missing or is not a numeric Databricks job ID."
            )
        detail = request("GET", f"/api/2.1/jobs/get?job_id={int(job_id)}")
        settings = detail.get("settings") or {}
        actual_name = settings.get("name")
        if actual_name != expected_name:
            raise RuntimeError(
                f"Databricks job definition drift for {variable}: "
                f"expected {expected_name!r}, got {actual_name!r}."
            )
        jobs[variable] = {"job_id": int(job_id), "name": actual_name}
    return {"status": "healthy", "jobs_checked": len(jobs), "jobs": jobs}


def check_ml_release_status(environ: dict[str, str] | None = None) -> dict[str, Any]:
    """Report policy state without enabling or submitting model training."""
    env = os.environ if environ is None else environ
    enabled = str(env.get("EAQI_ML_TRAINING_ENABLED", "")).strip().lower() == "true"
    if not enabled:
        return {"status": "disabled_by_policy", "training_enabled": False}
    from ml_training_preconditions import verify_training_preconditions

    preconditions = verify_training_preconditions(env)
    return {
        "status": "preconditions_present",
        "training_enabled": True,
        "job_id": preconditions["databricks_job_id"],
    }
