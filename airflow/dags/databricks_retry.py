"""Retry-safe Databricks run submission shared by the EAQI DAGs (audit EAQI-014).

Databricks ``jobs/run-now`` returns the EXISTING run when an idempotency token
is reused, regardless of whether that run failed. A token that is stable across
Airflow retries therefore makes a retry re-await the failed run forever.

Rules implemented here:
* attempt 1 submits with the stable base token (duplicate-submit protection);
* attempt > 1 first awaits an active or successful run of the same job started
  during this DAG run (no duplicate Gold publication);
* otherwise attempt > 1 submits with a retry-scoped token so a genuine failure
  is actually re-executed.
"""

from __future__ import annotations

import hashlib
from typing import Any


def retry_idempotency_token(base_token: str, attempt: int) -> str:
    """Return the base token on the first attempt, a distinct token on retries."""
    if int(attempt) <= 1:
        return base_token
    return hashlib.sha256(f"{base_token}:retry-{int(attempt)}".encode()).hexdigest()[
        :32
    ]


def submit_or_reuse_run(
    job_id: str | int,
    base_token: str,
    attempt: int,
    started_after_ms: int | None,
    parameters: dict[str, str] | None = None,
    jobs: Any = None,
) -> dict[str, Any]:
    """Run ``job_id`` at most once successfully per DAG run, even across retries."""
    if jobs is None:
        import databricks_jobs as jobs  # resolved from the Airflow dags folder

    if int(attempt) > 1 and started_after_ms is not None:
        previous = jobs.find_reusable_run(job_id, started_after_ms)
        if previous is not None:
            result = jobs.wait_for_run(job_id, previous["run_id"])
            result["reused_run"] = previous["reuse_reason"]
            return result
    token = retry_idempotency_token(base_token, attempt)
    return jobs.run_databricks_job(job_id, parameters, idempotency_token=token)
