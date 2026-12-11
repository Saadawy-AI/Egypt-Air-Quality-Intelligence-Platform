"""Unit tests for the Airflow -> Azure Databricks Jobs API contract."""

import importlib
import sys
from pathlib import Path

import pytest

DAGS_DIR = Path(__file__).resolve().parents[3] / "05_Orchestration" / "Airflow" / "dags"


@pytest.fixture()
def jobs(monkeypatch):
    if str(DAGS_DIR) not in sys.path:
        sys.path.insert(0, str(DAGS_DIR))
    module = importlib.import_module("databricks_jobs")
    importlib.reload(module)
    monkeypatch.setenv(
        "DATABRICKS_WORKSPACE_URL", "https://adb-example.azuredatabricks.net"
    )
    monkeypatch.setenv("DATABRICKS_JOBS_POLL_SECONDS", "5")
    monkeypatch.setenv("DATABRICKS_JOBS_TIMEOUT_SECONDS", "120")
    monkeypatch.setattr(module.time, "sleep", lambda *_: None)
    return module


def test_workspace_url_must_be_https(jobs, monkeypatch):
    monkeypatch.setenv("DATABRICKS_WORKSPACE_URL", "http://not-secure")
    with pytest.raises(RuntimeError, match="https workspace URL"):
        jobs._workspace_url()


def test_submit_then_poll_until_success(jobs, monkeypatch):
    calls = []
    responses = iter(
        [
            {"run_id": 42},
            {"state": {"life_cycle_state": "TERMINATED", "result_state": "SUCCESS"}},
        ]
    )

    def fake_request(method, path, payload=None):
        calls.append((method, path, payload))
        return next(responses)

    monkeypatch.setattr(jobs, "_request", fake_request)
    summary = jobs.run_databricks_job(
        987654, {"batch_date": "2026-12-07"}, idempotency_token="airflow-run-token"
    )
    assert summary == {"job_id": 987654, "run_id": 42, "result": "SUCCESS"}
    assert calls[0] == (
        "POST",
        "/api/2.1/jobs/run-now",
        {
            "job_id": 987654,
            "job_parameters": {"batch_date": "2026-12-07"},
            "idempotency_token": "airflow-run-token",
        },
    )
    assert calls[1][1] == "/api/2.1/jobs/runs/get?run_id=42"


def test_failed_run_raises(jobs, monkeypatch):
    responses = iter(
        [
            {"run_id": 7},
            {"state": {"life_cycle_state": "TERMINATED", "result_state": "FAILED"}},
        ]
    )
    monkeypatch.setattr(jobs, "_request", lambda *a, **k: next(responses))
    with pytest.raises(RuntimeError, match="failed"):
        jobs.run_databricks_job(123)


def test_non_numeric_job_id_is_rejected(jobs):
    with pytest.raises(RuntimeError, match="numeric"):
        jobs.run_databricks_job("eaqi-bronze-ingestion")


def test_running_state_is_polled_before_terminal(jobs, monkeypatch):
    responses = iter(
        [
            {"run_id": 9},
            {"state": {"life_cycle_state": "RUNNING"}},
            {"state": {"life_cycle_state": "TERMINATED", "result_state": "SUCCESS"}},
        ]
    )
    monkeypatch.setattr(jobs, "_request", lambda *a, **k: next(responses))
    assert jobs.run_databricks_job(555)["run_id"] == 9


def test_start_streaming_job_returns_when_task_is_running(jobs, monkeypatch):
    calls = []
    responses = iter(
        [
            {"run_id": 42},
            {
                "state": {"life_cycle_state": "RUNNING"},
                "tasks": [{"state": {"life_cycle_state": "RUNNING"}}],
            },
        ]
    )

    def fake_request(method, path, payload=None):
        calls.append((method, path, payload))
        return next(responses)

    monkeypatch.setattr(jobs, "_request", fake_request)
    summary = jobs.start_databricks_job(
        987654, {"airflow_run_id": "manual__test"}, idempotency_token="stream-token"
    )
    assert summary == {
        "job_id": 987654,
        "run_id": 42,
        "state": "RUNNING",
        "task_states": ["RUNNING"],
    }
    assert len(calls) == 2
    assert calls[0][2]["idempotency_token"] == "stream-token"


def test_start_streaming_job_waits_for_cluster_start(jobs, monkeypatch):
    responses = iter(
        [
            {"run_id": 17},
            {
                "state": {"life_cycle_state": "RUNNING"},
                "tasks": [{"state": {"life_cycle_state": "PENDING"}}],
            },
            {
                "state": {"life_cycle_state": "RUNNING"},
                "tasks": [{"state": {"life_cycle_state": "RUNNING"}}],
            },
        ]
    )
    monkeypatch.setattr(jobs, "_request", lambda *a, **k: next(responses))
    assert jobs.start_databricks_job(555)["run_id"] == 17


def test_start_streaming_job_fails_if_cluster_terminates_before_start(
    jobs, monkeypatch
):
    responses = iter(
        [
            {"run_id": 18},
            {
                "state": {
                    "life_cycle_state": "TERMINATED",
                    "result_state": "FAILED",
                    "state_message": "Cluster failed to launch",
                },
                "tasks": [{"state": {"life_cycle_state": "INTERNAL_ERROR"}}],
            },
        ]
    )
    monkeypatch.setattr(jobs, "_request", lambda *a, **k: next(responses))
    with pytest.raises(RuntimeError, match="terminated before startup"):
        jobs.start_databricks_job(555)
