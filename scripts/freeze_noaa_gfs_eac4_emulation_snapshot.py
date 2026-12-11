"""Freeze the exact, independently audited NOAA GFS -> CAMS EAC4 cohort."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
COHORT_ROOT = ROOT / "data/staging/research/noaa_gfs_eac4_emulation_v1"
COHORT_MANIFEST_PATH = COHORT_ROOT / "manifest.json"
AUDIT_PATH = (
    ROOT / "docs/reports/NOAA_GFS_EAC4_EMULATION_COHORT_READINESS_2026-12-10.json"
)
TARGET_ROOT = ROOT / "data/staging/research/cams_eac4_reanalysis_supervised_v2"
TARGET_MANIFEST_PATH = TARGET_ROOT / "manifest.json"
FREEZE_PATH = COHORT_ROOT / "snapshot_freeze.json"
FREEZE_SHA_PATH = COHORT_ROOT / "snapshot_freeze.sha256"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repo_record(path: Path) -> dict:
    resolved = path.resolve()
    resolved.relative_to(ROOT.resolve())
    if not resolved.is_file():
        raise FileNotFoundError(resolved)
    return {
        "path": str(resolved.relative_to(ROOT)),
        "sha256": sha256_file(resolved),
        "bytes": int(resolved.stat().st_size),
    }


def validate_manifest_outputs(manifest: dict) -> dict:
    result = {}
    for name, record in manifest.get("outputs", {}).items():
        path = ROOT / record["path"]
        actual = repo_record(path)
        if actual["sha256"] != record.get("sha256"):
            raise ValueError(f"Output hash mismatch: {name}")
        if actual["bytes"] != int(record.get("bytes", -1)):
            raise ValueError(f"Output byte count mismatch: {name}")
        result[name] = {**actual, "rows": record.get("rows")}
    return result


def main() -> int:
    for path in (COHORT_MANIFEST_PATH, AUDIT_PATH, TARGET_MANIFEST_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)

    manifest = json.loads(COHORT_MANIFEST_PATH.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    target_manifest = json.loads(TARGET_MANIFEST_PATH.read_text(encoding="utf-8"))

    cohort_manifest_sha = sha256_file(COHORT_MANIFEST_PATH)
    target_manifest_sha = sha256_file(TARGET_MANIFEST_PATH)
    audit_sha = sha256_file(AUDIT_PATH)

    if audit.get("status") != "READY_FOR_OWNER_APPROVAL_REVIEW":
        raise ValueError("Integrity audit did not pass; snapshot will not be frozen.")
    if audit.get("blockers") or audit.get("warnings"):
        raise ValueError("Integrity audit contains blockers or warnings.")
    if audit.get("manifest_sha256") != cohort_manifest_sha:
        raise ValueError("Audit report does not reference the current cohort manifest.")
    if audit.get("data_snapshot_id") != manifest.get("data_snapshot_id"):
        raise ValueError("Audit and cohort snapshot identities do not match.")
    if manifest.get("training_approved") is not False:
        raise ValueError("Training approval must remain false.")
    if manifest.get("operational_forecast_eligible") is not False:
        raise ValueError("Operational eligibility must remain false.")
    if manifest.get("point_in_time_features_verified") is not False:
        raise ValueError("PIT eligibility must remain false.")
    if manifest.get("availability_time_utc_verified") is not False:
        raise ValueError("Provider availability verification must remain false.")
    if manifest.get("target_semantics") != "modeled_reanalysis_value":
        raise ValueError("Target semantics must remain CAMS modeled reanalysis.")

    summary = audit["summary"]
    required_values = {
        "ncss_subset_records": 4368,
        "unique_ncss_hashes": 4368,
        "issue_cycles": 104,
        "feature_rows": 58968,
        "target_rows": 117936,
        "governorates": 27,
        "period_slots": 2184,
    }
    for key, expected in required_values.items():
        if int(summary.get(key, -1)) != expected:
            raise ValueError(
                f"Freeze gate failed for {key}: {summary.get(key)} != {expected}"
            )

    cohort_outputs = validate_manifest_outputs(manifest)
    target_outputs = validate_manifest_outputs(target_manifest)

    target_input = manifest["target_input"]
    if target_input.get("manifest_sha256") != target_manifest_sha:
        raise ValueError(
            "Cohort target-input manifest hash does not match v2 target manifest."
        )
    target_label_path = ROOT / target_input["training_label_candidates_path"]
    target_label_sha = sha256_file(target_label_path)
    if target_label_sha != target_input.get("training_label_candidates_sha256"):
        raise ValueError("Cohort EAC4 training-label file hash mismatch.")
    if target_label_sha != target_outputs["training_label_candidates"]["sha256"]:
        raise ValueError("EAC4 candidate hash is not bound to its v2 target manifest.")

    # Recheck the target/feature grain totals that are central to the freeze.
    cohort_path = ROOT / manifest["outputs"]["training_cohort_parquet"]["path"]
    cohort = pd.read_parquet(cohort_path)
    if len(cohort) != 117936:
        raise ValueError("Final cohort row count changed before freeze.")
    if cohort.duplicated(
        [
            "forecast_origin_utc",
            "period_start_date",
            "period",
            "governorate_code",
            "pollutant",
        ]
    ).any():
        raise ValueError("Duplicate target row grain detected during freeze.")
    if cohort["governorate_code"].astype(str).str.zfill(2).nunique() != 27:
        raise ValueError("Governorate coverage changed before freeze.")
    if cohort[["period_start_date", "period"]].drop_duplicates().shape[0] != 2184:
        raise ValueError("Target period coverage changed before freeze.")
    if not cohort["value"].notna().all():
        raise ValueError("Missing target values detected during freeze.")

    ncss_record = manifest["outputs"]["ncss_subset_manifest"]
    ncss_manifest_path = ROOT / ncss_record["path"]
    ncss_records = json.loads(ncss_manifest_path.read_text(encoding="utf-8"))
    unique_subset_hashes = {item.get("subset_netcdf_sha256") for item in ncss_records}
    if len(ncss_records) != 4368 or len(unique_subset_hashes) != 4368:
        raise ValueError("NCSS subset inventory is incomplete or has duplicate hashes.")

    # Verify all native EAC4 time-series inputs used to repair the year boundary.
    native_inputs = target_manifest["boundary_patch"]
    native_source_inventory = {
        "pm25": native_inputs["pm25_audit"]["source_files"],
        "pm10": native_inputs["pm10_audit"]["source_files"],
    }
    checked_native_inputs = {}
    for pollutant, year_records in native_source_inventory.items():
        checked_native_inputs[pollutant] = {}
        for year, record in year_records.items():
            path = ROOT / record["path"]
            actual = repo_record(path)
            if actual["sha256"] != record["sha256"]:
                raise ValueError(
                    f"Native EAC4 source hash mismatch: {pollutant}/{year}"
                )
            checked_native_inputs[pollutant][year] = actual

    freeze = {
        "freeze_status": "FROZEN_PENDING_EXPLICIT_TRAINING_APPROVAL",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_snapshot_id": manifest["data_snapshot_id"],
        "cohort_manifest": {
            **repo_record(COHORT_MANIFEST_PATH),
            "sha256": cohort_manifest_sha,
        },
        "integrity_audit": {
            **repo_record(AUDIT_PATH),
            "sha256": audit_sha,
            "status": audit["status"],
            "blockers": [],
            "warnings": [],
        },
        "target_source": {
            "snapshot_id": target_manifest["data_snapshot_id"],
            "manifest": {
                **repo_record(TARGET_MANIFEST_PATH),
                "sha256": target_manifest_sha,
            },
            "training_label_candidates": {
                **repo_record(target_label_path),
                "rows": target_manifest["training_label_candidate_rows"],
            },
            "native_3hourly_inputs": checked_native_inputs,
            "boundary_patch_id": native_inputs["patch_id"],
            "boundary_patch_times_utc": native_inputs["native_times_utc"],
        },
        "cohort_outputs": cohort_outputs,
        "integrity_summary": {
            **required_values,
            "rows_by_pollutant": summary["rows_by_pollutant"],
            "rows_by_split": summary["rows_by_split"],
            "issue_cycles_by_split": summary["issue_cycles_by_split"],
            "feature_count": summary["feature_count"],
            "all_features_finite": summary["all_features_finite"],
            "spatial_coverage_min": summary["spatial_coverage_min"],
            "spatial_coverage_max": summary["spatial_coverage_max"],
            "unique_ncss_response_hashes": len(unique_subset_hashes),
        },
        "release_boundary": {
            "training_approved": False,
            "separate_explicit_owner_approval_required": True,
            "point_in_time_features_verified": False,
            "availability_time_utc_verified": False,
            "operational_forecast_eligible": False,
            "target_semantics": "CAMS EAC4 modeled reanalysis values; not ground-station observations",
            "current_release_decision": "READY_FOR_OWNER_APPROVAL_REVIEW",
        },
    }

    encoded = json.dumps(freeze, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
    FREEZE_PATH.write_bytes(encoded)
    freeze_sha = hashlib.sha256(encoded).hexdigest()
    FREEZE_SHA_PATH.write_text(
        f"{freeze_sha}  snapshot_freeze.json\n", encoding="ascii"
    )

    # Verify the just-written lock and its external SHA-256 sidecar.
    if sha256_file(FREEZE_PATH) != freeze_sha:
        raise ValueError("Freeze manifest SHA-256 post-write verification failed.")
    recorded_sha = FREEZE_SHA_PATH.read_text(encoding="ascii").split()[0]
    if recorded_sha != freeze_sha:
        raise ValueError("Freeze SHA-256 sidecar does not match the freeze manifest.")

    print(
        json.dumps(
            {
                "freeze_status": freeze["freeze_status"],
                "data_snapshot_id": freeze["data_snapshot_id"],
                "cohort_manifest_sha256": cohort_manifest_sha,
                "training_cohort_sha256": cohort_outputs["training_cohort_parquet"][
                    "sha256"
                ],
                "target_labels_sha256": target_label_sha,
                "integrity_audit_sha256": audit_sha,
                "snapshot_freeze_sha256": freeze_sha,
                "training_approved": False,
                "operational_forecast_eligible": False,
                "freeze_manifest": str(FREEZE_PATH.relative_to(ROOT)),
                "sha256_sidecar": str(FREEZE_SHA_PATH.relative_to(ROOT)),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
