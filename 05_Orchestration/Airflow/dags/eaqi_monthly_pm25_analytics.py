"""Orchestrate CAMS monthly Silver/Gold and atomically publish its dashboard snapshot."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator


def _dag_run_start_ms(context) -> int | None:
    start = getattr(context.get("dag_run"), "start_date", None)
    return None if start is None else int(start.timestamp() * 1000)


def _idempotency_token(context) -> str:
    """Stable per DAG run and task; retries get a retry-scoped token in databricks_retry."""
    return hashlib.sha256(
        f"{context['dag'].dag_id}:{context['run_id']}:{context['ti'].task_id}".encode()
    ).hexdigest()[:32]


def _submit(job_id: str, context) -> dict:
    # Retry-safe: await an active/successful run of this DAG run instead of
    # submitting a duplicate (audit EAQI-014); re-run only real failures.
    from databricks_retry import submit_or_reuse_run

    return submit_or_reuse_run(
        job_id,
        _idempotency_token(context),
        int(context["ti"].try_number),
        _dag_run_start_ms(context),
    )


def _run_batch_job(env_name: str, **context):
    job_id = os.getenv(env_name, "").strip()
    if not job_id:
        raise RuntimeError(
            f"{env_name} is not configured; refusing to start analytics."
        )
    return _submit(job_id, context)


def _export_and_publish_monthly_snapshot(**context) -> dict:
    """Retrieve the successful export task output and atomically publish validated JSON."""
    from databricks_jobs import _request

    env_name = "DATABRICKS_MONTHLY_ANALYTICS_EXPORT_JOB_ID"
    job_id = os.getenv(env_name, "").strip()
    if not job_id:
        raise RuntimeError(f"{env_name} is not configured.")
    result = _submit(job_id, context)
    run_id = int(result["run_id"])
    parent = _request("GET", f"/api/2.1/jobs/runs/get?run_id={run_id}")
    if parent.get("state", {}).get("result_state") != "SUCCESS":
        raise RuntimeError(f"Monthly export job {run_id} is not successful.")
    export_task_key = os.getenv(
        "DATABRICKS_MONTHLY_EXPORT_TASK_KEY", "export_ranking_snapshot"
    )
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
            raise RuntimeError(
                f"Monthly export task {export_task_key!r} did not succeed."
            )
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
                f"Cannot resolve monthly export task {export_task_key!r}; configured tasks="
                f"{[item.get('task_key') for item in configured]}."
            )
        task_run_id = run_id
    output = _request("GET", f"/api/2.1/jobs/runs/get-output?run_id={task_run_id}")
    notebook_output = output.get("notebook_output", {})
    if notebook_output.get("truncated"):
        raise RuntimeError("Monthly snapshot output was truncated.")
    raw = notebook_output.get("result")
    if not raw:
        raise RuntimeError(output.get("error", "Monthly export returned no snapshot."))
    snapshot = json.loads(raw)
    ranking = snapshot.get("ranking") or []
    if snapshot.get("validation_status") != "passed":
        raise RuntimeError("Monthly Gold snapshot validation did not pass.")
    if (
        len(ranking) != 27
        or len({row.get("governorate_code") for row in ranking}) != 27
    ):
        raise RuntimeError("Monthly snapshot must contain 27 unique governorates.")
    if snapshot.get("counts", {}).get("fact_rows") != 324:
        raise RuntimeError("Monthly Gold fact row count must equal 324.")

    target = Path(
        os.getenv(
            "EAQI_ANALYTICS_SNAPSHOT_PATH", "/opt/eaqi-analytics/ranking_snapshot.json"
        )
    )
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
        "databricks_run_id": run_id,
        "export_task_run_id": task_run_id,
        "snapshot_path": str(target),
        "snapshot_bytes": target.stat().st_size,
        "governorates": len(ranking),
        "fact_rows": snapshot["counts"]["fact_rows"],
        "reused_run": result.get("reused_run"),
    }


with DAG(
    dag_id="eaqi_monthly_pm25_analytics",
    description="Build CAMS monthly Silver and governorate Star Schema Gold, then atomically refresh the validated ranking snapshot.",
    start_date=pendulum.datetime(2026, 1, 1, tz="Africa/Cairo"),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=8),
    default_args={
        "owner": "egypt-air-quality",
        "retries": 1,
        "retry_delay": timedelta(minutes=5),
        "execution_timeout": timedelta(hours=4),
    },
    tags=[
        "eaqi",
        "azure",
        "databricks",
        "cams",
        "pm25",
        "monthly-analytics",
        "snapshot",
    ],
) as dag:
    cams_silver = PythonOperator(
        task_id="publish_cams_monthly_silver",
        python_callable=_run_batch_job,
        op_kwargs={"env_name": "DATABRICKS_CAMS_ANALYTICS_SILVER_JOB_ID"},
    )
    monthly_gold = PythonOperator(
        task_id="publish_governorate_monthly_gold",
        python_callable=_run_batch_job,
        op_kwargs={"env_name": "DATABRICKS_MONTHLY_ANALYTICS_GOLD_JOB_ID"},
    )
    ranking_snapshot = PythonOperator(
        task_id="export_governorate_ranking_snapshot",
        python_callable=_export_and_publish_monthly_snapshot,
    )
    cams_silver >> monthly_gold >> ranking_snapshot
