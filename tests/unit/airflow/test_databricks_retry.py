"""Retry-safe Databricks submission (follow-up to audit EAQI-014)."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

DAGS_DIR = Path(__file__).resolve().parents[3] / "05_Orchestration" / "Airflow" / "dags"
if str(DAGS_DIR) not in sys.path:
    sys.path.insert(0, str(DAGS_DIR))
retry = importlib.import_module("databricks_retry")


def _fake_jobs(reusable=None):
    calls = []
    return calls, SimpleNamespace(
        find_reusable_run=lambda job_id, ms: (
            calls.append(("find", job_id, ms)) or reusable
        ),
        wait_for_run=lambda job_id, run_id: (
            calls.append(("wait", run_id)) or {"run_id": run_id}
        ),
        run_databricks_job=lambda job_id, params, idempotency_token: (
            calls.append(("submit", idempotency_token)) or {"run_id": 99}
        ),
    )


def test_first_attempt_submits_with_base_token_without_lookup():
    calls, jobs = _fake_jobs()
    retry.submit_or_reuse_run(1, "base", 1, 1000, jobs=jobs)
    assert calls == [("submit", "base")]


def test_retry_awaits_active_or_successful_run_instead_of_resubmitting():
    calls, jobs = _fake_jobs({"run_id": 7, "reuse_reason": "succeeded"})
    result = retry.submit_or_reuse_run(1, "base", 2, 1000, jobs=jobs)
    assert result == {"run_id": 7, "reused_run": "succeeded"}
    assert not any(call[0] == "submit" for call in calls)


def test_retry_after_failure_uses_a_new_token_so_the_job_really_reruns():
    calls, jobs = _fake_jobs(None)
    retry.submit_or_reuse_run(1, "base", 2, 1000, jobs=jobs)
    submitted = [call[1] for call in calls if call[0] == "submit"]
    assert submitted and submitted[0] != "base"
    assert submitted[0] == retry.retry_idempotency_token("base", 2)
    assert retry.retry_idempotency_token("base", 2) != retry.retry_idempotency_token(
        "base", 3
    )


def test_retry_without_dag_start_still_never_reuses_the_base_token():
    calls, jobs = _fake_jobs()
    retry.submit_or_reuse_run(1, "base", 2, None, jobs=jobs)
    assert calls == [("submit", retry.retry_idempotency_token("base", 2))]


def test_monthly_dag_uses_retry_safe_submission():
    source = (DAGS_DIR / "eaqi_monthly_pm25_analytics.py").read_text(encoding="utf-8")
    assert "submit_or_reuse_run" in source
    assert "attempt-{attempt}" not in source
