"""Small Azure Databricks Jobs API client for Airflow orchestration.

Airflow submits and monitors jobs only. Spark transformations and ML workloads
run inside Azure Databricks. Authentication uses DefaultAzureCredential.
"""

from __future__ import annotations

import http.client
import json
import logging
from functools import lru_cache
import os
import time
import urllib.error
import urllib.request
from typing import Any

DATABRICKS_RESOURCE = "2ff814a6-3304-4ab8-85cb-cd0e6f879c1d"
logger = logging.getLogger(__name__)

# Life-cycle states of a run that may still complete successfully and can
# therefore be awaited instead of submitting a duplicate run (audit EAQI-014).
# TERMINATING is deliberately excluded: it usually means a cancellation.
REUSABLE_ACTIVE_STATES = frozenset(
    {"QUEUED", "PENDING", "BLOCKED", "WAITING_FOR_RETRY", "RUNNING"}
)


def _workspace_url() -> str:
    value = os.getenv("DATABRICKS_WORKSPACE_URL", "").strip().rstrip("/")
    if not value.startswith("https://"):
        raise RuntimeError("DATABRICKS_WORKSPACE_URL must be an https workspace URL.")
    return value


@lru_cache(maxsize=1)
def _credential():
    try:
        from azure.identity import DefaultAzureCredential
    except ImportError as exc:
        raise RuntimeError(
            "azure-identity is required for Databricks orchestration."
        ) from exc
    return DefaultAzureCredential(exclude_interactive_browser_credential=True)


def _token() -> str:
    return _credential().get_token(f"{DATABRICKS_RESOURCE}/.default").token


def _request(
    method: str, path: str, payload: dict[str, Any] | None = None
) -> dict[str, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    # Retrying GET is safe: it only reads Databricks state/output. Never retry
    # POST here because a run-now request can create another job run.
    attempts = 1
    if method.upper() == "GET":
        attempts = max(1, min(5, int(os.getenv("DATABRICKS_API_GET_RETRIES", "3"))))

    for attempt in range(attempts):
        request = urllib.request.Request(
            _workspace_url() + path,
            data=body,
            headers={
                "Authorization": f"Bearer {_token()}",
                "Content-Type": "application/json",
            },
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read(2048).decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Databricks API returned HTTP {exc.code}: {detail}"
            ) from exc
        except (
            http.client.IncompleteRead,
            ConnectionError,
            TimeoutError,
            urllib.error.URLError,
        ) as exc:
            if method.upper() != "GET" or attempt + 1 >= attempts:
                raise
            delay = min(2**attempt, 8)
            logger.warning(
                "Transient Databricks GET failed while reading %s (%s); "
                "retry %s/%s in %ss",
                path,
                type(exc).__name__,
                attempt + 1,
                attempts - 1,
                delay,
            )
            time.sleep(delay)

    raise RuntimeError("Databricks API request exhausted its retry budget.")


def cancel_run(run_id: str | int) -> bool:
    """Best-effort cancellation of a Databricks run.

    Used when Airflow stops waiting, so the run does not keep writing Gold after
    the orchestrator has already declared the task failed (audit EAQI-031).
    A cancellation failure never masks the original error.
    """
    try:
        _request("POST", "/api/2.1/jobs/runs/cancel", {"run_id": int(run_id)})
    except Exception:
        return False
    return True


def find_reusable_run(
    job_id: str | int, started_after_ms: int
) -> dict[str, Any] | None:
    """Return a run of ``job_id`` started at/after ``started_after_ms`` that is
    still active or already succeeded; otherwise ``None``.

    Airflow retries of the same DAG run use this to avoid submitting a second
    Databricks run when the first attempt's run actually succeeded or is still
    running (audit EAQI-003 / EAQI-014). Failed or cancelled runs are never
    reused, so a genuine failure is still retried with a fresh run.
    """
    numeric_job_id = int(job_id)
    response = _request(
        "GET",
        f"/api/2.1/jobs/runs/list?job_id={numeric_job_id}"
        f"&start_time_from={int(started_after_ms)}&limit=25",
    )
    for run in response.get("runs") or []:
        state = run.get("state", {})
        lifecycle = state.get("life_cycle_state")
        if lifecycle in REUSABLE_ACTIVE_STATES:
            return {"run_id": int(run["run_id"]), "reuse_reason": f"active:{lifecycle}"}
        if lifecycle == "TERMINATED" and state.get("result_state") == "SUCCESS":
            return {"run_id": int(run["run_id"]), "reuse_reason": "succeeded"}
    return None


def wait_for_run(job_id: str | int, run_id: str | int) -> dict[str, Any]:
    """Poll an existing Databricks run until it reaches a terminal state."""
    numeric_job_id = int(job_id)
    poll_seconds = max(5, int(os.getenv("DATABRICKS_JOBS_POLL_SECONDS", "20")))
    timeout_seconds = max(60, int(os.getenv("DATABRICKS_JOBS_TIMEOUT_SECONDS", "7200")))
    deadline = time.monotonic() + timeout_seconds

    while time.monotonic() < deadline:
        status = _request("GET", f"/api/2.1/jobs/runs/get?run_id={int(run_id)}")
        state = status.get("state", {})
        lifecycle = state.get("life_cycle_state")
        if lifecycle in {"TERMINATED", "SKIPPED", "INTERNAL_ERROR"}:
            result = state.get("result_state")
            if lifecycle != "TERMINATED" or result != "SUCCESS":
                raise RuntimeError(
                    f"Databricks run {run_id} failed: lifecycle={lifecycle}, "
                    f"result={result}, message={state.get('state_message', '')}"
                )
            return {"job_id": numeric_job_id, "run_id": int(run_id), "result": result}
        time.sleep(poll_seconds)

    cancelled = cancel_run(run_id)
    raise TimeoutError(
        f"Databricks run {run_id} exceeded {timeout_seconds} seconds; "
        f"cancellation {'requested' if cancelled else 'could not be requested'}."
    )


def start_databricks_job(
    job_id: str | int,
    parameters: dict[str, str] | None = None,
    idempotency_token: str | None = None,
) -> dict[str, Any]:
    """Submit a long-running Databricks job and return once its task starts.

    This is intended for persistent Structured Streaming jobs. Airflow must not
    wait for such a Databricks run to terminate, because a healthy stream is
    expected to remain RUNNING indefinitely.
    """
    try:
        numeric_job_id = int(job_id)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(
            "Databricks job ID must be numeric and pre-created."
        ) from exc

    payload = {"job_id": numeric_job_id, "job_parameters": parameters or {}}
    if idempotency_token:
        payload["idempotency_token"] = idempotency_token
    response = _request("POST", "/api/2.1/jobs/run-now", payload)
    run_id = response.get("run_id")
    if not run_id:
        raise RuntimeError("Databricks API did not return a run_id.")

    poll_seconds = max(3, int(os.getenv("DATABRICKS_JOBS_POLL_SECONDS", "10")))
    timeout_seconds = max(
        60, int(os.getenv("DATABRICKS_JOBS_STARTUP_TIMEOUT_SECONDS", "1200"))
    )
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        status = _request("GET", f"/api/2.1/jobs/runs/get?run_id={int(run_id)}")
        run_state = status.get("state", {})
        lifecycle = run_state.get("life_cycle_state")
        result = run_state.get("result_state")
        task_states = [
            task.get("state", {}).get("life_cycle_state")
            for task in status.get("tasks", [])
        ]
        if "RUNNING" in task_states:
            return {
                "job_id": numeric_job_id,
                "run_id": int(run_id),
                "state": "RUNNING",
                "task_states": task_states,
            }
        if lifecycle == "TERMINATED":
            if result == "SUCCESS":
                return {
                    "job_id": numeric_job_id,
                    "run_id": int(run_id),
                    "state": "TERMINATED",
                    "result": result,
                }
            raise RuntimeError(
                f"Databricks run {run_id} terminated before startup: "
                f"result={result}, message={run_state.get('state_message', '')}"
            )
        if lifecycle in {"SKIPPED", "INTERNAL_ERROR"}:
            raise RuntimeError(
                f"Databricks run {run_id} failed before startup: "
                f"lifecycle={lifecycle}, message={run_state.get('state_message', '')}"
            )
        time.sleep(poll_seconds)

    raise TimeoutError(
        f"Databricks run {run_id} did not start within {timeout_seconds} seconds."
    )


def run_databricks_job(
    job_id: str | int,
    parameters: dict[str, str] | None = None,
    idempotency_token: str | None = None,
) -> dict[str, Any]:
    """Run an existing Databricks job and wait until it reaches a terminal state."""
    try:
        numeric_job_id = int(job_id)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(
            "Databricks job ID must be numeric and pre-created."
        ) from exc

    payload = {"job_id": numeric_job_id, "job_parameters": parameters or {}}
    if idempotency_token:
        payload["idempotency_token"] = idempotency_token
    response = _request("POST", "/api/2.1/jobs/run-now", payload)
    run_id = response.get("run_id")
    if not run_id:
        raise RuntimeError("Databricks run-now response did not contain run_id.")
    return wait_for_run(numeric_job_id, int(run_id))
