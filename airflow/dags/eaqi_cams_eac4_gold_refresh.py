"""Manual orchestration for the validated CAMS EAC4 reanalysis Gold products."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator

DATABRICKS_JOB_ID = 369511720875245
EXPECTED_TASKS = {
    "publish_hourly_daily_gold": "/Shared/eaqi/notebooks/cams_eac4_pm25_gold_v1",
    "publish_monthly_gold": "/Shared/eaqi/notebooks/cams_eac4_pm25_monthly_gold_v1",
    "verify_monthly_publication": "/Shared/eaqi/notebooks/verify_cams_eac4_pm25_monthly_gold_v1",
    "export_cams_eac4_streamlit_snapshot": "/Shared/eaqi/notebooks/export_cams_eac4_gold_snapshot",
}


def validate_databricks_job(**context) -> dict:
    """Fail closed if the pre-created Databricks job no longer matches this DAG."""
    from databricks_jobs import _request

    detail = _request("GET", f"/api/2.1/jobs/get?job_id={DATABRICKS_JOB_ID}")
    settings = detail.get("settings", {})
    if settings.get("name") != "eaqi-cams-eac4-gold-refresh-v1":
        raise RuntimeError("Databricks Job ID/name mismatch; refusing to submit.")
    if int(settings.get("max_concurrent_runs", 0)) != 1:
        raise RuntimeError("Databricks job must enforce max_concurrent_runs=1.")

    actual = {
        task.get("task_key"): task.get("notebook_task", {}).get("notebook_path")
        for task in settings.get("tasks", [])
    }
    if actual != EXPECTED_TASKS:
        raise RuntimeError(f"Databricks job task definition drift detected: {actual!r}")

    active = _request(
        "GET",
        f"/api/2.1/jobs/runs/list?job_id={DATABRICKS_JOB_ID}&active_only=true&limit=25",
    ).get("runs", [])
    if active:
        active_ids = [run.get("run_id") for run in active]
        raise RuntimeError(
            f"An EAC4 Gold Databricks run is already active: {active_ids}"
        )

    return {
        "status": "preflight_passed",
        "databricks_job_id": DATABRICKS_JOB_ID,
        "task_count": len(actual),
        "active_runs": 0,
    }


def _dag_run_start_ms(context) -> int | None:
    start = getattr(context.get("dag_run"), "start_date", None)
    return None if start is None else int(start.timestamp() * 1000)


def refresh_cams_eac4_gold(**context) -> dict:
    """Run Gold publication, verify it, then atomically publish Streamlit snapshot."""
    from databricks_jobs import _request
    from databricks_retry import submit_or_reuse_run

    token = hashlib.sha256(
        f"{context['dag'].dag_id}:{context['run_id']}:refresh_cams_eac4_gold".encode()
    ).hexdigest()[:32]
    attempt = int(context["ti"].try_number)
    result = submit_or_reuse_run(
        DATABRICKS_JOB_ID,
        token,
        attempt,
        _dag_run_start_ms(context),
    )
    parent_run_id = int(result["run_id"])

    parent = _request("GET", f"/api/2.1/jobs/runs/get?run_id={parent_run_id}")
    if parent.get("state", {}).get("result_state") != "SUCCESS":
        raise RuntimeError(
            f"Databricks Gold job {parent_run_id} did not terminate successfully."
        )

    task_runs = {task.get("task_key"): task for task in parent.get("tasks", [])}
    export_task = task_runs.get("export_cams_eac4_streamlit_snapshot")
    if not export_task:
        raise RuntimeError("Databricks run has no Streamlit snapshot export task.")
    if export_task.get("state", {}).get("result_state") != "SUCCESS":
        raise RuntimeError("CAMS EAC4 Streamlit snapshot export task did not succeed.")

    task_run_id = int(export_task["run_id"])
    output = _request("GET", f"/api/2.1/jobs/runs/get-output?run_id={task_run_id}")
    notebook_output = output.get("notebook_output", {})
    if notebook_output.get("truncated"):
        raise RuntimeError(
            "Databricks snapshot output was truncated; refusing publication."
        )
    raw_snapshot = notebook_output.get("result")
    if not raw_snapshot:
        raise RuntimeError(
            output.get("error", "Databricks export returned no snapshot payload.")
        )

    snapshot = json.loads(raw_snapshot)
    if snapshot.get("validation_status") != "passed":
        raise RuntimeError("Exported CAMS EAC4 snapshot is not validated.")
    if snapshot.get("independent_monthly_verification") != "passed":
        raise RuntimeError("Independent Monthly Gold verification is not passed.")
    expected_counts = {"hourly": 6696, "daily": 837, "monthly": 27}
    actual_counts = {
        "hourly": len(snapshot.get("hourly") or []),
        "daily": len(snapshot.get("daily") or []),
        "monthly": len(snapshot.get("monthly") or []),
    }
    if actual_counts != expected_counts or snapshot.get("counts") != expected_counts:
        raise RuntimeError(
            f"Exported snapshot row counts do not match the qualified data: {actual_counts}"
        )

    snapshot_path = Path(
        os.getenv(
            "EAQI_CAMS_EAC4_SNAPSHOT_PATH",
            "/opt/eaqi-analytics/cams_eac4_snapshot.json",
        )
    )
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = snapshot_path.with_suffix(snapshot_path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    temporary_path.replace(snapshot_path)

    return {
        "status": "success",
        "databricks_job_id": DATABRICKS_JOB_ID,
        "databricks_run_id": parent_run_id,
        "export_task_run_id": task_run_id,
        "snapshot_path": str(snapshot_path),
        "snapshot_bytes": snapshot_path.stat().st_size,
        "snapshot_counts": actual_counts,
        "airflow_attempt": attempt,
    }


with DAG(
    dag_id="eaqi_cams_eac4_gold_refresh",
    description=(
        "Manual CAMS EAC4 reanalysis Gold refresh, independent reconciliation, "
        "and atomic Streamlit snapshot publication."
    ),
    start_date=pendulum.datetime(2026, 1, 1, tz="Africa/Cairo"),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    dagrun_timeout=timedelta(hours=6),
    default_args={
        "owner": "egypt-air-quality",
        "retries": 1,
        "retry_delay": timedelta(minutes=5),
        "execution_timeout": timedelta(hours=5),
    },
    tags=[
        "eaqi",
        "azure",
        "databricks",
        "cams-eac4",
        "gold",
        "reanalysis",
        "manual",
        "streamlit",
    ],
) as dag:
    preflight = PythonOperator(
        task_id="validate_databricks_job_and_no_active_runs",
        python_callable=validate_databricks_job,
        do_xcom_push=False,
        retries=0,
        execution_timeout=timedelta(minutes=3),
    )
    refresh = PythonOperator(
        task_id="refresh_and_verify_cams_eac4_gold",
        python_callable=refresh_cams_eac4_gold,
        do_xcom_push=False,
        retries=1,
        retry_delay=timedelta(minutes=5),
        execution_timeout=timedelta(hours=5),
    )
    preflight >> refresh
