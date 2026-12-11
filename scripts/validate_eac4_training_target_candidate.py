"""Validate the staged EAC4 label cohort without fitting a model or mutating source data."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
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
COHORT = ROOT / "data/staging/research/cams_eac4_reanalysis_supervised_v1"
MANIFEST_PATH = COHORT / "manifest.json"
REPORT_PATH = ROOT / "docs/reports/ML_TRAINING_PREPARATION_VALIDATION_2026-12-10.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    paired_path = COHORT / manifest["outputs"]["paired_periods_all"]
    long_path = COHORT / manifest["outputs"]["targets_long_all"]
    eligible_path = COHORT / manifest["outputs"]["training_label_candidates"]
    paired = pd.read_parquet(paired_path)
    long = pd.read_parquet(long_path)
    eligible = pd.read_parquet(eligible_path)

    blockers = []
    checks = {}
    checks["input_sha256_match"] = True
    for year, sources in manifest["input_files"].items():
        for source_name, detail in sources.items():
            path = ROOT / detail["path"]
            matched = path.is_file() and sha256(path) == detail["sha256"]
            checks[f"input_sha256_{year}_{source_name}"] = bool(matched)
            if not matched:
                blockers.append(
                    f"Input checksum mismatch or missing file: {detail['path']}"
                )
                checks["input_sha256_match"] = False

    keys = [
        "year",
        "governorate_code",
        "governorate_name",
        "period_start_date",
        "period",
    ]
    checks["paired_key_unique"] = not bool(paired.duplicated(keys).any())
    checks["expected_governorate_count_27"] = (
        int(paired["governorate_code"].nunique()) == 27
    )
    checks["expected_years_2024_2025"] = sorted(
        paired["year"].astype(int).unique().tolist()
    ) == [2024, 2025]
    checks["paired_rows_match_manifest"] = (
        len(paired) == manifest["paired_period_rows_all"]
    )
    checks["complete_rows_match_manifest"] = (
        int(paired["paired_complete"].sum()) == manifest["paired_complete_period_rows"]
    )
    checks["incomplete_rows_match_manifest"] = (
        int((~paired["paired_complete"]).sum())
        == manifest["paired_incomplete_period_rows"]
    )
    checks["complete_target_candidates_match_manifest"] = (
        len(eligible) == manifest["training_label_candidate_rows"]
    )
    checks["two_pollutants_per_complete_period"] = (
        len(eligible) == int(paired["paired_complete"].sum()) * 2
    )
    checks["long_targets_two_rows_per_paired_period"] = len(long) == len(paired) * 2
    checks["target_pollutants_exactly_pm25_pm10"] = set(long["pollutant"].unique()) == {
        "PM25",
        "PM10",
    }
    checks["all_eligible_rows_marked_complete"] = bool(
        eligible["paired_complete"].all()
    )
    checks["all_eligible_rows_pass_cross_pollutant_order"] = bool(
        eligible["training_label_eligible"].all()
    )
    checks["finite_eligible_targets"] = bool(
        np.isfinite(pd.to_numeric(eligible["value"], errors="coerce")).all()
    )
    checks["no_duplicate_long_target_identity"] = not bool(
        long.duplicated(keys + ["pollutant"]).any()
    )
    checks["source_semantics_preserved"] = set(long["target_semantics"].unique()) == {
        "modeled_reanalysis_value"
    }
    checks["no_availability_or_forecast_origin_claims"] = bool(
        long["availability_time_utc"].isna().all()
        and long["forecast_origin_utc"].isna().all()
    )

    for name, result in checks.items():
        if not result:
            blockers.append(f"Failed data-quality check: {name}")

    outputs = {}
    for label, path in (
        ("paired_periods_all", paired_path),
        ("targets_long_all", long_path),
        ("training_label_candidates", eligible_path),
    ):
        outputs[label] = {
            "path": str(path.relative_to(ROOT)),
            "rows": int(
                {
                    "paired_periods_all": len(paired),
                    "targets_long_all": len(long),
                    "training_label_candidates": len(eligible),
                }[label]
            ),
            "bytes": int(path.stat().st_size),
            "sha256": sha256(path),
        }

    release_blockers = [
        "The manifest status is RESEARCH_ONLY_NOT_TRAINING_APPROVED.",
        "This cohort contains modeled EAC4 reanalysis labels, not ground-monitor observations.",
        "No feature matrix or feature_columns contract is attached to this target-only cohort.",
        "availability_time_utc and forecast_origin_utc are null; this cannot support point-in-time operational forecasting.",
        "No human source-owner / data-owner training release approval exists.",
        "The seven-day operational forecast still lacks qualified historical forecast vintages and lead-specific coverage.",
        "AQI and severity standard selection remains pending approval.",
    ]
    report = {
        "report_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": manifest["dataset_name"],
        "source_cohort": "cams_eac4_reanalysis",
        "source_semantics": manifest["source_semantics"],
        "manifest_status": manifest["status"],
        "row_summary": {
            "paired_period_rows": int(len(paired)),
            "paired_complete_period_rows": int(paired["paired_complete"].sum()),
            "paired_incomplete_period_rows": int((~paired["paired_complete"]).sum()),
            "target_rows_all": int(len(long)),
            "eligible_target_rows": int(len(eligible)),
            "eligible_rows_by_pollutant": {
                str(k): int(v) for k, v in eligible.groupby("pollutant").size().items()
            },
            "governorates": int(paired["governorate_code"].nunique()),
            "years": sorted(paired["year"].astype(int).unique().tolist()),
        },
        "quality_checks": checks,
        "quality_status": "PASS" if not blockers else "FAIL",
        "quality_blockers": blockers,
        "output_artifacts": outputs,
        "feature_readiness": "NOT_BUILT",
        "training_authorized": False,
        "operational_forecast_training_authorized": False,
        "training_release_blockers": release_blockers,
        "decision": (
            "Target cohort passes its file, row-count, identity, completeness, cross-pollutant, "
            "and lineage checks. It is a research-only modeled-reanalysis label cohort, not a "
            "feature-ready or operational-forecast training dataset."
        ),
    }
    REPORT_PATH.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["quality_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
