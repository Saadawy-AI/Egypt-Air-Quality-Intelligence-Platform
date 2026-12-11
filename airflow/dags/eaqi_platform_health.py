"""Read-only, cross-layer health dashboard for the complete EAQI platform.

This DAG checks orchestration, local development Kafka, production Event Hubs,
Databricks Job definitions, published dashboard products, and the ML release
policy. It never submits Databricks Jobs or starts compute.
"""

from datetime import timedelta

import pendulum
from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator


def _check_airflow():
    from platform_health_checks import check_airflow_control_plane

    return check_airflow_control_plane()


def _check_streamlit():
    from platform_health_checks import check_streamlit_dashboard

    return check_streamlit_dashboard()


def _check_local_kafka():
    from platform_health_checks import check_local_kafka_topics

    return check_local_kafka_topics()


def _check_eventhubs():
    from platform_health_checks import check_eventhubs_topics

    return check_eventhubs_topics()


def _check_databricks_jobs():
    from platform_health_checks import check_databricks_jobs_readiness

    return check_databricks_jobs_readiness()


def _check_aqi_product():
    from platform_health_checks import check_aqi_snapshot

    return check_aqi_snapshot()


def _check_monthly_product():
    from platform_health_checks import check_monthly_snapshot

    return check_monthly_snapshot()


def _check_eac4_product():
    from platform_health_checks import check_cams_eac4_snapshot

    return check_cams_eac4_snapshot()


def _check_ml_policy():
    from platform_health_checks import check_ml_release_status

    return check_ml_release_status()


with DAG(
    dag_id="eaqi_platform_health",
    description=(
        "Read-only EAQI control-plane checks across Airflow, Kafka/Event Hubs, "
        "Databricks Jobs, dashboard products and ML release policy."
    ),
    start_date=pendulum.datetime(2026, 1, 1, tz="Africa/Cairo"),
    schedule="*/15 * * * *",
    catchup=False,
    max_active_runs=1,
    max_active_tasks=4,
    dagrun_timeout=timedelta(minutes=12),
    default_args={
        "owner": "egypt-air-quality",
        "retries": 0,
        "execution_timeout": timedelta(minutes=3),
    },
    tags=[
        "eaqi",
        "platform-health",
        "control-plane",
        "read-only",
        "airflow",
        "eventhubs",
        "databricks",
        "streamlit-products",
    ],
) as dag:
    check_airflow = PythonOperator(
        task_id="check_airflow_control_plane",
        python_callable=_check_airflow,
        execution_timeout=timedelta(seconds=30),
    )
    check_streamlit = PythonOperator(
        task_id="check_streamlit_dashboard",
        python_callable=_check_streamlit,
        execution_timeout=timedelta(seconds=30),
    )
    check_local_kafka = PythonOperator(
        task_id="check_local_development_kafka",
        python_callable=_check_local_kafka,
        execution_timeout=timedelta(seconds=45),
    )
    check_eventhubs = PythonOperator(
        task_id="check_production_eventhubs",
        python_callable=_check_eventhubs,
        execution_timeout=timedelta(seconds=60),
    )
    check_databricks = PythonOperator(
        task_id="check_databricks_job_definitions",
        python_callable=_check_databricks_jobs,
        execution_timeout=timedelta(minutes=2),
    )
    check_aqi = PythonOperator(
        task_id="check_aqi_dashboard_snapshot",
        python_callable=_check_aqi_product,
        execution_timeout=timedelta(seconds=30),
    )
    check_monthly = PythonOperator(
        task_id="check_monthly_pm25_snapshot",
        python_callable=_check_monthly_product,
        execution_timeout=timedelta(seconds=30),
    )
    check_eac4 = PythonOperator(
        task_id="check_cams_eac4_snapshot",
        python_callable=_check_eac4_product,
        execution_timeout=timedelta(seconds=30),
    )
    check_ml = PythonOperator(
        task_id="check_ml_release_policy",
        python_callable=_check_ml_policy,
        execution_timeout=timedelta(seconds=30),
    )

    # Independent checks run in parallel so one failed layer does not hide
    # the health state of the other project components.
