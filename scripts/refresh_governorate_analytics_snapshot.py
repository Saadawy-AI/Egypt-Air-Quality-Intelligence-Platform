from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


DEFAULT_JOB_ID = 15471607376558
DEFAULT_PROFILE = "EAQI"
DEFAULT_OUTPUT = Path("data/analytics/ranking_snapshot.json")


def find_databricks_cli() -> str:
    discovered = shutil.which("databricks")
    if discovered:
        return discovered

    package_root = (
        Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
    )
    if package_root.exists():
        matches = sorted(
            list(package_root.glob("Databricks.DatabricksCLI*/databricks.exe"))
            + list(package_root.glob("Databricks.DatabricksCLI*/*/databricks.exe"))
        )
        if matches:
            return str(matches[0])

    raise FileNotFoundError(
        "Databricks CLI was not found. Install it or add databricks.exe to PATH."
    )


def cli_json(cli: str, args: list[str], profile: str) -> dict[str, Any]:
    result = subprocess.run(
        [cli, *args, "--profile", profile, "--output", "json"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(result.stdout)


def run_export_job(
    cli: str, job_id: int, profile: str, timeout_seconds: int
) -> tuple[int, int]:
    started = cli_json(
        cli,
        ["jobs", "run-now", str(job_id), "--no-wait"],
        profile,
    )
    job_run_id = int(started["run_id"])
    deadline = time.monotonic() + timeout_seconds

    while time.monotonic() < deadline:
        run = cli_json(cli, ["jobs", "get-run", str(job_run_id)], profile)
        state = run.get("state", {})
        lifecycle = state.get("life_cycle_state")
        result_state = state.get("result_state")

        if lifecycle in {"TERMINATED", "SKIPPED", "INTERNAL_ERROR"}:
            if result_state != "SUCCESS":
                raise RuntimeError(
                    f"Databricks export job failed: lifecycle={lifecycle}, "
                    f"result={result_state}, message={state.get('state_message')}"
                )
            tasks = run.get("tasks", [])
            if not tasks:
                raise RuntimeError("Databricks export job returned no task metadata.")
            return job_run_id, int(tasks[0].get("run_id", job_run_id))

        time.sleep(10)

    raise TimeoutError(
        f"Databricks export job {job_run_id} did not finish within {timeout_seconds}s."
    )


def materialize_snapshot(
    cli: str,
    task_run_id: int,
    profile: str,
    output_path: Path,
) -> dict[str, Any]:
    output = cli_json(
        cli,
        ["jobs", "get-run-output", str(task_run_id)],
        profile,
    )
    raw = output.get("notebook_output", {}).get("result")
    if not raw:
        raise RuntimeError(
            output.get("error", "Databricks notebook returned no snapshot.")
        )
    snapshot = json.loads(raw)

    ranking = snapshot.get("ranking") or []
    if snapshot.get("validation_status") != "passed":
        raise RuntimeError("Delta Gold snapshot is not marked as validated.")
    if len(ranking) != 27:
        raise RuntimeError(
            f"Expected 27 governorates in Delta Gold, found {len(ranking)}."
        )
    if snapshot.get("counts", {}).get("fact_rows") != 324:
        raise RuntimeError("Delta Gold fact row count is not the expected 324.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(output_path)
    return snapshot


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the Databricks Delta ranking export and refresh the local Streamlit snapshot."
    )
    parser.add_argument(
        "--job-id",
        type=int,
        default=int(os.getenv("DATABRICKS_RANKING_EXPORT_JOB_ID", DEFAULT_JOB_ID)),
    )
    parser.add_argument(
        "--profile", default=os.getenv("DATABRICKS_PROFILE", DEFAULT_PROFILE)
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--timeout-seconds", type=int, default=1800)
    args = parser.parse_args()

    cli = find_databricks_cli()
    job_run_id, task_run_id = run_export_job(
        cli, args.job_id, args.profile, args.timeout_seconds
    )
    snapshot = materialize_snapshot(cli, task_run_id, args.profile, args.output)

    print(f"Databricks job run: {job_run_id}")
    print(f"Databricks task run: {task_run_id}")
    print(f"Snapshot: {args.output.resolve()}")
    print(f"Period: {snapshot['period_start']} through {snapshot['period_end']}")
    print(f"Rows: {len(snapshot['ranking'])}")
    print(
        "Top 5:",
        [
            (
                row["pollution_rank"],
                row["name_en"],
                row["pm25_average_12m_ugm3"],
            )
            for row in snapshot["ranking"][:5]
        ],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
