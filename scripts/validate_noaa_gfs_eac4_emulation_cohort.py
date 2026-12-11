"""Strict integrity and readiness audit for the NOAA GFS/EAC4 emulation cohort."""

from __future__ import annotations

import hashlib
import json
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
MANIFEST_PATH = ROOT / "data/staging/research/noaa_gfs_eac4_emulation_v1/manifest.json"
EXPECTED_ISSUE_CYCLES = 104
EXPECTED_SLOTS_PER_CYCLE = 21
EXPECTED_FILES_PER_SLOT = 2
EXPECTED_FEATURE_ROWS = EXPECTED_ISSUE_CYCLES * EXPECTED_SLOTS_PER_CYCLE * 27
EXPECTED_PERIOD_SLOTS = EXPECTED_ISSUE_CYCLES * EXPECTED_SLOTS_PER_CYCLE
EXPECTED_TARGET_ROWS = EXPECTED_FEATURE_ROWS * 2
EXPECTED_GOVERNORATE_CODES = {
    "01",
    "02",
    "03",
    "04",
    "11",
    "12",
    "13",
    "14",
    "15",
    "16",
    "17",
    "18",
    "19",
    "21",
    "22",
    "23",
    "24",
    "25",
    "26",
    "27",
    "28",
    "29",
    "31",
    "32",
    "33",
    "34",
    "35",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_repo_path(value: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    resolved = candidate.resolve()
    resolved.relative_to(ROOT.resolve())
    return resolved


def main() -> int:
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(MANIFEST_PATH)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    blockers = []
    warnings = []

    def check(condition: bool, message: str) -> None:
        if not condition:
            blockers.append(message)

    check(
        manifest.get("source_cohorts")
        == ["noaa_gfs_025_forecast", "cams_eac4_reanalysis"],
        "Source cohort list is missing or not in canonical order.",
    )
    check(
        manifest.get("target_semantics") == "modeled_reanalysis_value",
        "Target semantics must remain modeled_reanalysis_value.",
    )
    check(
        manifest.get("training_approved") is False,
        "Training approval must remain pending until the exact snapshot is reviewed.",
    )
    check(
        manifest.get("point_in_time_features_verified") is False,
        "PIT eligibility must remain false for this research emulation.",
    )
    check(
        manifest.get("availability_time_utc_verified") is False,
        "Original provider availability must remain unverified.",
    )
    check(
        manifest.get("operational_forecast_eligible") is False,
        "Operational eligibility must remain false.",
    )
    check(
        manifest.get("forecast_initialization_verified") is True,
        "Forecast initialization lineage is not verified.",
    )
    check(
        manifest.get("forecast_lead_verified") is True,
        "Forecast lead lineage is not verified.",
    )

    outputs = manifest.get("outputs", {})
    for output_name, record in outputs.items():
        try:
            path = safe_repo_path(record["path"])
        except (KeyError, ValueError) as exc:
            blockers.append(f"Unsafe/missing output path for {output_name}: {exc}")
            continue
        if not path.is_file():
            blockers.append(f"Missing output artifact: {output_name} -> {path}")
            continue
        if sha256_file(path) != record.get("sha256"):
            blockers.append(f"Output SHA-256 mismatch: {output_name}")
        if path.stat().st_size != int(record.get("bytes", -1)):
            blockers.append(f"Output byte-size mismatch: {output_name}")

    # Bind the final cohort to the explicitly versioned, cross-year-corrected
    # EAC4 label candidate. The original v1 candidate remains untouched.
    target_input = manifest.get("target_input", {})
    target_manifest_path = safe_repo_path(target_input.get("manifest_path", ""))
    target_labels_path = safe_repo_path(
        target_input.get("training_label_candidates_path", "")
    )
    check(target_manifest_path.is_file(), "Versioned EAC4 target manifest is missing.")
    check(target_labels_path.is_file(), "Versioned EAC4 target labels are missing.")
    if target_manifest_path.is_file():
        check(
            sha256_file(target_manifest_path) == target_input.get("manifest_sha256"),
            "EAC4 target manifest SHA-256 mismatch.",
        )
        target_manifest = json.loads(target_manifest_path.read_text(encoding="utf-8"))
        check(
            target_manifest.get("data_snapshot_id")
            == target_input.get("source_snapshot_id"),
            "EAC4 target snapshot identity mismatch.",
        )
        target_manifest_outputs = target_manifest.get("outputs", {})
        target_label_record = target_manifest_outputs.get(
            "training_label_candidates", {}
        )
        check(
            target_label_record.get("sha256")
            == target_input.get("training_label_candidates_sha256"),
            "EAC4 target-label hash is not bound to its source manifest.",
        )
    if target_labels_path.is_file():
        check(
            sha256_file(target_labels_path)
            == target_input.get("training_label_candidates_sha256"),
            "EAC4 target-label candidate SHA-256 mismatch.",
        )

    ncss_manifest_path = safe_repo_path(outputs["ncss_subset_manifest"]["path"])
    ncss_records = json.loads(ncss_manifest_path.read_text(encoding="utf-8"))
    expected_requests = (
        EXPECTED_ISSUE_CYCLES * EXPECTED_SLOTS_PER_CYCLE * EXPECTED_FILES_PER_SLOT
    )
    check(
        len(ncss_records) == expected_requests,
        f"Expected {expected_requests} NCSS subsets; found {len(ncss_records)}.",
    )

    raw_hashes = set()
    runs = set()
    leads_by_run: dict[str, set[int]] = {}
    subset_groups: dict[tuple[str, int], list[str]] = {}
    model_generations = set()
    for item in ncss_records:
        issue = item.get("forecast_initialization_utc")
        lead = item.get("forecast_lead_hours")
        group = item.get("field_group")
        if not issue or not isinstance(lead, int):
            blockers.append("NCSS subset record is missing run or lead identity.")
            continue
        runs.add(issue)
        leads_by_run.setdefault(issue, set()).add(lead)
        subset_groups.setdefault((issue, lead), []).append(str(group))
        if group not in {"t2m", "wind10m"}:
            blockers.append(f"Unexpected NCSS field group: {group}")
        if item.get("availability_verified") is not False:
            blockers.append(
                "NCSS metadata must not claim provider availability verified."
            )
        if not item.get("model_generation_description"):
            warnings.append(
                f"Model-generation description missing for {issue}/{lead}/{group}."
            )
        else:
            model_generations.add(item["model_generation_description"])

        local_path_value = item.get("local_subset_path")
        local_hash = item.get("local_subset_sha256")
        if not local_path_value or not local_hash:
            blockers.append(
                f"NCSS subset lacks local immutable path/hash: {issue}/{lead}/{group}"
            )
            continue
        try:
            local_path = safe_repo_path(local_path_value)
        except ValueError:
            blockers.append(f"Unsafe NCSS subset path: {local_path_value}")
            continue
        if not local_path.is_file():
            blockers.append(f"Missing downloaded NCSS subset: {local_path_value}")
            continue
        actual_hash = sha256_file(local_path)
        if actual_hash != local_hash or actual_hash != item.get("subset_netcdf_sha256"):
            blockers.append(f"NCSS subset SHA mismatch: {local_path_value}")
        raw_hashes.add(actual_hash)

    check(
        len(runs) == EXPECTED_ISSUE_CYCLES,
        f"Expected {EXPECTED_ISSUE_CYCLES} GFS issue cycles; found {len(runs)}.",
    )
    incomplete_runs = {
        issue: len(leads)
        for issue, leads in leads_by_run.items()
        if len(leads) != EXPECTED_SLOTS_PER_CYCLE
    }
    check(
        not incomplete_runs,
        f"Incomplete 21-lead issue cycles found: {list(incomplete_runs.items())[:5]}",
    )
    check(
        len(raw_hashes) == expected_requests,
        f"Expected {expected_requests} distinct NCSS response hashes; found {len(raw_hashes)}.",
    )
    check(
        len(subset_groups) == EXPECTED_PERIOD_SLOTS,
        f"Expected {EXPECTED_PERIOD_SLOTS} unique run/lead pairs; found {len(subset_groups)}.",
    )
    bad_subset_groups = {
        key: groups
        for key, groups in subset_groups.items()
        if sorted(groups) != ["t2m", "wind10m"]
    }
    check(
        not bad_subset_groups,
        f"Run/lead pairs missing exactly one t2m and one wind10m subset: {list(bad_subset_groups.items())[:5]}",
    )
    check(
        manifest.get("temporal_scope", {}).get("selected_issue_hour_counts")
        == {"0": 103, "18": 1},
        "Expected the documented 103x00Z and 1x18Z issue-cycle selection.",
    )

    feature_path = safe_repo_path(
        outputs["governorate_period_features_parquet"]["path"]
    )
    cohort_path = safe_repo_path(outputs["training_cohort_parquet"]["path"])
    features = pd.read_parquet(feature_path)
    cohort = pd.read_parquet(cohort_path)

    check(
        len(features) == EXPECTED_FEATURE_ROWS,
        f"Expected {EXPECTED_FEATURE_ROWS} governorate feature rows; found {len(features)}.",
    )
    check(
        len(cohort) == EXPECTED_TARGET_ROWS,
        f"Expected {EXPECTED_TARGET_ROWS} target rows; found {len(cohort)}.",
    )
    check(
        features["forecast_origin_utc"].nunique() == EXPECTED_ISSUE_CYCLES,
        "Feature table issue-cycle count is not 104.",
    )
    features["governorate_code"] = features["governorate_code"].astype(str).str.zfill(2)
    features["period_start_date"] = pd.to_datetime(
        features["period_start_date"], errors="raise"
    ).dt.strftime("%Y-%m-%d")
    expected_dates = {
        value.strftime("%Y-%m-%d")
        for value in pd.date_range("2024-01-01", "2025-12-28", freq="D")
    }
    actual_dates = set(features["period_start_date"].unique())
    check(
        actual_dates == expected_dates,
        "Feature coverage has missing or unexpected target dates in the 104-week window.",
    )
    period_counts_by_date = features.groupby("period_start_date")["period"].nunique()
    check(
        bool((period_counts_by_date == 3).all()) and len(period_counts_by_date) == 728,
        "Each of the 728 dates must contain exactly morning, midday and evening_night periods.",
    )
    gov_counts_by_period = features.groupby(["period_start_date", "period"])[
        "governorate_code"
    ].nunique()
    check(
        bool((gov_counts_by_period == 27).all())
        and len(gov_counts_by_period) == EXPECTED_PERIOD_SLOTS,
        "One or more governorate-period feature slots lack full 27-governorate coverage.",
    )
    slots_by_issue = features.groupby("forecast_origin_utc").apply(
        lambda frame: frame[["period_start_date", "period"]].drop_duplicates().shape[0],
        include_groups=False,
    )
    rows_by_issue = features.groupby("forecast_origin_utc").size()
    check(
        bool((slots_by_issue == EXPECTED_SLOTS_PER_CYCLE).all()),
        "One or more GFS issue cycles do not contain exactly 21 target-period slots.",
    )
    check(
        bool((rows_by_issue == EXPECTED_SLOTS_PER_CYCLE * 27).all()),
        "One or more GFS issue cycles do not contain 567 governorate-period feature rows.",
    )
    if "spatial_coverage_ratio" in features.columns:
        feature_coverage = pd.to_numeric(
            features["spatial_coverage_ratio"], errors="coerce"
        )
        check(
            bool(np.isfinite(feature_coverage.to_numpy(dtype=float)).all())
            and float(feature_coverage.min()) >= 0.995,
            "One or more feature rows have incomplete/non-finite spatial coverage.",
        )
    check(
        cohort["governorate_code"].nunique() == 27,
        "Cohort does not span 27 governorates.",
    )
    check(
        set(cohort["governorate_code"].astype(str).str.zfill(2).unique())
        == EXPECTED_GOVERNORATE_CODES,
        "Cohort CAPMAS governorate codes are incomplete or unexpected.",
    )
    check(
        set(cohort["pollutant"].unique()) == {"PM25", "PM10"},
        "PM2.5 and PM10 targets are not both present.",
    )
    check(
        set(cohort["dataset_split"].unique()) == {"train", "validation", "test"},
        "Chronological train/validation/test partitions are incomplete.",
    )
    target_grain = [
        "forecast_origin_utc",
        "period_start_date",
        "period",
        "governorate_code",
        "pollutant",
    ]
    check(
        not cohort.duplicated(target_grain).any(),
        "Duplicate target row grain detected.",
    )
    actual_period_slots = (
        cohort[["period_start_date", "period"]].drop_duplicates().shape[0]
    )
    check(
        actual_period_slots == EXPECTED_PERIOD_SLOTS,
        f"Expected {EXPECTED_PERIOD_SLOTS} target period slots; found {actual_period_slots}.",
    )

    # Every feature row must have exactly two target rows (PM25 and PM10).
    feature_key_columns = [
        "forecast_origin_utc",
        "period_start_date",
        "period",
        "governorate_code",
    ]
    check(
        set(feature_key_columns).issubset(features.columns),
        "Governorate feature table lacks its canonical period/governorate keys.",
    )
    check(
        not features.duplicated(feature_key_columns).any(),
        "Duplicate GFS governorate-period feature grain detected.",
    )
    if set(feature_key_columns).issubset(features.columns):
        expected_keys = features[feature_key_columns].copy()
        expected_keys["governorate_code"] = (
            expected_keys["governorate_code"].astype(str).str.zfill(2)
        )
        expected_keys = expected_keys.drop_duplicates()
        expected_keys["join_key"] = 1
        pollutants = pd.DataFrame({"pollutant": ["PM25", "PM10"], "join_key": [1, 1]})
        expected_targets = expected_keys.merge(pollutants, on="join_key").drop(
            columns="join_key"
        )
        actual_targets = cohort[target_grain].copy()
        actual_targets["governorate_code"] = (
            actual_targets["governorate_code"].astype(str).str.zfill(2)
        )
        compare = expected_targets.merge(
            actual_targets.drop_duplicates(),
            on=target_grain,
            how="outer",
            indicator=True,
        )
        check(
            len(expected_targets) == EXPECTED_TARGET_ROWS,
            f"Feature keys imply {len(expected_targets)} target rows, expected {EXPECTED_TARGET_ROWS}.",
        )
        check(
            bool((compare["_merge"] == "both").all())
            and len(compare) == EXPECTED_TARGET_ROWS,
            "Target cohort has missing or unexpected feature/governorate/period/pollutant combinations.",
        )

    check("value" in cohort.columns, "Target concentration column 'value' is missing.")
    if "value" in cohort.columns:
        target_values = pd.to_numeric(cohort["value"], errors="coerce")
        check(
            bool(np.isfinite(target_values.to_numpy(dtype=float)).all()),
            "Target concentration values contain null or non-finite values.",
        )
        pollutant_wide = cohort.pivot(
            index=[
                "forecast_origin_utc",
                "period_start_date",
                "period",
                "governorate_code",
            ],
            columns="pollutant",
            values="value",
        )
        check(
            set(pollutant_wide.columns) == {"PM25", "PM10"},
            "Each feature key must contain both PM25 and PM10 target values.",
        )
        if {"PM25", "PM10"}.issubset(pollutant_wide.columns):
            check(
                bool((pollutant_wide["PM10"] >= pollutant_wide["PM25"]).all()),
                "Cross-pollutant PM10 >= PM25 target ordering failed.",
            )

    feature_columns = manifest["feature_columns"]
    finite = bool(np.isfinite(cohort[feature_columns].to_numpy(dtype=float)).all())
    check(finite, "Non-finite model features found.")
    lead = pd.to_numeric(cohort["forecast_lead_hours"], errors="raise")
    check(
        int(lead.min()) > 0 and int(lead.max()) <= 186,
        "Forecast lead range must be positive and no greater than 186h.",
    )
    check(
        bool((lead % 3 == 0).all()),
        "Forecast leads are not all aligned to the native 3-hour GFS cadence.",
    )
    origin = pd.to_datetime(cohort["forecast_origin_utc"], utc=True, errors="raise")
    valid = pd.to_datetime(cohort["forecast_valid_time_utc"], utc=True, errors="raise")
    actual_lead = (valid - origin).dt.total_seconds() / 3600
    check(
        bool(np.allclose(actual_lead.to_numpy(), lead.to_numpy(), atol=1e-9)),
        "Forecast lead does not equal valid time minus initialization.",
    )
    check(
        not cohort["point_in_time_eligible"].astype(bool).any(),
        "Some rows were incorrectly marked point-in-time eligible.",
    )
    lineage_columns = [
        "gfs_t2m_subset_sha256",
        "gfs_wind10m_subset_sha256",
        "gfs_t2m_retrieved_at_utc",
        "gfs_wind10m_retrieved_at_utc",
        "gfs_t2m_source_file_id",
        "gfs_wind10m_source_file_id",
        "gfs_model_generation_description",
    ]
    for column in lineage_columns:
        check(
            column in cohort.columns and cohort[column].notna().all(),
            f"Missing row-level GFS source lineage: {column}",
        )
    check(
        not cohort["availability_verified"].astype(bool).any(),
        "Some GFS rows incorrectly claim provider availability was verified.",
    )

    subset_lookup = {
        (
            item.get("forecast_initialization_utc"),
            int(item.get("forecast_lead_hours", -1)),
            item.get("field_group"),
        ): item.get("subset_netcdf_sha256")
        for item in ncss_records
    }
    for row in (
        cohort[
            [
                "forecast_origin_utc",
                "forecast_lead_hours",
                "gfs_t2m_subset_sha256",
                "gfs_wind10m_subset_sha256",
            ]
        ]
        .drop_duplicates()
        .itertuples(index=False, name=None)
    ):
        issue, row_lead, t2m_sha, wind_sha = row
        check(
            subset_lookup.get((issue, int(row_lead), "t2m")) == t2m_sha,
            f"Row-level 2m temperature hash is not bound to the NCSS manifest: {issue}/{row_lead}",
        )
        check(
            subset_lookup.get((issue, int(row_lead), "wind10m")) == wind_sha,
            f"Row-level wind hash is not bound to the NCSS manifest: {issue}/{row_lead}",
        )

    split_rows = {
        str(key): int(value)
        for key, value in cohort.groupby("dataset_split").size().items()
    }
    split_origins = {
        str(key): int(value)
        for key, value in cohort.groupby("dataset_split")["forecast_origin_utc"]
        .nunique()
        .items()
    }
    weights = pd.read_parquet(outputs["spatial_weights_parquet"]["path"])
    coverage = weights.groupby("governorate_code")["spatial_coverage_ratio"].first()
    check(
        len(coverage) == 27,
        "Spatial coverage evidence missing for one or more governorates.",
    )
    check(
        float(coverage.min()) >= 0.995,
        f"Spatial coverage below threshold: {float(coverage.min()):.6f}",
    )

    output = {
        "audit": "noaa_gfs_eac4_emulation_cohort_integrity",
        "manifest_path": str(MANIFEST_PATH.relative_to(ROOT)),
        "manifest_sha256": sha256_file(MANIFEST_PATH),
        "data_snapshot_id": manifest.get("data_snapshot_id"),
        "status": "READY_FOR_OWNER_APPROVAL_REVIEW" if not blockers else "BLOCKED",
        "blockers": blockers,
        "warnings": warnings,
        "summary": {
            "ncss_subset_records": len(ncss_records),
            "unique_ncss_hashes": len(raw_hashes),
            "issue_cycles": len(runs),
            "issue_cycles_with_21_leads": len(incomplete_runs) == 0,
            "distinct_model_generation_descriptions": len(model_generations),
            "feature_rows": len(features),
            "target_rows": len(cohort),
            "rows_by_pollutant": {
                str(key): int(value)
                for key, value in cohort.groupby("pollutant").size().items()
            },
            "rows_by_split": split_rows,
            "issue_cycles_by_split": split_origins,
            "governorates": int(cohort["governorate_code"].nunique()),
            "period_slots": int(
                cohort[["period_start_date", "period"]].drop_duplicates().shape[0]
            ),
            "feature_count": len(feature_columns),
            "all_features_finite": finite,
            "forecast_lead_hours": [int(lead.min()), int(lead.max())],
            "selected_issue_hour_counts": {
                str(key): int(value)
                for key, value in cohort["forecast_origin_utc"]
                .drop_duplicates()
                .astype(str)
                .str[11:13]
                .value_counts()
                .sort_index()
                .items()
            },
            "spatial_coverage_min": float(coverage.min()),
            "spatial_coverage_max": float(coverage.max()),
            "training_approved": manifest.get("training_approved"),
            "operational_forecast_eligible": manifest.get(
                "operational_forecast_eligible"
            ),
            "point_in_time_features_verified": manifest.get(
                "point_in_time_features_verified"
            ),
        },
        "training_task": "noaa_gfs_eac4_emulation_research",
        "next_action": (
            "Review this exact manifest hash and source semantics, then approve the "
            "separate research-emulation task. No existing EAC4 approval is reused."
            if not blockers
            else "Resolve the listed integrity blockers before requesting training approval."
        ),
    }
    report_json = (
        ROOT / "docs/reports/NOAA_GFS_EAC4_EMULATION_COHORT_READINESS_2026-12-10.json"
    )
    report_md = (
        ROOT / "docs/reports/NOAA_GFS_EAC4_EMULATION_COHORT_READINESS_2026-12-10.md"
    )
    report_json.write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lines = [
        "# NOAA GFS to CAMS EAC4 Emulation Cohort Readiness",
        "",
        f"Decision: {output['status']}",
        "",
        f"Snapshot: {output['data_snapshot_id']}",
        f"Manifest SHA-256: {output['manifest_sha256']}",
        f"NCSS subsets: {output['summary']['ncss_subset_records']}",
        f"Forecast issue cycles: {output['summary']['issue_cycles']}",
        f"Governorate feature rows: {output['summary']['feature_rows']}",
        f"Training target rows: {output['summary']['target_rows']}",
        f"Split rows: {json.dumps(split_rows)}",
        f"Split issue cycles: {json.dumps(split_origins)}",
        f"Spatial coverage: {output['summary']['spatial_coverage_min']:.6f} to {output['summary']['spatial_coverage_max']:.6f}",
        "Target semantics: CAMS EAC4 modeled reanalysis, not station observations.",
        "PIT availability: not verified; operational eligibility remains false.",
        "",
        "## Blockers",
        "",
    ]
    lines.extend([f"- {item}" for item in blockers] or ["- None."])
    lines.extend(["", "## Warnings", ""])
    lines.extend([f"- {item}" for item in warnings] or ["- None."])
    lines.extend(
        [
            "",
            "## Training boundary",
            "",
            "The exact frozen cohort requires a separate owner approval for "
            "noaa_gfs_eac4_emulation_research. The existing EAC4 retrospective "
            "approval does not authorize this new feature cohort. This approval "
            "does not establish operational point-in-time eligibility.",
        ]
    )
    report_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(output, indent=2, ensure_ascii=False))
    print(f"Wrote {report_md.relative_to(ROOT)}")
    return 0 if not blockers else 2


if __name__ == "__main__":
    raise SystemExit(main())
