"""Create a pending owner-review record for the exact frozen GFS/EAC4 cohort.

Never creates or approves the live release file. The output is a review-only
draft with hashes and schema populated from the finished dataset manifest.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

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
MANIFEST = ROOT / "data/staging/research/noaa_gfs_eac4_emulation_v1/manifest.json"
TEMPLATE = (
    ROOT
    / "07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.template.json"
)
REVIEW_OUTPUT = (
    ROOT
    / "07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.review.json"
)
LIVE_APPROVAL = (
    ROOT / "07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.json"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    if not MANIFEST.is_file():
        raise FileNotFoundError(MANIFEST)
    if LIVE_APPROVAL.exists():
        raise FileExistsError(
            "A live task-scoped approval already exists; refusing to overwrite it."
        )
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("status") != "RESEARCH_COHORT_PENDING_OWNER_APPROVAL":
        raise ValueError("Manifest is not the expected pending full-cohort release.")
    if manifest.get("training_approved") is not False:
        raise ValueError("The manifest must remain pending before owner approval.")
    if manifest.get("operational_forecast_eligible") is not False:
        raise ValueError("Operational eligibility must remain false.")
    if manifest.get("point_in_time_features_verified") is not False:
        raise ValueError("Point-in-time qualification must remain false.")
    if manifest.get("availability_time_utc_verified") is not False:
        raise ValueError("Original provider availability must remain unverified.")
    if manifest.get("row_summary", {}).get("issue_cycles") != 104:
        raise ValueError("Full 104-cycle historical cohort is not present.")
    if manifest.get("row_summary", {}).get("governorates") != 27:
        raise ValueError("The cohort does not cover all 27 governorates.")

    for record in manifest.get("outputs", {}).values():
        path = Path(record["path"])
        if not path.is_absolute():
            path = ROOT / path
        if not path.is_file() or sha256_file(path) != record.get("sha256"):
            raise ValueError(f"Output artifact failed hash verification: {path}")

    draft = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    draft.update(
        {
            "status": "pending",
            "approved_by": None,
            "approved_at_utc": None,
            "approval_reference": None,
            "approved_tasks": ["noaa_gfs_eac4_emulation_research"],
            "dataset_manifest_path": str(MANIFEST.relative_to(ROOT)),
            "dataset_manifest_sha256": sha256_file(MANIFEST),
            "data_snapshot_id": manifest["data_snapshot_id"],
            "source_cohorts": manifest["source_cohorts"],
            "feature_set_version": manifest["feature_set_version"],
            "feature_columns": manifest["feature_columns"],
            "note": (
                "PENDING OWNER REVIEW ONLY. This binds a possible research training "
                "approval to the exact GFS/EAC4 emulation cohort bytes. Targets are "
                "CAMS EAC4 modeled-reanalysis values, not station observations. "
                "Historical GFS provider availability is not proven; PIT and "
                "operational eligibility remain false. Do not copy this draft into "
                "the live approval path until the owner explicitly signs this exact "
                "snapshot and manifest hash."
            ),
        }
    )
    REVIEW_OUTPUT.write_text(
        json.dumps(draft, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "review_file": str(REVIEW_OUTPUT.relative_to(ROOT)),
                "status": draft["status"],
                "dataset_manifest_sha256": draft["dataset_manifest_sha256"],
                "data_snapshot_id": draft["data_snapshot_id"],
                "feature_count": len(draft["feature_columns"]),
                "approved_tasks": draft["approved_tasks"],
                "live_approval_created": False,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
