"""Architecture contract tests for the Airflow 3 LocalExecutor control plane."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
MAIN = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8-sig"))
LOCAL = yaml.safe_load(
    (
        ROOT / "docs" / "archive" / "compose_legacy" / "docker-compose.local.yml"
    ).read_text(encoding="utf-8")
)


def test_both_compose_profiles_use_local_executor_without_celery():
    for compose in (MAIN, LOCAL):
        common = compose["x-airflow-common"]
        assert common["environment"]["AIRFLOW__CORE__EXECUTOR"] == "LocalExecutor"
        assert (
            common["environment"]["AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION"]
            == "true"
        )
        services = compose["services"]
        assert not any(name.startswith("airflow-worker-") for name in services)
        assert "airflow-redis" not in services
        assert "airflow-scheduler" in services
        assert (
            services["airflow-scheduler"]["environment"]["AIRFLOW__CORE__EXECUTOR"]
            == "LocalExecutor"
        )
        assert "airflow-dag-processor" in services
        assert "airflow-api-server" in services


def test_airflow_uses_a_dedicated_metadata_database_only():
    services = MAIN["services"]
    assert "airflow-meta-private" in services["airflow-meta-postgres"]["networks"]
    assert "postgres-private" not in services["airflow-meta-postgres"]["networks"]
    assert "olap-private" not in services["airflow-meta-postgres"]["networks"]
    for name in (
        "airflow-api-server",
        "airflow-scheduler",
        "airflow-dag-processor",
        "airflow-triggerer",
    ):
        attached = set(services[name].get("networks", {}))
        assert "postgres-private" not in attached
        assert "olap-private" not in attached


def test_local_scheduler_can_reach_kafka_but_not_business_databases():
    scheduler = LOCAL["services"]["airflow-scheduler"]
    assert set(scheduler["networks"]) == {"airflow-control", "app-messaging"}
    assert scheduler["environment"]["KAFKA_BOOTSTRAP_SERVERS"] == "kafka:29092"
    assert "PGDATABASE" not in scheduler["environment"]
    assert "OLAP_PGDATABASE" not in scheduler["environment"]


def test_airflow_dags_orchestrate_ingestion_databricks_health_and_research_forecast():
    dags = ROOT / "05_Orchestration" / "Airflow" / "dags"
    names = {path.name for path in dags.glob("eaqi_*.py")}
    assert names == {
        "eaqi_local_ingestion.py",
        "eaqi_databricks_data_pipeline.py",
        "eaqi_platform_health.py",
        "eaqi_monthly_pm25_analytics.py",
        "eaqi_cams_eac4_gold_refresh.py",
        "eaqi_five_day_research_forecast.py",
    }
    source = "\n".join(
        path.read_text(encoding="utf-8") for path in dags.glob("eaqi_*.py")
    )
    assert "from ingestion.main import run_ingestion" in source
    assert "_submit_or_reuse" in source
    assert "submit_or_reuse_run" in source
    assert "pyspark" not in source.lower()
    assert "spark-submit" not in source.lower()
    assert "OLAP_PG" not in source
    assert "PGDATABASE" not in source


def test_databricks_client_uses_workspace_jobs_api_and_identity_credentials():
    source = (
        ROOT / "05_Orchestration" / "Airflow" / "dags" / "databricks_jobs.py"
    ).read_text(encoding="utf-8")
    assert "DefaultAzureCredential" in source
    assert "/api/2.1/jobs/run-now" in source
    assert "/api/2.1/jobs/runs/get" in source
    assert "management.azure.com" not in source


def test_no_backup_dag_or_celery_stack_remains_active():
    assert not (
        ROOT / "05_Orchestration" / "Airflow" / "dags" / "egypt_air_quality_backup.py"
    ).exists()
    assert not (ROOT / "docker-compose.airflow-celery-staged.yml").exists()
    compose_text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8-sig")
    assert "CeleryExecutor" not in compose_text
    assert "airflow-worker-" not in compose_text
    assert "airflow-redis:" not in compose_text
