"""Manual, approval-gated ML training orchestration on Azure Databricks.

Audit finding EAQI-005 (2026-12-09): this DAG previously ran weekly with no
approval check. It is now manual-only (schedule=None) and every run must pass
fail-closed preconditions before any Databricks job is submitted. The
preconditions are presence checks; 07_Machine_Learning/Training/training_gate.py remains the
authoritative approval decision inside the training job.
"""

import hashlib
from datetime import timedelta

import pendulum
from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator


def check_training_preconditions(**context):
    from ml_training_preconditions import verify_training_preconditions

    return verify_training_preconditions()


def submit_ml_training(**context):
    from databricks_jobs import run_databricks_job
    from ml_training_preconditions import verify_training_preconditions

    # Re-check immediately before submission so a changed environment cannot
    # bypass the preflight result.
    preconditions = verify_training_preconditions()
    job_id = str(preconditions["databricks_job_id"])
    task_id = context["ti"].task_id
    token = hashlib.sha256(
        f"{context['dag'].dag_id}:{context['run_id']}:{task_id}".encode()
    ).hexdigest()[:32]
    return run_databricks_job(
        job_id,
        {
            "airflow_dag_id": context["dag"].dag_id,
            "airflow_run_id": context["run_id"],
            "training_mode": "candidate",
        },
        idempotency_token=token,
    )


with DAG(
    dag_id="eaqi_databricks_ml_training",
    description=(
        "Manual, approval-gated candidate model training and evaluation on Azure "
        "Databricks. Never scheduled."
    ),
    start_date=pendulum.datetime(2026, 1, 1, tz="Africa/Cairo"),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=12),
    default_args={
        "owner": "egypt-air-quality",
        "retries": 0,
        "execution_timeout": timedelta(hours=10),
    },
    tags=["eaqi", "azure", "databricks", "ml", "manual", "approval-gated"],
) as dag:
    preflight = PythonOperator(
        task_id="verify_training_preconditions",
        python_callable=check_training_preconditions,
        execution_timeout=timedelta(minutes=2),
    )
    train_evaluate = PythonOperator(
        task_id="submit_ml_candidate_training_job",
        python_callable=submit_ml_training,
    )
    preflight >> train_evaluate
