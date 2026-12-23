"""Orchestrate ingestion -> Bronze -> Silver -> AQI Gold -> atomic UI snapshot."""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
from urllib.parse import urlsplit
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pendulum
from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator


def _eventhubs_connection_details(connection) -> tuple[str, str]:
    """Validate the Airflow Event Hubs connection without exposing its SAS key."""
    namespace = (connection.host or "").strip().lower().removesuffix(
        ".servicebus.windows.net"
    )
    sas_connection_string = (connection.password or "").strip()
    if not re.fullmatch(r"[a-z0-9-]{6,50}", namespace):
        raise RuntimeError(
            "The Airflow Event Hubs connection has an invalid namespace host."
        )

    fields = {}
    for item in sas_connection_string.split(";"):
        if "=" in item:
            key, value = item.split("=", 1)
            fields[key.strip().lower()] = value.strip()
    endpoint = fields.get("endpoint", "")
    endpoint_host = urlsplit(endpoint).hostname if endpoint else None
    if (
        not endpoint.startswith("sb://")
        or endpoint_host is None
        or endpoint_host.lower().removesuffix(".servicebus.windows.net") != namespace
        or not fields.get("sharedaccesskeyname")
        or not fields.get("sharedaccesskey")
    ):
        raise RuntimeError(
            "The Airflow Event Hubs SAS connection string is invalid or its "
            "Endpoint does not match the configured connection host."
        )

    configured_namespace = os.getenv("EVENTHUBS_NAMESPACE", "").strip().lower()
    if configured_namespace:
        configured_namespace = configured_namespace.removesuffix(
            ".servicebus.windows.net"
        )
        if configured_namespace != namespace:
            raise RuntimeError(
                "EVENTHUBS_NAMESPACE does not match the Airflow Event Hubs connection host."
            )
    return namespace + ".servicebus.windows.net", sas_connection_string


def _preflight_eventhubs_endpoint(
    host: str,
    connection,
    connector=None,
    admin_client_class=None,
) -> dict:
    """Verify TCP reachability, SASL authentication, and required topics before extraction."""
    connect = connector or socket.create_connection
    try:
        with connect((host, 9093), timeout=8):
            pass
    except OSError as exc:
        raise RuntimeError(
            f"Event Hubs endpoint {host}:9093 is not reachable from the Airflow "
            f"container ({type(exc).__name__}: {exc}). Verify that the namespace "
            "exists, its DNS record is current, and outbound TCP/9093 is allowed. "
            "No source extraction or Databricks job was started."
        ) from exc

    try:
        from platform_health_checks import check_eventhubs_topics

        return check_eventhubs_topics(
            connection=connection,
            admin_client_class=admin_client_class,
        )
    except Exception as exc:
        raise RuntimeError(
            f"Event Hubs Kafka metadata/SASL preflight failed for {host} "
            f"({type(exc).__name__}: {exc}). Verify the live namespace and its "
            "SAS connection string. No source extraction or Databricks job was started."
        ) from exc


def publish_sources_to_eventhubs(**context) -> dict:
    """Run source extraction and publish to the production Kafka-compatible endpoint."""
    from airflow.hooks.base import BaseHook

    connection_id = os.getenv(
        "EVENTHUBS_AIRFLOW_CONNECTION_ID", "eaqi_eventhubs_kafka"
    )
    connection = BaseHook.get_connection(connection_id)
    eventhubs_host, sas_connection_string = _eventhubs_connection_details(
        connection
    )
    _preflight_eventhubs_endpoint(eventhubs_host, connection)
    namespace = eventhubs_host.removesuffix(".servicebus.windows.net")
    os.environ["KAFKA_BROKER_KIND"] = "eventhubs"
    os.environ["EVENTHUBS_NAMESPACE"] = namespace
    os.environ["EVENTHUBS_CONNECTION_STRING"] = sas_connection_string
    os.environ.pop("KAFKA_BOOTSTRAP_SERVERS", None)
    from ingestion.main import run_ingestion

    result = run_ingestion(
        extraction_run_ref=f"{context['dag'].dag_id}:{context['run_id']}"
    )
    if not result:
        raise RuntimeError("Source ingestion returned no result.")
    return {"status": "published_to_eventhubs", "summary": result}


def _dag_run_start_ms(context) -> int | None:
    """Return the DAG run start instant in epoch milliseconds, if known."""
    dag_run = context.get("dag_run")
    start = getattr(dag_run, "start_date", None)
    if start is None:
        return None
    return int(start.timestamp() * 1000)


def _idempotency_token(context) -> str:
    """Stable Databricks idempotency token across Airflow retries of one task."""
    return hashlib.sha256(
        f"{context['dag'].dag_id}:{context['run_id']}:{context['ti'].task_id}".encode()
    ).hexdigest()[:32]


def _submit_or_reuse(job_id: str, token: str, context) -> dict:
    """Run a finite Databricks job at most once per DAG run, even across retries.

    On an Airflow retry, an earlier attempt's Databricks run that succeeded or
    is still active is awaited (databricks_jobs.find_reusable_run) instead of
    submitting a duplicate run (audit EAQI-003/EAQI-014). If none exists, the
    retry submits with a retry-scoped token: Databricks returns the existing
    run for a reused token even when it FAILED, so a stable token alone would
    make every retry re-await the failed run.
    """
    from databricks_retry import submit_or_reuse_run

    return submit_or_reuse_run(
        job_id, token, int(context["ti"].try_number), _dag_run_start_ms(context)
    )


def _run_batch_job(env_name: str, **context):
    """Run a finite Databricks job with retry-safe idempotency."""
    job_id = os.getenv(env_name, "").strip()
    if not job_id:
        raise RuntimeError(
            f"{env_name} is not configured; refusing to start the pipeline."
        )
    token = _idempotency_token(context)
    return _submit_or_reuse(job_id, token, context)


def _run_export_and_publish(
    env_name: str,
    export_task_key: str,
    snapshot_env: str,
    default_snapshot: str,
    product: str,
    **context,
) -> dict:
    """Run export job, validate notebook output and atomically replace the mounted UI snapshot."""
    from databricks_jobs import _request

    job_id = os.getenv(env_name, "").strip()
    if not job_id:
        raise RuntimeError(
            f"{env_name} is not configured; refusing snapshot publication."
        )
    ti = context["ti"]
    attempt = int(ti.try_number)
    token = _idempotency_token(context)
    result = _submit_or_reuse(job_id, token, context)
    run_id = int(result["run_id"])
    parent = _request("GET", f"/api/2.1/jobs/runs/get?run_id={run_id}")
    if parent.get("state", {}).get("result_state") != "SUCCESS":
        raise RuntimeError(f"Databricks export job {run_id} is not successful.")
    tasks = {task.get("task_key"): task for task in parent.get("tasks", [])}
    task = tasks.get(export_task_key)
    if task is None and tasks:
        candidates = [
            value
            for key, value in tasks.items()
            if key and "export" in key.lower() and "snapshot" in key.lower()
        ]
        if len(candidates) == 1:
            task = candidates[0]
    if task is not None:
        if task.get("state", {}).get("result_state") != "SUCCESS":
            raise RuntimeError(f"AQI export task {export_task_key!r} did not succeed.")
        task_run_id = int(task["run_id"])
    else:
        settings = _request("GET", f"/api/2.1/jobs/get?job_id={int(job_id)}").get(
            "settings", {}
        )
        configured = settings.get("tasks", [])
        matches = [
            item for item in configured if item.get("task_key") == export_task_key
        ]
        if len(configured) != 1 or len(matches) != 1:
            raise RuntimeError(
                f"Cannot resolve AQI export task {export_task_key!r}; configured tasks="
                f"{[item.get('task_key') for item in configured]}."
            )
        task_run_id = run_id
    output = _request("GET", f"/api/2.1/jobs/runs/get-output?run_id={task_run_id}")
    notebook_output = output.get("notebook_output", {})
    if notebook_output.get("truncated"):
        raise RuntimeError(
            "Databricks export output was truncated; refusing publication."
        )
    raw = notebook_output.get("result")
    if not raw:
        raise RuntimeError(
            output.get("error", "Databricks export returned no snapshot payload.")
        )
    snapshot = json.loads(raw)
    if snapshot.get("validation_status") != "passed":
        raise RuntimeError(f"{product} snapshot validation_status is not passed.")

    if product == "aqi":
        from platform_health_checks import validate_aqi_snapshot

        # Reject otherwise-valid dashboard exports that lack the full 48-hour horizon.
        validate_aqi_snapshot(snapshot)
        current = snapshot.get("current") or []
        if (
            len(current) != 27
            or len({r.get("governorate_code") for r in current}) != 27
        ):
            raise RuntimeError(
                "AQI snapshot must contain exactly 27 unique governorates."
            )
        if not snapshot.get("series"):
            raise RuntimeError("AQI snapshot has no hourly series.")
        retrieval = snapshot.get("earliest_retrieval_cairo") or snapshot.get(
            "latest_retrieval_cairo"
        )
        if not retrieval:
            raise RuntimeError(
                "AQI snapshot lacks source retrieval freshness evidence."
            )
        retrieval_dt = datetime.fromisoformat(str(retrieval).replace("Z", "+00:00"))
        zone = ZoneInfo(snapshot.get("reporting_timezone", "Africa/Cairo"))
        if retrieval_dt.tzinfo is None:
            retrieval_dt = retrieval_dt.replace(tzinfo=zone)
        now = datetime.now(zone)
        age = (now - retrieval_dt).total_seconds() / 60
        limit = float(snapshot.get("source_freshness_threshold_minutes") or 180)
        if age < -5 or age > limit:
            raise RuntimeError(
                f"AQI source retrieval is stale/future at export ({age:.1f} min; limit {limit:.0f})."
            )
        snapshot["source_retrieval_age_minutes_at_export"] = round(age, 2)
        snapshot["source_freshness_checked_at_cairo"] = now.isoformat()
    else:
        ranking = snapshot.get("ranking") or []
        if (
            len(ranking) != 27
            or len({r.get("governorate_code") for r in ranking}) != 27
        ):
            raise RuntimeError(
                "Monthly ranking must contain exactly 27 unique governorates."
            )
        if snapshot.get("counts", {}).get("fact_rows") != 324:
            raise RuntimeError("Monthly Gold fact row count must equal 324.")

    target = Path(os.getenv(snapshot_env, default_snapshot))
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + f".{run_id}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            json.dump(snapshot, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return {
        "status": "published",
        "product": product,
        "databricks_job_id": int(job_id),
        "databricks_run_id": run_id,
        "export_task_run_id": task_run_id,
        "snapshot_path": str(target),
        "snapshot_bytes": target.stat().st_size,
        "validation_status": snapshot["validation_status"],
        "airflow_attempt": attempt,
        "reused_run": result.get("reused_run"),
    }


with DAG(
    dag_id="eaqi_databricks_data_pipeline",
    description="Publish fresh source data to Event Hubs, process Bronze/Silver/AQI Gold, and atomically refresh the dashboard snapshot.",
    start_date=pendulum.datetime(2026, 1, 1, tz="Africa/Cairo"),
    schedule="25 * * * *",
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=8),
    default_args={
        "owner": "egypt-air-quality",
        "retries": 1,
        "retry_delay": timedelta(minutes=10),
        "execution_timeout": timedelta(hours=4),
    },
    tags=[
        "eaqi",
        "azure",
        "databricks",
        "ingestion",
        "bronze",
        "silver",
        "gold",
        "snapshot",
    ],
) as dag:
    ingest = PythonOperator(
        task_id="publish_fresh_sources_to_eventhubs",
        python_callable=publish_sources_to_eventhubs,
        do_xcom_push=False,
        retries=0,
    )
    bronze = PythonOperator(
        task_id="run_bronze_available_now",
        python_callable=_run_batch_job,
        op_kwargs={"env_name": "DATABRICKS_BRONZE_JOB_ID"},
    )
    silver = PythonOperator(
        task_id="run_silver_available_now",
        python_callable=_run_batch_job,
        op_kwargs={"env_name": "DATABRICKS_SILVER_JOB_ID"},
    )
    aqi_gold = PythonOperator(
        task_id="publish_aqi_gold",
        python_callable=_run_batch_job,
        op_kwargs={"env_name": "DATABRICKS_AQI_GOLD_JOB_ID"},
    )
    export_snapshot = PythonOperator(
        task_id="export_aqi_snapshot",
        python_callable=_run_export_and_publish,
        op_kwargs={
            "env_name": "DATABRICKS_AQI_EXPORT_JOB_ID",
            "export_task_key": os.getenv(
                "DATABRICKS_AQI_EXPORT_TASK_KEY", "export_aqi_snapshot"
            ),
            "snapshot_env": "EAQI_AQI_SNAPSHOT_PATH",
            "default_snapshot": "/opt/eaqi-analytics/aqi_snapshot.json",
            "product": "aqi",
        },
    )
    ingest >> bronze >> silver >> aqi_gold >> export_snapshot
