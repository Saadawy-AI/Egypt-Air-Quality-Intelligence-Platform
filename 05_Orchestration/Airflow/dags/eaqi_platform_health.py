"""Read-only, cross-layer health dashboard for the complete EAQI platform.

Checks report component health independently. Expected environmental conditions
(such as an optional, unconfigured production Event Hubs namespace or stale
published data) are returned as explicit status values so the monitoring DAG
can finish and publish a consolidated health summary.
"""

from datetime import timedelta
import logging
import os

import pendulum
from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator
from airflow.utils.trigger_rule import TriggerRule

logger = logging.getLogger(__name__)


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
    """Check production Event Hubs only when this environment configures it."""
    namespace = os.getenv("EVENTHUBS_NAMESPACE", "").strip()
    if not namespace:
        result = {
            "status": "not_configured",
            "reason": "EVENTHUBS_NAMESPACE is empty; production Event Hubs is not enabled in this environment.",
        }
        logger.info("Production Event Hubs check: %s", result)
        return result

    from airflow.hooks.base import BaseHook
    from platform_health_checks import check_eventhubs_topics

    connection_id = os.getenv(
        "EVENTHUBS_AIRFLOW_CONNECTION_ID", "eaqi_eventhubs_kafka"
    )
    connection = BaseHook.get_connection(connection_id)
    configured_namespace = namespace.lower().removesuffix(
        ".servicebus.windows.net"
    )
    connection_namespace = (
        (connection.host or "")
        .strip()
        .lower()
        .removesuffix(".servicebus.windows.net")
    )
    if connection_namespace != configured_namespace:
        return {
            "status": "configuration_mismatch",
            "configured_namespace": configured_namespace,
            "connection_namespace": connection_namespace or None,
            "reason": "Airflow Event Hubs connection host does not match EVENTHUBS_NAMESPACE.",
        }

    return check_eventhubs_topics(connection=connection)


def _check_databricks_jobs():
    from platform_health_checks import check_databricks_jobs_readiness

    return check_databricks_jobs_readiness()


def _check_aqi_product():
    """Keep stale product state visible without failing the monitoring run."""
    from platform_health_checks import check_aqi_snapshot

    try:
        return check_aqi_snapshot()
    except RuntimeError as exc:
        message = str(exc)
        if "AQI source data is stale or future-dated" not in message:
            raise
        result = {"status": "stale", "reason": message}
        logger.warning("AQI dashboard product is degraded: %s", result)
        return result


def _check_monthly_product():
    from platform_health_checks import check_monthly_snapshot

    return check_monthly_snapshot()


def _check_eac4_product():
    from platform_health_checks import check_cams_eac4_snapshot

    return check_cams_eac4_snapshot()


def _check_ml_policy():
    from platform_health_checks import check_ml_release_status

    return check_ml_release_status()


def _summarize_platform_health(**context):
    """Publish one explicit health result after all independent checks finish."""
    task_ids = (
        "check_airflow_control_plane",
        "check_streamlit_dashboard",
        "check_local_development_kafka",
        "check_production_eventhubs",
        "check_databricks_job_definitions",
        "check_aqi_dashboard_snapshot",
        "check_monthly_pm25_snapshot",
        "check_cams_eac4_snapshot",
        "check_ml_release_policy",
    )
    task_instance = context["ti"]
    results = {}
    for task_id in task_ids:
        value = task_instance.xcom_pull(task_ids=task_id, key="return_value")
        results[task_id] = (
            value
            if isinstance(value, dict)
            else {"status": "missing_result", "reason": "Task failed or returned no health result."}
        )

    neutral_statuses = {"healthy", "not_configured", "disabled_by_policy"}
    degraded = {
        task_id: result
        for task_id, result in results.items()
        if result.get("status") not in neutral_statuses
    }
    overall_status = "degraded" if degraded else "healthy"
    summary = {
        "status": overall_status,
        "checks_total": len(results),
        "checks_degraded": len(degraded),
        "checks": results,
    }
    log_method = logger.warning if degraded else logger.info
    log_method("EAQI platform health summary: %s", summary)
    return summary


with DAG(
    dag_id="eaqi_platform_health",
    description=(
        "Read-only EAQI control-plane checks across Airflow, local Kafka, optional "
        "production Event Hubs, Databricks Jobs, dashboard products and ML policy."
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
        execution_timeout=timedelta(seconds=30),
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
    summarize = PythonOperator(
        task_id="summarize_platform_health",
        python_callable=_summarize_platform_health,
        trigger_rule=TriggerRule.ALL_DONE,
        execution_timeout=timedelta(seconds=30),
    )

    # Independent checks run in parallel so one failed layer does not hide
    # the health state of the other project components.
    [
        check_airflow,
        check_streamlit,
        check_local_kafka,
        check_eventhubs,
        check_databricks,
        check_aqi,
        check_monthly,
        check_eac4,
        check_ml,
    ] >> summarize
