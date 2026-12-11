"""Regression tests for the 2026-12-10 audit remediation (EAQI-005/014/031)."""

import ast
import hashlib
import importlib
import itertools
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

DAGS_DIR = Path(__file__).resolve().parents[3] / "05_Orchestration" / "Airflow" / "dags"


def _import(name):
    if str(DAGS_DIR) not in sys.path:
        sys.path.insert(0, str(DAGS_DIR))
    module = importlib.import_module(name)
    return importlib.reload(module)


@pytest.fixture()
def jobs(monkeypatch):
    module = _import("databricks_jobs")
    monkeypatch.setenv(
        "DATABRICKS_WORKSPACE_URL", "https://adb-example.azuredatabricks.net"
    )
    monkeypatch.setenv("DATABRICKS_JOBS_POLL_SECONDS", "5")
    monkeypatch.setenv("DATABRICKS_JOBS_TIMEOUT_SECONDS", "120")
    monkeypatch.setattr(module.time, "sleep", lambda *_: None)
    return module


def _expired_clock(monkeypatch, jobs):
    """Replace only the module's time reference with a clock that always runs out."""
    ticks = itertools.count(0.0, 1000.0)
    monkeypatch.setattr(
        jobs,
        "time",
        SimpleNamespace(monotonic=lambda: next(ticks), sleep=lambda *_: None),
    )


def test_find_reusable_run_prefers_active_or_successful_runs(jobs, monkeypatch):
    calls = []

    def fake_request(method, path, payload=None):
        calls.append((method, path))
        return {
            "runs": [
                {
                    "run_id": 3,
                    "state": {
                        "life_cycle_state": "TERMINATED",
                        "result_state": "FAILED",
                    },
                },
                {
                    "run_id": 2,
                    "state": {
                        "life_cycle_state": "TERMINATED",
                        "result_state": "SUCCESS",
                    },
                },
            ]
        }

    monkeypatch.setattr(jobs, "_request", fake_request)
    found = jobs.find_reusable_run("1002054200749385", 1_700_000_000_000)
    assert found == {"run_id": 2, "reuse_reason": "succeeded"}
    assert calls[0][0] == "GET"
    assert "job_id=1002054200749385" in calls[0][1]
    assert "start_time_from=1700000000000" in calls[0][1]


def test_find_reusable_run_returns_active_run(jobs, monkeypatch):
    monkeypatch.setattr(
        jobs,
        "_request",
        lambda *a, **k: {
            "runs": [{"run_id": 9, "state": {"life_cycle_state": "RUNNING"}}]
        },
    )
    assert jobs.find_reusable_run(1, 0) == {
        "run_id": 9,
        "reuse_reason": "active:RUNNING",
    }


def test_find_reusable_run_never_reuses_failed_or_cancelling_runs(jobs, monkeypatch):
    monkeypatch.setattr(
        jobs,
        "_request",
        lambda *a, **k: {
            "runs": [
                {"run_id": 5, "state": {"life_cycle_state": "TERMINATING"}},
                {"run_id": 4, "state": {"life_cycle_state": "INTERNAL_ERROR"}},
                {
                    "run_id": 3,
                    "state": {
                        "life_cycle_state": "TERMINATED",
                        "result_state": "CANCELED",
                    },
                },
            ]
        },
    )
    assert jobs.find_reusable_run(1, 0) is None


def test_find_reusable_run_handles_no_runs(jobs, monkeypatch):
    monkeypatch.setattr(jobs, "_request", lambda *a, **k: {})
    assert jobs.find_reusable_run(1, 0) is None


def test_wait_for_run_cancels_on_timeout(jobs, monkeypatch):
    calls = []
    _expired_clock(monkeypatch, jobs)

    def fake_request(method, path, payload=None):
        calls.append((method, path, payload))
        return {}

    monkeypatch.setattr(jobs, "_request", fake_request)
    with pytest.raises(TimeoutError, match="cancellation requested"):
        jobs.wait_for_run(1, 77)
    assert calls == [("POST", "/api/2.1/jobs/runs/cancel", {"run_id": 77})]


def test_cancel_failure_never_masks_timeout(jobs, monkeypatch):
    _expired_clock(monkeypatch, jobs)

    def failing_request(*args, **kwargs):
        raise RuntimeError("HTTP 500")

    monkeypatch.setattr(jobs, "_request", failing_request)
    with pytest.raises(TimeoutError, match="could not be requested"):
        jobs.wait_for_run(1, 78)


@pytest.fixture()
def preconditions():
    return _import("ml_training_preconditions")


def _ready_env(tmp_path):
    gate = tmp_path / "training_gate.py"
    gate.write_text("# gate placeholder for test\n", encoding="utf-8")
    approval = tmp_path / "training_release_approval.json"
    approval.write_text(json.dumps({"scope": "test-fixture"}), encoding="utf-8")
    return {
        "EAQI_ML_TRAINING_ENABLED": "true",
        "DATABRICKS_ML_JOB_ID": "123",
        "EAQI_TRAINING_GATE_PATH": str(gate),
        "EAQI_TRAINING_APPROVAL_PATH": str(approval),
    }


def test_training_is_refused_by_default(preconditions):
    with pytest.raises(RuntimeError, match="disabled"):
        preconditions.verify_training_preconditions({})


@pytest.mark.parametrize(
    "override, message",
    [
        ({"DATABRICKS_ML_JOB_ID": ""}, "DATABRICKS_ML_JOB_ID"),
        (
            {"EAQI_TRAINING_GATE_PATH": "/nonexistent/training_gate.py"},
            "gate is not deployed",
        ),
        (
            {"EAQI_TRAINING_APPROVAL_PATH": "/nonexistent/approval.json"},
            "approval is missing",
        ),
    ],
)
def test_each_missing_precondition_fails_closed(
    preconditions, tmp_path, override, message
):
    env = {**_ready_env(tmp_path), **override}
    with pytest.raises(RuntimeError, match=message):
        preconditions.verify_training_preconditions(env)


def test_invalid_or_empty_approval_fails_closed(preconditions, tmp_path):
    env = _ready_env(tmp_path)
    Path(env["EAQI_TRAINING_APPROVAL_PATH"]).write_text("not json", encoding="utf-8")
    with pytest.raises(RuntimeError, match="not valid JSON"):
        preconditions.verify_training_preconditions(env)
    Path(env["EAQI_TRAINING_APPROVAL_PATH"]).write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="non-empty"):
        preconditions.verify_training_preconditions(env)


def test_all_preconditions_present_only_reports_presence(preconditions, tmp_path):
    result = preconditions.verify_training_preconditions(_ready_env(tmp_path))
    assert result["status"] == "preconditions_present"
    assert result["databricks_job_id"] == 123
    assert "training_gate.py" in result["authoritative_decision"]


def test_ml_dag_is_manual_and_preflight_gated():
    source = (DAGS_DIR / "eaqi_databricks_ml.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    dag_call = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "DAG"
    )
    schedule = next(kw for kw in dag_call.keywords if kw.arg == "schedule")
    assert ast.literal_eval(schedule.value) is None
    assert "verify_training_preconditions" in source
    assert "preflight >> train_evaluate" in source


def test_pipeline_retries_reuse_runs_instead_of_resubmitting():
    source = (DAGS_DIR / "eaqi_databricks_data_pipeline.py").read_text(encoding="utf-8")
    assert "find_reusable_run" in source
    assert "_submit_or_reuse(job_id, token, context)" in source


def test_databricks_idempotency_token_is_stable_across_retries():
    source = (DAGS_DIR / "eaqi_databricks_data_pipeline.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_idempotency_token"
    )
    namespace = {"hashlib": hashlib}
    isolated = ast.Module(body=[function], type_ignores=[])
    exec(compile(isolated, "<idempotency-token-test>", "exec"), namespace)
    token = namespace["_idempotency_token"]

    first = {
        "dag": SimpleNamespace(dag_id="eaqi_databricks_data_pipeline"),
        "run_id": "scheduled__2026-12-10T00:00:00+00:00",
        "ti": SimpleNamespace(task_id="run_bronze_available_now", try_number=1),
    }
    retry = {
        **first,
        "ti": SimpleNamespace(task_id="run_bronze_available_now", try_number=2),
    }
    assert token(first) == token(retry)
    assert token(first) != token(
        {
            **first,
            "ti": SimpleNamespace(task_id="run_silver_available_now", try_number=1),
        }
    )
