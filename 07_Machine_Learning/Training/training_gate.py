"""Fail-closed authorization gate for every ML training CLI entrypoint.

This module performs no training. It requires a human-approved, immutable dataset
manifest before a CLI experiment may fit or persist a model.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import sys

ROOT = Path(__file__).resolve().parents[2]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
DEFAULT_APPROVAL_PATH = (
    ROOT / "07_Machine_Learning" / "ml" / "training" / "training_release_approval.json"
)


class TrainingReleaseBlocked(RuntimeError):
    """Raised when a training task has no valid data-release approval."""


def _safe_repo_path(value: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(
            "Approval paths must resolve inside the EAQI repository."
        ) from exc
    return resolved


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_candidate_manifest(
    manifest_path: str | Path,
    *,
    task: str,
) -> dict[str, Any]:
    """Return evidence-based blockers for one candidate manifest; never trains."""
    path = _safe_repo_path(str(manifest_path))
    blockers: list[str] = []
    if not path.is_file():
        return {
            "manifest_path": str(path),
            "status": "BLOCKED",
            "blockers": [f"Dataset manifest does not exist: {path}"],
        }
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "manifest_path": str(path),
            "status": "BLOCKED",
            "blockers": [
                f"Dataset manifest is unreadable: {type(exc).__name__}: {exc}"
            ],
        }

    manifest_status = str(manifest.get("status", "")).upper()
    if manifest.get("training_approved") is not True:
        blockers.append("Dataset manifest does not set training_approved=true.")
    if "RESEARCH_ONLY" in manifest_status or "NOT_TRAINING_APPROVED" in manifest_status:
        blockers.append(f"Dataset is explicitly research-only ({manifest_status}).")
    if manifest.get("quality_gates_passed") is not True:
        blockers.append("Dataset manifest does not record quality_gates_passed=true.")

    feature_columns = manifest.get("feature_columns")
    if not isinstance(feature_columns, list) or not feature_columns:
        blockers.append(
            "No immutable feature_columns schema is recorded in the dataset manifest."
        )
    if not manifest.get("data_snapshot_id"):
        blockers.append("A stable data_snapshot_id is missing.")
    if not manifest.get("feature_set_version"):
        blockers.append("A versioned feature_set_version is missing.")
    if not manifest.get("source_cohort"):
        blockers.append("A source_cohort is missing.")

    semantics = str(
        manifest.get("target_semantics", manifest.get("source_semantics", ""))
    ).lower()
    limitations = [str(item).lower() for item in manifest.get("limitations", [])]
    if task == "operational_forecast":
        if "reanalysis" in semantics or "reanalysis" in manifest_status.lower():
            blockers.append(
                "CAMS/EAC4 reanalysis is not an archived forecast vintage and cannot be "
                "used as an operational target/feature proxy."
            )
        if manifest.get("point_in_time_features_verified") is not True:
            blockers.append(
                "Point-in-time feature eligibility is not explicitly verified."
            )
        if manifest.get("forecast_vintage_status") != "qualified":
            blockers.append(
                "A qualified historical forecast-vintage archive is missing."
            )
        if manifest.get("availability_time_utc_verified") is not True:
            blockers.append(
                "Per-row availability_time_utc <= forecast_origin_utc is not proven."
            )
        if any("availability time" in item and "null" in item for item in limitations):
            blockers.append(
                "Manifest declares null availability time / forecast origin."
            )
    elif task == "research_reanalysis":
        if (
            "modeled_reanalysis_value" not in semantics
            and "reanalysis" not in semantics
        ):
            blockers.append(
                "Research-reanalysis task requires an explicitly modeled reanalysis target."
            )
    elif task == "noaa_gfs_eac4_emulation_research":
        cohorts = set(manifest.get("source_cohorts", []))
        if semantics != "modeled_reanalysis_value":
            blockers.append(
                "GFS emulation task requires CAMS EAC4 modeled-reanalysis targets."
            )
        if not {"noaa_gfs_025_forecast", "cams_eac4_reanalysis"}.issubset(cohorts):
            blockers.append(
                "The distinct NOAA GFS and CAMS EAC4 source cohorts must both be declared."
            )
        if manifest.get("forecast_initialization_verified") is not True:
            blockers.append("Archived forecast initialization lineage is not verified.")
        if manifest.get("forecast_lead_verified") is not True:
            blockers.append("Archived forecast lead lineage is not verified.")
        if manifest.get("point_in_time_features_verified") is not False:
            blockers.append(
                "Research emulation must explicitly remain PIT-unqualified."
            )
        if manifest.get("availability_time_utc_verified") is not False:
            blockers.append(
                "Research emulation must explicitly declare provider availability unverified."
            )
        if manifest.get("operational_forecast_eligible") is not False:
            blockers.append(
                "Research emulation must explicitly remain ineligible for operational forecasting."
            )
        if (
            manifest.get("forecast_vintage_status")
            != "archived_forecast_emulation_not_pit_qualified"
        ):
            blockers.append(
                "The archived-forecast emulation source status is missing or inconsistent."
            )
    else:
        if not manifest.get("point_in_time_features_verified", False):
            blockers.append(
                "Point-in-time feature eligibility is not explicitly verified."
            )

    return {
        "manifest_path": str(path),
        "manifest_sha256": _sha256(path),
        "manifest_status": manifest.get("status"),
        "source_cohort": manifest.get("source_cohort"),
        "target_semantics": manifest.get(
            "target_semantics", manifest.get("source_semantics")
        ),
        "rows": (
            manifest.get("training_label_candidate_rows")
            or manifest.get("row_count")
            or manifest.get("row_summary", {}).get(
                "rows_after_lag_and_feature_completeness"
            )
            or manifest.get("row_summary", {}).get("eligible_target_rows")
            or manifest.get("row_summary", {}).get("rows")
        ),
        "feature_count": len(feature_columns)
        if isinstance(feature_columns, list)
        else 0,
        "status": "READY_FOR_APPROVAL_REVIEW" if not blockers else "BLOCKED",
        "blockers": blockers,
    }


def _iter_manifest_artifacts(value: Any):
    """Yield (relative_path, expected_sha256) pairs declared by the manifest."""
    if isinstance(value, dict):
        if isinstance(value.get("path"), str) and isinstance(value.get("sha256"), str):
            yield value["path"], value["sha256"]
        for key, child in value.items():
            if (
                isinstance(key, str)
                and key.endswith("_path")
                and isinstance(child, str)
            ):
                digest_key = key[:-5] + "_sha256"
                digest = value.get(digest_key)
                if isinstance(digest, str):
                    yield child, digest
            yield from _iter_manifest_artifacts(child)
    elif isinstance(value, list):
        for child in value:
            yield from _iter_manifest_artifacts(child)


def evaluate_training_release(
    task: str,
    *,
    approval_path: str | Path | None = None,
) -> dict[str, Any]:
    """Validate a human approval file, exact dataset bytes, and release metadata."""
    path = (
        Path(approval_path)
        if approval_path
        else Path(
            os.getenv("EAQI_TRAINING_RELEASE_APPROVAL", str(DEFAULT_APPROVAL_PATH))
        )
    )
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    blockers: list[str] = []
    if not path.is_file():
        return {
            "task": task,
            "approval_path": str(path),
            "status": "BLOCKED",
            "blockers": [f"Human training approval file is missing: {path}"],
        }

    try:
        approval = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "task": task,
            "approval_path": str(path),
            "status": "BLOCKED",
            "blockers": [f"Approval file is unreadable: {type(exc).__name__}: {exc}"],
        }

    if approval.get("status") != "approved":
        blockers.append("Approval status is not exactly 'approved'.")
    if task not in approval.get("approved_tasks", []):
        blockers.append(f"Task '{task}' is not explicitly included in approved_tasks.")
    if (
        not isinstance(approval.get("approved_by"), str)
        or not approval["approved_by"].strip()
    ):
        blockers.append("A named data/model owner is missing from approved_by.")
    if (
        not isinstance(approval.get("approval_reference"), str)
        or not approval["approval_reference"].strip()
    ):
        blockers.append("A review/decision reference is missing.")
    approved_at = approval.get("approved_at_utc")
    try:
        parsed = datetime.fromisoformat(str(approved_at).replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timezone required")
        if parsed.astimezone(timezone.utc) > datetime.now(timezone.utc):
            blockers.append("approved_at_utc is in the future.")
    except (TypeError, ValueError):
        blockers.append("approved_at_utc must be a timezone-aware ISO-8601 timestamp.")

    manifest_path_value = approval.get("dataset_manifest_path")
    if not isinstance(manifest_path_value, str) or not manifest_path_value.strip():
        blockers.append("dataset_manifest_path is missing.")
        manifest_path = None
    else:
        try:
            manifest_path = _safe_repo_path(manifest_path_value)
        except ValueError as exc:
            blockers.append(str(exc))
            manifest_path = None

    manifest: dict[str, Any] = {}
    if manifest_path is not None:
        if not manifest_path.is_file():
            blockers.append(
                f"Approved dataset manifest does not exist: {manifest_path}"
            )
        else:
            actual_sha = _sha256(manifest_path)
            if approval.get("dataset_manifest_sha256") != actual_sha:
                blockers.append(
                    "Dataset manifest SHA-256 does not match the approved bytes."
                )
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                blockers.append(f"Approved dataset manifest is unreadable: {exc}")

    if manifest:
        checked_artifacts = set()
        for artifact_value, expected_digest in _iter_manifest_artifacts(manifest):
            artifact_key = (artifact_value, expected_digest)
            if artifact_key in checked_artifacts:
                continue
            checked_artifacts.add(artifact_key)
            try:
                artifact_path = _safe_repo_path(artifact_value)
            except ValueError as exc:
                blockers.append(
                    f"Manifest artifact path is unsafe: {artifact_value}: {exc}"
                )
                continue
            if not artifact_path.is_file():
                blockers.append(f"Manifest artifact is missing: {artifact_value}")
            elif _sha256(artifact_path) != expected_digest:
                blockers.append(f"Manifest artifact SHA-256 mismatch: {artifact_value}")

        status = str(manifest.get("status", "")).upper()
        if manifest.get("training_approved") is not True:
            blockers.append("Dataset manifest does not set training_approved=true.")
        if "RESEARCH_ONLY" in status or "NOT_TRAINING_APPROVED" in status:
            blockers.append("A research-only dataset cannot be released for training.")
        if manifest.get("quality_gates_passed") is not True:
            blockers.append("Dataset quality gates have not explicitly passed.")
        if not manifest.get("data_snapshot_id"):
            blockers.append("Dataset manifest has no immutable data_snapshot_id.")
        if approval.get("data_snapshot_id") != manifest.get("data_snapshot_id"):
            blockers.append(
                "Approved data_snapshot_id does not match the dataset manifest."
            )
        if approval.get("source_cohorts") != manifest.get("source_cohorts"):
            blockers.append(
                "Approved source_cohorts do not exactly match the dataset manifest."
            )
        if approval.get("feature_set_version") != manifest.get("feature_set_version"):
            blockers.append(
                "Approved feature_set_version does not match the dataset manifest."
            )
        if approval.get("feature_columns") != manifest.get("feature_columns"):
            blockers.append(
                "Approved feature_columns do not exactly match the dataset manifest."
            )
        if task == "operational_forecast":
            if manifest.get("target_semantics") == "modeled_reanalysis_value":
                blockers.append(
                    "Reanalysis labels are not an operational forecast target."
                )
            if manifest.get("point_in_time_features_verified") is not True:
                blockers.append(
                    "Operational point-in-time feature eligibility is not proven."
                )
            if manifest.get("forecast_vintage_status") != "qualified":
                blockers.append("Qualified forecast-vintage evidence is missing.")
            if manifest.get("availability_time_utc_verified") is not True:
                blockers.append(
                    "Per-row availability-time admissibility is not proven."
                )
        elif task == "noaa_gfs_eac4_emulation_research":
            cohorts = set(manifest.get("source_cohorts", []))
            if manifest.get("target_semantics") != "modeled_reanalysis_value":
                blockers.append(
                    "Research emulation targets must remain CAMS modeled-reanalysis values."
                )
            if not {"noaa_gfs_025_forecast", "cams_eac4_reanalysis"}.issubset(cohorts):
                blockers.append(
                    "Approved source cohorts do not include both NOAA GFS and CAMS EAC4."
                )
            if manifest.get("forecast_initialization_verified") is not True:
                blockers.append("Forecast initialization evidence is missing.")
            if manifest.get("forecast_lead_verified") is not True:
                blockers.append("Forecast lead evidence is missing.")
            if manifest.get("point_in_time_features_verified") is not False:
                blockers.append(
                    "This research task must not claim point-in-time qualification."
                )
            if manifest.get("availability_time_utc_verified") is not False:
                blockers.append(
                    "Original provider availability must remain explicitly unverified."
                )
            if manifest.get("operational_forecast_eligible") is not False:
                blockers.append(
                    "A research emulation cohort cannot be approved for operational use."
                )
            if (
                manifest.get("forecast_vintage_status")
                != "archived_forecast_emulation_not_pit_qualified"
            ):
                blockers.append(
                    "Archived forecast emulation status is missing or inconsistent."
                )
    else:
        if manifest_path is None or not manifest_path.is_file():
            # The specific path blocker above is sufficient; these fields are not inspectable.
            pass

    return {
        "task": task,
        "approval_path": str(path),
        "dataset_manifest_path": str(manifest_path) if manifest_path else None,
        "dataset_manifest_sha256": approval.get("dataset_manifest_sha256"),
        "data_snapshot_id": approval.get("data_snapshot_id"),
        "status": "APPROVED" if not blockers else "BLOCKED",
        "blockers": blockers,
    }


def require_training_release(
    task: str, *, approval_path: str | Path | None = None
) -> dict[str, Any]:
    """Raise before fitting unless the task-scoped owner release passes."""
    result = evaluate_training_release(task, approval_path=approval_path)
    if result["status"] != "APPROVED":
        detail = "\n".join(f"- {item}" for item in result["blockers"])
        raise TrainingReleaseBlocked(
            f"Training is blocked for task '{task}'. No model was trained or written.\n{detail}"
        )
    return result
