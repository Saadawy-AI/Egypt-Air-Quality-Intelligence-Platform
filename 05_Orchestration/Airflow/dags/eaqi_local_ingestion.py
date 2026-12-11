"""Local development ingestion orchestration: external sources -> local Kafka."""

from datetime import timedelta

import pendulum
from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator


def publish_sources_to_kafka(**context) -> dict:
    # Airflow run_id is stable across task retries. Use it as the durable
    # extraction-run reference so endpoint batch refs are reused on retry.
    from ingestion.main import run_ingestion

    extraction_run_ref = f"{context['dag'].dag_id}:{context['run_id']}"
    result = run_ingestion(extraction_run_ref=extraction_run_ref)
    if not result:
        raise RuntimeError("Ingestion returned no result.")
    return {"status": "published", "summary": result}


with DAG(
    dag_id="eaqi_local_ingestion",
    description="Collect source data and publish it to the local Kafka development broker.",
    start_date=pendulum.datetime(2026, 1, 1, tz="Africa/Cairo"),
    schedule="0 * * * *",
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=30),
    default_args={
        "owner": "egypt-air-quality",
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "execution_timeout": timedelta(minutes=25),
    },
    tags=["eaqi", "local", "ingestion"],
) as dag:
    publish = PythonOperator(
        task_id="publish_source_data_to_kafka",
        python_callable=publish_sources_to_kafka,
        do_xcom_push=False,
    )
