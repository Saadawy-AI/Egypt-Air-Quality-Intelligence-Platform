"""Create a versioned CAMS EAC4 target set with the 2024-12-31 night boundary fixed.

The boundary is reconstructed only from existing native 3-hourly EAC4
governorate aggregates for 2024-12-31 18/21 UTC and 2025-01-01 00/03 UTC.
No imputation or temporal interpolation is performed; v1 files are untouched.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ml.evaluation.build_eac4_reanalysis_supervised_dataset import to_long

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
RESEARCH = ROOT / "data" / "staging" / "research"
BASE = RESEARCH / "cams_eac4_reanalysis_supervised_v1"
OUTPUT = RESEARCH / "cams_eac4_reanalysis_supervised_v2"
PATCH_ID = "eac4_cross_year_night_boundary_2024-12-31_v1"
PATCH_DATE = "2024-12-31"
PATCH_PERIOD = "evening_night"
TZ = ZoneInfo("Africa/Cairo")
EXPECTED_GOVERNORATES = {
    1,
    2,
    3,
    4,
    11,
    12,
    13,
    14,
    15,
    16,
    17,
    18,
    19,
    21,
    22,
    23,
    24,
    25,
    26,
    27,
    28,
    29,
    31,
    32,
    33,
    34,
    35,
}
SOURCE_FILES = {
    "PM25_2024": RESEARCH
    / "cams_eac4_full_year_2024"
    / "governorate_pm25_3hourly_all_months_leap_corrected.csv",
    "PM25_2025": RESEARCH
    / "cams_eac4_full_year_2025"
    / "governorate_pm25_3hourly_all_months.csv",
    "PM10_2024": RESEARCH
    / "cams_eac4_pm10_full_year_2024"
    / "governorate_pm10_3hourly_all_months_leap_corrected.csv",
    "PM10_2025": RESEARCH
    / "cams_eac4_pm10_full_year_2025"
    / "governorate_pm10_3hourly_all_months.csv",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def expected_boundary_times() -> pd.DatetimeIndex:
    start_local = datetime.combine(date(2024, 12, 31), time(18), tzinfo=TZ)
    end_local = datetime.combine(date(2025, 1, 1), time(6), tzinfo=TZ)
    start_utc = pd.Timestamp(start_local).tz_convert("UTC")
    end_utc = pd.Timestamp(end_local).tz_convert("UTC")
    first = start_utc.ceil("3h")
    return pd.date_range(first, end_utc, freq="3h", inclusive="left")


def load_native_samples(variable: str) -> tuple[pd.DataFrame, dict]:
    if variable not in {"pm25", "pm10"}:
        raise ValueError(variable)
    frames = []
    for year in (2024, 2025):
        key = f"{variable.upper()}_{year}"
        path = SOURCE_FILES[key]
        if not path.is_file():
            raise FileNotFoundError(path)
        frame = pd.read_csv(path)
        required = {
            "valid_time",
            "governorate_code",
            "governorate_name",
            "spatial_coverage_ratio",
            f"{variable}_ug_m3",
        }
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"{path} missing columns: {sorted(missing)}")
        frame["valid_time"] = pd.to_datetime(
            frame["valid_time"], utc=True, errors="raise"
        )
        frame["governorate_code"] = pd.to_numeric(
            frame["governorate_code"], errors="raise"
        ).astype(int)
        frames.append(frame)
    combined = pd.concat(frames, ignore_index=True)
    if combined.duplicated(["governorate_code", "valid_time"]).any():
        raise ValueError(f"Duplicate native governorate/time rows for {variable}")
    return combined, {
        "2024": {
            "path": str(SOURCE_FILES[f"{variable.upper()}_2024"].relative_to(ROOT)),
            "sha256": sha256_file(SOURCE_FILES[f"{variable.upper()}_2024"]),
        },
        "2025": {
            "path": str(SOURCE_FILES[f"{variable.upper()}_2025"].relative_to(ROOT)),
            "sha256": sha256_file(SOURCE_FILES[f"{variable.upper()}_2025"]),
        },
    }


def derive_boundary_mean(variable: str, expected_times: pd.DatetimeIndex):
    combined, source_inventory = load_native_samples(variable)
    selected = combined[combined["valid_time"].isin(expected_times)].copy()
    codes = set(selected["governorate_code"].unique())
    if codes != EXPECTED_GOVERNORATES:
        raise ValueError(f"{variable}: governorate coverage mismatch: {sorted(codes)}")
    if len(selected) != len(EXPECTED_GOVERNORATES) * len(expected_times):
        raise ValueError(
            f"{variable}: expected {27 * len(expected_times)} rows; found {len(selected)}"
        )
    per_time = selected.groupby("valid_time").size()
    if not (per_time == 27).all() or set(per_time.index) != set(expected_times):
        raise ValueError(f"{variable}: one or more expected UTC timestamps are missing")
    if selected.duplicated(["governorate_code", "valid_time"]).any():
        raise ValueError(f"{variable}: duplicate rows in boundary period")
    values = pd.to_numeric(selected[f"{variable}_ug_m3"], errors="coerce")
    if not np.isfinite(values.to_numpy(dtype=float)).all():
        raise ValueError(f"{variable}: non-finite native concentration in boundary")
    coverage = pd.to_numeric(selected["spatial_coverage_ratio"], errors="coerce")
    if coverage.isna().any() or float(coverage.min()) < 0.995:
        raise ValueError(f"{variable}: native spatial coverage below 99.5%")
    counts = selected.groupby("governorate_code")["valid_time"].nunique()
    if not (counts == len(expected_times)).all():
        raise ValueError(
            f"{variable}: incomplete native temporal coverage by governorate"
        )
    means = selected.groupby("governorate_code")[f"{variable}_ug_m3"].mean()
    if len(means) != 27 or means.isna().any():
        raise ValueError(f"{variable}: incomplete governorate means")
    return means, {
        "source_files": source_inventory,
        "native_rows": int(len(selected)),
        "native_times_utc": [
            x.isoformat().replace("+00:00", "Z") for x in expected_times
        ],
        "spatial_coverage_min": float(coverage.min()),
        "spatial_coverage_max": float(coverage.max()),
        "samples_per_governorate": int(len(expected_times)),
    }


def main() -> int:
    base_manifest_path = BASE / "manifest.json"
    paired_path = BASE / "paired_periods_all.parquet"
    if not base_manifest_path.is_file() or not paired_path.is_file():
        raise FileNotFoundError("The v1 supervised EAC4 dataset is incomplete")
    base_manifest = json.loads(base_manifest_path.read_text(encoding="utf-8"))
    base_manifest_sha = sha256_file(base_manifest_path)

    expected_times = expected_boundary_times()
    if len(expected_times) != 4:
        raise AssertionError(
            f"Expected exactly four native samples; found {len(expected_times)}"
        )
    expected_codes = {
        "2024-12-31T18:00:00Z",
        "2024-12-31T21:00:00Z",
        "2025-01-01T00:00:00Z",
        "2025-01-01T03:00:00Z",
    }
    actual_codes = {x.isoformat().replace("+00:00", "Z") for x in expected_times}
    if actual_codes != expected_codes:
        raise AssertionError(f"Unexpected period sample timestamps: {actual_codes}")

    pm25_means, pm25_audit = derive_boundary_mean("pm25", expected_times)
    pm10_means, pm10_audit = derive_boundary_mean("pm10", expected_times)
    if set(pm25_means.index) != set(pm10_means.index):
        raise ValueError("PM2.5/PM10 boundary governorates are not paired")
    if not bool((pm10_means >= pm25_means).all()):
        bad = pm10_means < pm25_means
        raise ValueError(
            f"Cross-pollutant order failed for governorates: "
            f"{list(pm10_means[bad].index)}"
        )

    paired = pd.read_parquet(paired_path)
    paired["governorate_code"] = pd.to_numeric(
        paired["governorate_code"], errors="raise"
    ).astype(int)
    paired["period_start_date"] = pd.to_datetime(
        paired["period_start_date"], errors="raise"
    ).dt.strftime("%Y-%m-%d")
    mask = (
        (paired["year"].astype(int) == 2024)
        & (paired["period_start_date"] == PATCH_DATE)
        & (paired["period"] == PATCH_PERIOD)
    )
    boundary = paired.loc[mask]
    if (
        len(boundary) != 27
        or set(boundary["governorate_code"]) != EXPECTED_GOVERNORATES
    ):
        raise ValueError(
            f"Expected 27 existing incomplete v1 boundary rows; found {len(boundary)}"
        )
    if boundary["paired_complete"].astype(bool).any():
        raise ValueError("The v1 boundary is unexpectedly already complete")

    pm25_input_hash = hashlib.sha256(
        json.dumps(pm25_audit["source_files"], sort_keys=True).encode()
    ).hexdigest()
    pm10_input_hash = hashlib.sha256(
        json.dumps(pm10_audit["source_files"], sort_keys=True).encode()
    ).hexdigest()

    for idx, row in boundary.iterrows():
        gov = int(row["governorate_code"])
        paired.at[idx, "pm25_value_ug_m3"] = float(pm25_means.loc[gov])
        paired.at[idx, "pm25_sample_count"] = 4
        paired.at[idx, "pm25_expected_samples"] = 4
        paired.at[idx, "pm25_is_complete"] = True
        paired.at[idx, "pm25_missing_samples"] = 0
        paired.at[idx, "pm10_value_ug_m3"] = float(pm10_means.loc[gov])
        paired.at[idx, "pm10_sample_count"] = 4
        paired.at[idx, "pm10_expected_samples"] = 4
        paired.at[idx, "pm10_is_complete"] = True
        paired.at[idx, "pm10_missing_samples"] = 0
        paired.at[idx, "paired_complete"] = True
        paired.at[idx, "pm25_coverage_ratio"] = 1.0
        paired.at[idx, "pm10_coverage_ratio"] = 1.0
        paired.at[idx, "cross_pollutant_order_valid"] = True
        paired.at[idx, "training_label_eligible"] = True

    paired["boundary_patch_id"] = ""
    paired["boundary_patch_source_pm25_hash"] = ""
    paired["boundary_patch_source_pm10_hash"] = ""
    paired["boundary_patch_native_times_utc"] = ""
    paired.loc[mask, "boundary_patch_id"] = PATCH_ID
    paired.loc[mask, "boundary_patch_source_pm25_hash"] = pm25_input_hash
    paired.loc[mask, "boundary_patch_source_pm10_hash"] = pm10_input_hash
    paired.loc[mask, "boundary_patch_native_times_utc"] = ";".join(sorted(actual_codes))

    if paired.duplicated(
        [
            "year",
            "governorate_code",
            "governorate_name",
            "period_start_date",
            "period",
        ]
    ).any():
        raise ValueError("Duplicate paired-period grain after boundary repair")
    patched_rows = paired.loc[mask]
    if (
        len(patched_rows) != 27
        or not patched_rows["training_label_eligible"].astype(bool).all()
    ):
        raise ValueError(
            "Boundary repair did not qualify all 27 paired governorate rows"
        )

    long = to_long(paired.copy())
    long["boundary_patch_id"] = ""
    long["boundary_patch_source_pm25_hash"] = ""
    long["boundary_patch_source_pm10_hash"] = ""
    long["boundary_patch_native_times_utc"] = ""
    long_mask = (
        (long["period_start_date"].astype(str) == PATCH_DATE)
        & (long["period"] == PATCH_PERIOD)
        & (long["year"].astype(int) == 2024)
    )
    long.loc[long_mask, "boundary_patch_id"] = PATCH_ID
    long.loc[long_mask, "boundary_patch_source_pm25_hash"] = pm25_input_hash
    long.loc[long_mask, "boundary_patch_source_pm10_hash"] = pm10_input_hash
    long.loc[long_mask, "boundary_patch_native_times_utc"] = ";".join(
        sorted(actual_codes)
    )
    eligible = long[long["training_label_eligible"].astype(bool)].copy()

    expected_patch_rows = 54
    if int(long_mask.sum()) != expected_patch_rows:
        raise AssertionError(
            f"Expected 54 pollutant patch rows; found {int(long_mask.sum())}"
        )
    if (
        len(eligible)
        != int(base_manifest["training_label_candidate_rows"]) + expected_patch_rows
    ):
        raise AssertionError("Eligible-label count did not increase by exactly 54")
    if not np.isfinite(eligible["value"].to_numpy(dtype=float)).all():
        raise ValueError("Non-finite values remain in eligible target labels")
    if eligible.duplicated(
        [
            "year",
            "governorate_code",
            "period_start_date",
            "period",
            "pollutant",
        ]
    ).any():
        raise ValueError("Duplicate eligible target-row grain")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    paired_out = OUTPUT / "paired_periods_all.parquet"
    long_out = OUTPUT / "targets_long_all.parquet"
    eligible_out = OUTPUT / "training_label_candidates.parquet"
    paired_csv = OUTPUT / "paired_periods_all.csv"
    long_csv = OUTPUT / "targets_long_all.csv"
    paired.to_parquet(paired_out, index=False)
    long.to_parquet(long_out, index=False)
    eligible.to_parquet(eligible_out, index=False)
    paired.to_csv(paired_csv, index=False)
    long.to_csv(long_csv, index=False)

    outputs = {}
    for name, path, rows in (
        ("paired_periods_all", paired_out, len(paired)),
        ("targets_long_all", long_out, len(long)),
        ("training_label_candidates", eligible_out, len(eligible)),
        ("paired_periods_csv", paired_csv, len(paired)),
        ("targets_long_csv", long_csv, len(long)),
    ):
        outputs[name] = {
            "path": str(path.relative_to(ROOT)),
            "sha256": sha256_file(path),
            "rows": int(rows),
            "bytes": int(path.stat().st_size),
        }

    inputs = {
        "v1_manifest": {
            "path": str(base_manifest_path.relative_to(ROOT)),
            "sha256": base_manifest_sha,
        },
        "v1_paired_periods": {
            "path": str(paired_path.relative_to(ROOT)),
            "sha256": sha256_file(paired_path),
        },
        "native_3hourly_sources": {
            "pm25": pm25_audit["source_files"],
            "pm10": pm10_audit["source_files"],
        },
    }
    snapshot_identity = {
        "dataset": "CAMS_EAC4_reanalysis_supervised_research_v2",
        "base_manifest_sha256": base_manifest_sha,
        "inputs": inputs,
        "outputs": {
            name: record["sha256"]
            for name, record in outputs.items()
            if name in {"paired_periods_all", "training_label_candidates"}
        },
        "boundary_patch_id": PATCH_ID,
        "native_times_utc": sorted(actual_codes),
    }
    snapshot_id = hashlib.sha256(
        json.dumps(snapshot_identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

    manifest = {
        "dataset_name": "CAMS_EAC4_reanalysis_supervised_research_v2",
        "status": "RESEARCH_ONLY_NOT_TRAINING_APPROVED",
        "data_snapshot_id": snapshot_id,
        "source_semantics": "modeled_reanalysis_value_not_ground_observation",
        "years": [2024, 2025],
        "governorates": 27,
        "paired_period_rows_all": int(len(paired)),
        "paired_complete_period_rows": int(
            paired["paired_complete"].astype(bool).sum()
        ),
        "paired_incomplete_period_rows": int(
            (~paired["paired_complete"].astype(bool)).sum()
        ),
        "cross_pollutant_order_violations": int(
            (~paired["cross_pollutant_order_valid"].astype(bool)).sum()
        ),
        "long_target_rows_all": int(len(long)),
        "training_label_candidate_rows": int(len(eligible)),
        "eligible_rows_by_pollutant": {
            str(k): int(v) for k, v in eligible.groupby("pollutant").size().items()
        },
        "boundary_patch": {
            "patch_id": PATCH_ID,
            "period_start_date": PATCH_DATE,
            "period": PATCH_PERIOD,
            "source_cadence": "native 3-hourly CAMS EAC4 governorate aggregates",
            "native_times_utc": sorted(actual_codes),
            "rows_repaired_paired": int(len(patched_rows)),
            "rows_added_to_long_candidate": expected_patch_rows,
            "method": "arithmetic mean of all four exact expected 3-hourly values; no imputation",
            "pm25_audit": pm25_audit,
            "pm10_audit": pm10_audit,
            "minimum_native_spatial_coverage": 0.995,
            "all_governorates_pm10_ge_pm25": True,
        },
        "inputs": inputs,
        "outputs": outputs,
        "limitations": [
            "CAMS EAC4 is modeled reanalysis, not ground-monitor truth or an operational forecast.",
            "Boundary values are reconstructed from four exact native 3-hourly values spanning the year boundary.",
            "The original v1 dataset and its source yearwide CSVs remain unchanged.",
            "The 2025-12-31 evening_night boundary remains incomplete and is outside the GFS cohort window ending 2025-12-28.",
            "No OpenAQ measurements are mixed into these target labels.",
            "No model training, registration, ML Gold publication, or production inference was performed.",
        ],
    }
    manifest_path = OUTPUT / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": manifest["status"],
                "data_snapshot_id": snapshot_id,
                "paired_period_rows_all": manifest["paired_period_rows_all"],
                "paired_complete_period_rows": manifest["paired_complete_period_rows"],
                "paired_incomplete_period_rows": manifest[
                    "paired_incomplete_period_rows"
                ],
                "cross_pollutant_order_violations": manifest[
                    "cross_pollutant_order_violations"
                ],
                "training_label_candidate_rows": manifest[
                    "training_label_candidate_rows"
                ],
                "eligible_rows_by_pollutant": manifest["eligible_rows_by_pollutant"],
                "boundary_patch": manifest["boundary_patch"],
                "outputs": outputs,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
