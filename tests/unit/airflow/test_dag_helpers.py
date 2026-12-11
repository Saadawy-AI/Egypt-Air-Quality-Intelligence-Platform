"""Contract tests for the rebuilt Airflow orchestration layer."""

import ast
import importlib
import sys
from pathlib import Path

import pytest

DAGS_DIR = Path(__file__).resolve().parents[3] / "05_Orchestration" / "Airflow" / "dags"


def _dag_contracts():
    contracts = {}
    for path in DAGS_DIR.glob("eaqi_*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.With):
                continue
            for item in node.items:
                call = item.context_expr
                if (
                    not isinstance(call, ast.Call)
                    or getattr(call.func, "id", None) != "DAG"
                ):
                    continue
                values = {
                    kw.arg: ast.literal_eval(kw.value)
                    for kw in call.keywords
                    if kw.arg in {"dag_id", "schedule", "catchup", "max_active_runs"}
                }
                contracts[values["dag_id"]] = (path.name, values, tree)
    return contracts


def test_only_expected_orchestration_dags_exist():
    contracts = _dag_contracts()
    assert set(contracts) == {
        "eaqi_local_ingestion",
        "eaqi_databricks_data_pipeline",
        "eaqi_databricks_ml_training",
        "eaqi_platform_health",
        "eaqi_monthly_pm25_analytics",
        "eaqi_cams_eac4_gold_refresh",
        "eaqi_five_day_research_forecast",
    }
    assert "egypt_air_quality_backup" not in contracts


def test_cloud_pipeline_is_hourly_and_serialized():
    contracts = _dag_contracts()
    _, config, tree = contracts["eaqi_databricks_data_pipeline"]
    assert config["schedule"] == "25 * * * *"
    assert config["catchup"] is False
    assert config["max_active_runs"] == 1
    task_ids = {
        kw.value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", None) == "PythonOperator"
        for kw in node.keywords
        if kw.arg == "task_id" and isinstance(kw.value, ast.Constant)
    }
    assert task_ids == {
        "publish_fresh_sources_to_eventhubs",
        "run_bronze_available_now",
        "run_silver_available_now",
        "publish_aqi_gold",
        "export_aqi_snapshot",
    }


def test_five_day_research_forecast_is_daily_serialized_and_inference_only():
    _, config, _ = _dag_contracts()["eaqi_five_day_research_forecast"]
    assert config["schedule"] == "30 6 * * *"
    assert config["catchup"] is False
    assert config["max_active_runs"] == 1
    source = (DAGS_DIR / "eaqi_five_day_research_forecast.py").read_text(
        encoding="utf-8"
    )
    assert "BashOperator" in source
    assert "publish_daily_eaqi_five_day_forecast.py" in source
    assert "run_databricks_job" not in source


def test_databricks_job_client_submits_and_polls(monkeypatch):
    if str(DAGS_DIR) not in sys.path:
        sys.path.insert(0, str(DAGS_DIR))
    client = importlib.import_module("databricks_jobs")
    calls = []
    responses = iter(
        [
            {"run_id": 90210},
            {"state": {"life_cycle_state": "TERMINATED", "result_state": "SUCCESS"}},
        ]
    )

    def fake_request(method, path, payload=None):
        calls.append((method, path, payload))
        return next(responses)

    monkeypatch.setattr(client, "_request", fake_request)
    monkeypatch.setattr(client.time, "sleep", lambda *_: None)
    result = client.run_databricks_job("42", {"batch_date": "2026-12-07"})

    assert result == {"job_id": 42, "run_id": 90210, "result": "SUCCESS"}
    assert calls[0][0:2] == ("POST", "/api/2.1/jobs/run-now")
    assert calls[0][2]["job_id"] == 42
    assert calls[1][1] == "/api/2.1/jobs/runs/get?run_id=90210"


def test_databricks_job_client_rejects_non_numeric_job_id(monkeypatch):
    if str(DAGS_DIR) not in sys.path:
        sys.path.insert(0, str(DAGS_DIR))
    client = importlib.import_module("databricks_jobs")
    with pytest.raises(RuntimeError, match="numeric"):
        client.run_databricks_job("not-a-job")


def test_no_celery_or_backup_executor_in_active_compose():
    compose = (DAGS_DIR.parents[2] / "docker-compose.yml").read_text(
        encoding="utf-8-sig"
    )
    local_compose = (
        DAGS_DIR.parents[2]
        / "docs"
        / "archive"
        / "compose_legacy"
        / "docker-compose.local.yml"
    ).read_text()
    for content in (compose, local_compose):
        assert "CeleryExecutor" not in content
        assert "airflow-worker-" not in content
        assert "airflow-redis:" not in content
    assert "LocalExecutor" in compose
    assert "LocalExecutor" in local_compose
