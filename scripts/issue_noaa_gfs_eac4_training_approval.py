"""Issue a task-scoped approval for the exact frozen NOAA GFS/EAC4 research cohort.

The approval covers model research emulation only. It does not authorize training
execution in this script, operational forecasting, station-truth claims or deploy.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ml.training.training_gate import (
    evaluate_training_release,
    inspect_candidate_manifest,
)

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
TASK = "noaa_gfs_eac4_emulation_research"
COHORT_ROOT = ROOT / "data/staging/research/noaa_gfs_eac4_emulation_v1"
SOURCE_MANIFEST = COHORT_ROOT / "manifest.json"
APPROVED_MANIFEST = COHORT_ROOT / "manifest.approved.json"
FREEZE_MANIFEST = COHORT_ROOT / "snapshot_freeze.json"
FREEZE_SIDECAR = COHORT_ROOT / "snapshot_freeze.sha256"
AUDIT_JSON = (
    ROOT / "docs/reports/NOAA_GFS_EAC4_EMULATION_COHORT_READINESS_2026-12-10.json"
)
APPROVAL_PATH = (
    ROOT / "07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.json"
)
EXPECTED_SNAPSHOT_ID = (
    "76e967534c9224ec1f3f71100f165bf480e601ef0b87e501c55a6ce56030681e"
)
EXPECTED_SOURCE_MANIFEST_SHA256 = (
    "87964b1228b06abd5fad1526f7edd51f6869dae15809ac003f8c0b071051d97d"
)
EXPECTED_FREEZE_SHA256 = (
    "d04595dee9ca91e2cb356be4c078fba9be18814a1ba40819f36271ad145dc02f"
)
EXPECTED_ROWS = 117936


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def checked_repo_file(path_value: str, expected_sha256: str) -> Path:
    path = Path(path_value)
    if not path.is_absolute():
        path = ROOT / path
    resolved = path.resolve()
    resolved.relative_to(ROOT.resolve())
    if not resolved.is_file():
        raise FileNotFoundError(resolved)
    actual = sha256_file(resolved)
    if actual != expected_sha256:
        raise ValueError(f"SHA-256 mismatch for {resolved}: {actual}")
    return resolved


def main() -> int:
    if APPROVAL_PATH.exists():
        raise FileExistsError(
            "The live task-scoped approval already exists; refusing to overwrite it."
        )
    if APPROVED_MANIFEST.exists():
        raise FileExistsError(
            "The approved manifest already exists; refusing to overwrite or silently rebind it."
        )

    for required in (SOURCE_MANIFEST, FREEZE_MANIFEST, FREEZE_SIDECAR, AUDIT_JSON):
        if not required.is_file():
            raise FileNotFoundError(required)

    source_manifest_sha = sha256_file(SOURCE_MANIFEST)
    freeze_sha = sha256_file(FREEZE_MANIFEST)
    audit_sha = sha256_file(AUDIT_JSON)

    if source_manifest_sha != EXPECTED_SOURCE_MANIFEST_SHA256:
        raise ValueError(
            "The source cohort manifest changed since its integrity audit."
        )
    if freeze_sha != EXPECTED_FREEZE_SHA256:
        raise ValueError("The frozen snapshot manifest SHA-256 changed.")
    if FREEZE_SIDECAR.read_text(encoding="ascii").split()[0] != freeze_sha:
        raise ValueError("The snapshot freeze SHA-256 sidecar does not match.")
    source = load_json(SOURCE_MANIFEST)
    freeze = load_json(FREEZE_MANIFEST)
    audit = load_json(AUDIT_JSON)

    if source.get("data_snapshot_id") != EXPECTED_SNAPSHOT_ID:
        raise ValueError(
            "The source cohort snapshot ID does not match the reviewed ID."
        )
    if source.get("training_approved") is not False:
        raise ValueError("The pending source manifest must remain unchanged.")
    if source.get("quality_gates_passed") is not True:
        raise ValueError("The source quality gates are not recorded as passed.")
    if source.get("operational_forecast_eligible") is not False:
        raise ValueError("Operational eligibility must remain false.")
    if source.get("point_in_time_features_verified") is not False:
        raise ValueError("Point-in-time eligibility must remain false.")
    if source.get("availability_time_utc_verified") is not False:
        raise ValueError("Provider availability must remain unverified.")

    if audit.get("status") != "READY_FOR_OWNER_APPROVAL_REVIEW":
        raise ValueError("The latest integrity audit is not approval-ready.")
    if audit.get("blockers") or audit.get("warnings"):
        raise ValueError("Integrity audit has blockers or warnings.")
    if audit.get("manifest_sha256") != source_manifest_sha:
        raise ValueError("Integrity audit is not bound to the current source manifest.")
    if audit.get("data_snapshot_id") != EXPECTED_SNAPSHOT_ID:
        raise ValueError("Integrity audit snapshot ID differs from the reviewed ID.")

    freeze_manifest_record = freeze.get("cohort_manifest", {})
    if freeze.get("data_snapshot_id") != EXPECTED_SNAPSHOT_ID:
        raise ValueError("Freeze manifest snapshot ID differs from the reviewed ID.")
    if freeze_manifest_record.get("sha256") != source_manifest_sha:
        raise ValueError("Freeze manifest does not bind the source cohort manifest.")
    if freeze.get("integrity_audit", {}).get("sha256") != audit_sha:
        raise ValueError("Freeze manifest does not bind the latest integrity audit.")
    if (
        freeze.get("integrity_audit", {}).get("status")
        != "READY_FOR_OWNER_APPROVAL_REVIEW"
    ):
        raise ValueError(
            "Freeze manifest does not record an approval-ready integrity audit."
        )
    if freeze.get("release_boundary", {}).get("training_approved") is not False:
        raise ValueError(
            "Freeze event must remain an immutable pending-before-approval record."
        )

    summary = audit["summary"]
    expected_summary = {
        "target_rows": EXPECTED_ROWS,
        "feature_rows": 58968,
        "governorates": 27,
        "period_slots": 2184,
        "issue_cycles": 104,
        "ncss_subset_records": 4368,
        "unique_ncss_hashes": 4368,
    }
    for key, expected in expected_summary.items():
        if int(summary.get(key, -1)) != expected:
            raise ValueError(
                f"Approval prerequisite {key} mismatch: {summary.get(key)}"
            )

    for name, record in source.get("outputs", {}).items():
        checked_repo_file(record["path"], record["sha256"])
        path = ROOT / record["path"]
        if path.stat().st_size != int(record.get("bytes", -1)):
            raise ValueError(f"Output size mismatch: {name}")
    for name, record in freeze.get("cohort_outputs", {}).items():
        checked_repo_file(record["path"], record["sha256"])

    cohort_record = source["outputs"]["training_cohort_parquet"]
    cohort_path = checked_repo_file(cohort_record["path"], cohort_record["sha256"])
    cohort = pd.read_parquet(cohort_path)
    if len(cohort) != EXPECTED_ROWS:
        raise ValueError(f"Expected {EXPECTED_ROWS} rows, found {len(cohort)}.")
    if cohort["governorate_code"].astype(str).str.zfill(2).nunique() != 27:
        raise ValueError("The approved cohort no longer contains all 27 governorates.")
    if cohort.duplicated(
        [
            "forecast_origin_utc",
            "period_start_date",
            "period",
            "governorate_code",
            "pollutant",
        ]
    ).any():
        raise ValueError("Duplicate target grain found during approval issuance.")
    if not cohort["value"].notna().all():
        raise ValueError("Missing target values found during approval issuance.")

    target_manifest_path = checked_repo_file(
        source["target_input"]["manifest_path"],
        source["target_input"]["manifest_sha256"],
    )
    target_manifest = load_json(target_manifest_path)
    if (
        target_manifest.get("data_snapshot_id")
        != freeze["target_source"]["snapshot_id"]
    ):
        raise ValueError("CAMS EAC4 supervised-v2 target snapshot differs from freeze.")
    if target_manifest.get("training_label_candidate_rows") != 118368:
        raise ValueError("CAMS EAC4 supervised-v2 label candidate count mismatch.")

    # Preserve the frozen/pending source manifest byte-for-byte. A distinct
    # release-manifest copy records the explicit task-scoped owner approval.
    approved_manifest = dict(source)
    approved_at = datetime.now(timezone.utc).isoformat()
    approved_manifest.update(
        {
            "status": "TRAINING_APPROVED_RESEARCH_EMULATION",
            "training_approved": True,
            "quality_gates_passed": True,
            "release_decision": "OWNER_APPROVED_RESEARCH_EMULATION_TRAINING",
            "training_approval": {
                "approval_scope": TASK,
                "approved_by": "Muhammad Mostafa Saadawy",
                "approved_at_utc": approved_at,
                "approval_reference": (
                    "Explicit user instruction in ChatGPT conversation on 2026-12-10 "
                    "to execute the separate training-approval step for this exact "
                    "frozen NOAA GFS to CAMS EAC4 research-emulation snapshot."
                ),
                "source_pending_manifest_sha256": source_manifest_sha,
                "snapshot_freeze_sha256": freeze_sha,
                "integrity_audit_sha256": audit_sha,
                "scope": "research-only CAMS EAC4 modeled-reanalysis emulation",
            },
        }
    )
    APPROVED_MANIFEST.write_text(
        json.dumps(approved_manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    approved_manifest_sha = sha256_file(APPROVED_MANIFEST)

    approval = {
        "approval_schema_version": "1.0",
        "status": "approved",
        "approved_by": "Muhammad Mostafa Saadawy",
        "approved_at_utc": approved_at,
        "approval_reference": (
            "Explicit user instruction in ChatGPT conversation on 2026-12-10 "
            "to approve research training for the exact frozen NOAA GFS to CAMS "
            "EAC4 emulation cohort. Scope is limited to this task and snapshot."
        ),
        "approved_tasks": [TASK],
        "dataset_manifest_path": str(APPROVED_MANIFEST.relative_to(ROOT)),
        "dataset_manifest_sha256": approved_manifest_sha,
        "data_snapshot_id": EXPECTED_SNAPSHOT_ID,
        "source_cohorts": source["source_cohorts"],
        "feature_set_version": source["feature_set_version"],
        "feature_columns": source["feature_columns"],
        "snapshot_freeze_path": str(FREEZE_MANIFEST.relative_to(ROOT)),
        "snapshot_freeze_sha256": freeze_sha,
        "integrity_audit_path": str(AUDIT_JSON.relative_to(ROOT)),
        "integrity_audit_sha256": audit_sha,
        "source_pending_manifest_path": str(SOURCE_MANIFEST.relative_to(ROOT)),
        "source_pending_manifest_sha256": source_manifest_sha,
        "target_manifest_path": str(target_manifest_path.relative_to(ROOT)),
        "target_manifest_sha256": sha256_file(target_manifest_path),
        "target_data_snapshot_id": target_manifest["data_snapshot_id"],
        "target_label_candidates_sha256": source["target_input"][
            "training_label_candidates_sha256"
        ],
        "training_cohort_sha256": cohort_record["sha256"],
        "training_cohort_rows": EXPECTED_ROWS,
        "training_scope": (
            "Separate research-only emulation experiments for PM2.5 and PM10. "
            "NOAA GFS 0.25-degree archived forecast features predict CAMS EAC4 "
            "modeled-reanalysis governorate-period values over the frozen "
            "2024-01-01 through 2025-12-28 target window."
        ),
        "restrictions": [
            "This approval covers only task noaa_gfs_eac4_emulation_research and the exact data_snapshot_id recorded above.",
            "CAMS EAC4 targets are modeled reanalysis values, not independent ground-station observations.",
            "This is forecast-emulation research, not validated operational air-quality forecasting.",
            "Original historical NOAA GFS provider publication/availability timestamps are not verified.",
            "point_in_time_features_verified remains false; operational_forecast_eligible remains false.",
            "No production deployment, model registry write, ML Gold publication, scheduled inference or health alerts are authorized.",
            "No CHMESR/EEAA or OpenAQ station-truth claim is authorized by this approval.",
            "The earlier EAC4 retrospective approval and CAMS Global Forecast approvals are not reused.",
        ],
    }

    APPROVAL_PATH.write_text(
        json.dumps(approval, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    release_result = evaluate_training_release(TASK, approval_path=APPROVAL_PATH)
    candidate_result = inspect_candidate_manifest(APPROVED_MANIFEST, task=TASK)
    if release_result["status"] != "APPROVED":
        raise RuntimeError(
            "The created approval did not pass the training gate: "
            + json.dumps(release_result, ensure_ascii=False)
        )
    if candidate_result["status"] != "READY_FOR_APPROVAL_REVIEW":
        raise RuntimeError(
            "The approved manifest did not pass preflight: "
            + json.dumps(candidate_result, ensure_ascii=False)
        )

    print(
        json.dumps(
            {
                "approval_status": release_result["status"],
                "task": TASK,
                "approved_by": approval["approved_by"],
                "approved_at_utc": approved_at,
                "data_snapshot_id": EXPECTED_SNAPSHOT_ID,
                "approved_manifest_path": str(APPROVED_MANIFEST.relative_to(ROOT)),
                "approved_manifest_sha256": approved_manifest_sha,
                "live_approval_path": str(APPROVAL_PATH.relative_to(ROOT)),
                "live_approval_sha256": sha256_file(APPROVAL_PATH),
                "snapshot_freeze_sha256": freeze_sha,
                "integrity_audit_sha256": audit_sha,
                "training_cohort_rows": EXPECTED_ROWS,
                "gate_blockers": release_result["blockers"],
                "candidate_manifest_blockers": candidate_result["blockers"],
                "training_executed": False,
                "operational_forecast_eligible": False,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
