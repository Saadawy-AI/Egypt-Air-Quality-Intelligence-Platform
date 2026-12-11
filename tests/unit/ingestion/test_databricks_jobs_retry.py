"""Retry transient truncated Databricks GET responses without replaying POSTs."""

from __future__ import annotations

import http.client
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "05_Orchestration" / "Airflow" / "dags"))
import databricks_jobs  # noqa: E402


class Response:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b'{"ok": true}'


def test_get_retries_incomplete_chunked_response(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise http.client.IncompleteRead(b'{"partial":', 12)
        return Response()

    monkeypatch.setattr(
        databricks_jobs, "_workspace_url", lambda: "https://example.test"
    )
    monkeypatch.setattr(databricks_jobs, "_token", lambda: "test-token")
    monkeypatch.setattr(databricks_jobs.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(databricks_jobs.time, "sleep", lambda _: None)
    monkeypatch.setenv("DATABRICKS_API_GET_RETRIES", "3")

    assert databricks_jobs._request("GET", "/api/2.1/jobs/runs/get") == {"ok": True}
    assert len(calls) == 2


def test_post_is_not_retried_after_incomplete_response(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request)
        raise http.client.IncompleteRead(b'{"partial":', 12)

    monkeypatch.setattr(
        databricks_jobs, "_workspace_url", lambda: "https://example.test"
    )
    monkeypatch.setattr(databricks_jobs, "_token", lambda: "test-token")
    monkeypatch.setattr(databricks_jobs.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(databricks_jobs.time, "sleep", lambda _: None)
    monkeypatch.setenv("DATABRICKS_API_GET_RETRIES", "4")

    try:
        databricks_jobs._request("POST", "/api/2.1/jobs/run-now", {"job_id": 1})
    except http.client.IncompleteRead:
        pass
    else:
        raise AssertionError("POST must preserve the original transport failure")
    assert len(calls) == 1
