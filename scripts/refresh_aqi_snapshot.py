from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


DEFAULT_JOB_ID = int(os.getenv("DATABRICKS_AQI_EXPORT_JOB_ID", "720727514352538"))
DEFAULT_PROFILE = "EAQI"
DEFAULT_OUTPUT = Path("data/analytics/aqi_snapshot.json")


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
            if lifecycle != "TERMINATED" or result_state != "SUCCESS":
                raise RuntimeError(
                    "Databricks AQI export failed: "
                    f"lifecycle={lifecycle}, result={result_state}, "
                    f"message={state.get('state_message')}"
                )
            tasks = run.get("tasks", [])
            if not tasks:
                raise RuntimeError("Databricks AQI export returned no task metadata.")
            return job_run_id, int(tasks[0].get("run_id", job_run_id))

        time.sleep(5)

    raise TimeoutError(
        f"Databricks AQI export job {job_run_id} did not finish within {timeout_seconds}s."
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
            output.get("error", "Databricks AQI export notebook returned no snapshot.")
        )
    snapshot = json.loads(raw)

    current = snapshot.get("current") or []
    if snapshot.get("validation_status") != "passed":
        raise RuntimeError("AQI Gold snapshot is not marked as validated.")
    source_age_at_publish = snapshot.get("source_retrieval_age_minutes")
    freshness_limit = float(snapshot.get("source_freshness_threshold_minutes") or 180)
    reporting_timezone = snapshot.get("reporting_timezone", "Africa/Cairo")
    earliest_retrieval_cairo = snapshot.get("earliest_retrieval_cairo") or snapshot.get(
        "latest_retrieval_cairo"
    )
    if source_age_at_publish is None or earliest_retrieval_cairo is None:
        raise RuntimeError(
            "Refusing to materialize AQI Gold: source freshness evidence is missing."
        )
    earliest_retrieval = datetime.fromisoformat(
        str(earliest_retrieval_cairo).replace("Z", "+00:00")
    )
    if earliest_retrieval.tzinfo is None:
        earliest_retrieval = earliest_retrieval.replace(
            tzinfo=ZoneInfo(reporting_timezone)
        )
    freshness_checked_at = datetime.now(ZoneInfo(reporting_timezone))
    source_age_at_export = (
        freshness_checked_at - earliest_retrieval
    ).total_seconds() / 60.0
    if source_age_at_export < -5 or source_age_at_export > freshness_limit:
        raise RuntimeError(
            "Refusing to materialize stale/future AQI Gold: oldest governorate retrieval "
            f"is {source_age_at_export:.1f} minutes from the export clock "
            f"(allowed: -5 to {freshness_limit:.0f} minutes)."
        )
    snapshot["source_retrieval_age_minutes_at_export"] = round(source_age_at_export, 2)
    snapshot["source_freshness_checked_at_cairo"] = freshness_checked_at.isoformat()
    if len(current) != 27:
        raise RuntimeError(
            f"Expected 27 governorates in AQI Gold, found {len(current)}."
        )
    if len({row.get("governorate_code") for row in current}) != 27:
        raise RuntimeError("AQI snapshot does not contain 27 unique governorates.")
    if not snapshot.get("series"):
        raise RuntimeError("AQI snapshot has no hourly series.")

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
        description="Export validated Databricks AQI Gold into the Streamlit consumer snapshot."
    )
    parser.add_argument(
        "--job-id",
        type=int,
        default=int(os.getenv("DATABRICKS_AQI_EXPORT_JOB_ID", str(DEFAULT_JOB_ID))),
    )
    parser.add_argument(
        "--profile",
        default=os.getenv("DATABRICKS_PROFILE", DEFAULT_PROFILE),
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--timeout-seconds", type=int, default=1800)
    args = parser.parse_args()

    if args.job_id <= 0:
        raise RuntimeError(
            "Set DATABRICKS_AQI_EXPORT_JOB_ID or pass --job-id after creating the Databricks export job."
        )

    cli = find_databricks_cli()
    job_run_id, task_run_id = run_export_job(
        cli, args.job_id, args.profile, args.timeout_seconds
    )
    snapshot = materialize_snapshot(cli, task_run_id, args.profile, args.output)

    print(f"Databricks export job run: {job_run_id}")
    print(f"Databricks export task run: {task_run_id}")
    print(f"Snapshot: {args.output.resolve()}")
    print(f"Current Cairo model hour: {snapshot['latest_common_model_hour_cairo']}")
    print(f"Governorates: {len(snapshot['current'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
