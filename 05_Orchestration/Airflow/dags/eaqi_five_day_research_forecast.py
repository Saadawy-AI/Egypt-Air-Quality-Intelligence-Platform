"""Daily five-day EAQI research forecast, orchestrated by Airflow.

The task runs in an isolated Python environment inside the Airflow scheduler
container. It publishes validated research artifacts to the Streamlit bind
mount. This is not a production or health-advisory forecast.
"""

from datetime import timedelta

import pendulum
from airflow import DAG
from airflow.providers.standard.operators.bash import BashOperator

PROJECT_ROOT = "/opt/eaqi-project"
FORECAST_PYTHON = "/home/airflow/.venvs/eaqi-forecast/bin/python"
PUBLISH_SCRIPT = f"{PROJECT_ROOT}/scripts/publish_daily_eaqi_five_day_forecast.py"

with DAG(
    dag_id="eaqi_five_day_research_forecast",
    description=(
        "Daily NOAA GFS-driven five-day PM2.5/PM10 research emulation; "
        "validates and atomically publishes the Streamlit research snapshot."
    ),
    start_date=pendulum.datetime(2026, 1, 1, tz="Africa/Cairo"),
    schedule="30 6 * * *",
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    dagrun_timeout=timedelta(hours=2),
    default_args={
        "owner": "egypt-air-quality",
        "retries": 1,
        "retry_delay": timedelta(minutes=10),
        "execution_timeout": timedelta(minutes=100),
    },
    tags=[
        "eaqi",
        "research-only",
        "noaa-gfs",
        "five-day-forecast",
        "streamlit-publication",
    ],
) as dag:
    publish_research_forecast = BashOperator(
        task_id="fetch_gfs_predict_validate_and_publish",
        bash_command=f'"{FORECAST_PYTHON}" "{PUBLISH_SCRIPT}"',
        cwd=PROJECT_ROOT,
        append_env=True,
        do_xcom_push=False,
        execution_timeout=timedelta(minutes=100),
    )
