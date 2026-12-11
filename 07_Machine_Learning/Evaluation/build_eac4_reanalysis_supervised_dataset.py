"""Build a lineage-preserving CAMS EAC4 reanalysis research dataset.

This is dataset preparation only: it does not train, register, publish, or deploy
models. CAMS EAC4 values remain explicitly labelled as modeled reanalysis targets.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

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
RESEARCH = ROOT / "data" / "staging" / "research"
OUTPUT = RESEARCH / "cams_eac4_reanalysis_supervised_v1"
KEYS = ["year", "governorate_code", "governorate_name", "period_start_date", "period"]
YEARS = {
    2024: {
        "pm25": RESEARCH
        / "cams_eac4_full_year_2024"
        / "governorate_pm25_3period_yearwide_leap_corrected.csv",
        "pm10": RESEARCH
        / "cams_eac4_pm10_full_year_2024"
        / "governorate_pm10_3period_yearwide_leap_corrected.csv",
        "pm25_version": "cams_eac4_2024_pm25_yearwide_leap_corrected_v1",
        "pm10_version": "cams_eac4_2024_pm10_yearwide_leap_corrected_v1",
    },
    2025: {
        "pm25": RESEARCH
        / "cams_eac4_full_year_2025"
        / "governorate_pm25_3period_yearwide.csv",
        "pm10": RESEARCH
        / "cams_eac4_pm10_full_year_2025"
        / "governorate_pm10_3period_yearwide.csv",
        "pm25_version": "cams_eac4_2025_pm25_yearwide_v1",
        "pm10_version": "cams_eac4_2025_pm10_yearwide_v1",
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_year(year: int, spec: dict) -> pd.DataFrame:
    for key in ("pm25", "pm10"):
        if not spec[key].is_file():
            raise FileNotFoundError(spec[key])
    pm25 = pd.read_csv(spec["pm25"])
    pm10 = pd.read_csv(spec["pm10"])
    if pm25.duplicated(KEYS).any() or pm10.duplicated(KEYS).any():
        raise ValueError(f"Duplicate governorate-period keys in {year}")
    left = pm25.rename(
        columns={
            "pm25_mean_ug_m3": "pm25_value_ug_m3",
            "sample_count": "pm25_sample_count",
            "expected_samples": "pm25_expected_samples",
            "is_complete": "pm25_is_complete",
            "missing_samples": "pm25_missing_samples",
        }
    )
    right = pm10.rename(
        columns={
            "pm10_mean_ug_m3": "pm10_value_ug_m3",
            "sample_count": "pm10_sample_count",
            "expected_samples": "pm10_expected_samples",
            "is_complete": "pm10_is_complete",
            "missing_samples": "pm10_missing_samples",
        }
    )
    keep_left = KEYS + [
        "pm25_value_ug_m3",
        "pm25_sample_count",
        "pm25_expected_samples",
        "pm25_is_complete",
        "pm25_missing_samples",
    ]
    keep_right = KEYS + [
        "pm10_value_ug_m3",
        "pm10_sample_count",
        "pm10_expected_samples",
        "pm10_is_complete",
        "pm10_missing_samples",
    ]
    merged = left[keep_left].merge(
        right[keep_right],
        on=KEYS,
        how="outer",
        validate="one_to_one",
        indicator=True,
    )
    if not (merged["_merge"] == "both").all():
        raise ValueError(f"PM2.5/PM10 period key mismatch in {year}")
    merged = merged.drop(columns="_merge")
    merged["source_name"] = "CAMS"
    merged["source_dataset"] = "cams-global-reanalysis-eac4"
    merged["source_cohort"] = "cams_eac4_reanalysis"
    merged["target_semantics"] = "modeled_reanalysis_value"
    merged["unit"] = "ug/m3"
    merged["spatial_support_type"] = "CAPMAS_governorate_area_weighted_grid_aggregation"
    merged["timezone"] = "Africa/Cairo"
    merged["pm25_source_dataset_version"] = spec["pm25_version"]
    merged["pm10_source_dataset_version"] = spec["pm10_version"]
    merged["pm25_source_file_sha256"] = sha256(spec["pm25"])
    merged["pm10_source_file_sha256"] = sha256(spec["pm10"])
    merged["quality_status"] = "research_only"
    merged["paired_complete"] = (
        merged["pm25_is_complete"].astype(bool)
        & merged["pm10_is_complete"].astype(bool)
        & merged["pm25_value_ug_m3"].notna()
        & merged["pm10_value_ug_m3"].notna()
    )
    merged["pm25_coverage_ratio"] = (
        merged["pm25_sample_count"] / merged["pm25_expected_samples"]
    )
    merged["pm10_coverage_ratio"] = (
        merged["pm10_sample_count"] / merged["pm10_expected_samples"]
    )
    merged["cross_pollutant_order_valid"] = (
        merged["pm10_value_ug_m3"] >= merged["pm25_value_ug_m3"]
    )
    merged["training_label_eligible"] = (
        merged["paired_complete"] & merged["cross_pollutant_order_valid"]
    )
    return merged


def period_intervals(row: pd.Series) -> pd.Series:
    tz = ZoneInfo("Africa/Cairo")
    start_date = datetime.fromisoformat(str(row["period_start_date"])).date()
    if row["period"] == "morning":
        start_hour, end_hour, day_offset = 6, 12, 0
    elif row["period"] == "midday":
        start_hour, end_hour, day_offset = 12, 18, 0
    elif row["period"] == "evening_night":
        start_hour, end_hour, day_offset = 18, 6, 1
    else:
        raise ValueError(f"Unknown period: {row['period']}")
    start_local = datetime.combine(start_date, datetime.min.time()).replace(
        hour=start_hour, tzinfo=tz
    )
    end_date = start_date + timedelta(days=day_offset)
    end_local = datetime.combine(end_date, datetime.min.time()).replace(
        hour=end_hour, tzinfo=tz
    )
    return pd.Series(
        {
            "interval_start_local": start_local.isoformat(),
            "interval_end_local": end_local.isoformat(),
            "interval_start_utc": start_local.astimezone(timezone.utc).isoformat(),
            "interval_end_utc": end_local.astimezone(timezone.utc).isoformat(),
        }
    )


def to_long(frame: pd.DataFrame) -> pd.DataFrame:
    intervals = frame.apply(period_intervals, axis=1)
    frame = pd.concat(
        [frame.reset_index(drop=True), intervals.reset_index(drop=True)], axis=1
    )
    common = [
        "year",
        "governorate_code",
        "governorate_name",
        "period_start_date",
        "period",
        "source_name",
        "source_dataset",
        "source_cohort",
        "target_semantics",
        "unit",
        "spatial_support_type",
        "timezone",
        "quality_status",
        "paired_complete",
        "training_label_eligible",
        "interval_start_local",
        "interval_end_local",
        "interval_start_utc",
        "interval_end_utc",
    ]
    parts = []
    for pollutant in ("pm25", "pm10"):
        part = frame[
            common
            + [
                f"{pollutant}_value_ug_m3",
                f"{pollutant}_sample_count",
                f"{pollutant}_expected_samples",
                f"{pollutant}_missing_samples",
                f"{pollutant}_coverage_ratio",
                f"{pollutant}_source_dataset_version",
                f"{pollutant}_source_file_sha256",
            ]
        ].copy()
        part = part.rename(
            columns={
                f"{pollutant}_value_ug_m3": "value",
                f"{pollutant}_sample_count": "valid_sample_count",
                f"{pollutant}_expected_samples": "expected_sample_count",
                f"{pollutant}_missing_samples": "missing_sample_count",
                f"{pollutant}_coverage_ratio": "coverage_ratio",
                f"{pollutant}_source_dataset_version": "source_dataset_version",
                f"{pollutant}_source_file_sha256": "source_file_sha256",
            }
        )
        part["pollutant"] = pollutant.upper()
        part["source_record_id"] = (
            part["year"].astype(str)
            + ":"
            + part["governorate_code"].astype(str)
            + ":"
            + part["period_start_date"].astype(str)
            + ":"
            + part["period"].astype(str)
            + ":"
            + pollutant.upper()
        )
        part["valid_time_local_date"] = part["period_start_date"]
        part["availability_time_utc"] = pd.NaT
        part["forecast_origin_utc"] = pd.NaT
        parts.append(part)
    result = pd.concat(parts, ignore_index=True)
    return result.sort_values(
        ["year", "governorate_code", "period_start_date", "period", "pollutant"]
    ).reset_index(drop=True)


def main() -> None:
    frames = [load_year(year, spec) for year, spec in YEARS.items()]
    paired = pd.concat(frames, ignore_index=True)
    if paired["governorate_code"].nunique() != 27:
        raise ValueError("Expected 27 governorates across annual cohorts")
    if paired.duplicated(KEYS).any():
        raise ValueError("Duplicate keys across annual cohorts")
    long = to_long(paired)
    eligible = long[long["training_label_eligible"]].copy()

    OUTPUT.mkdir(parents=True, exist_ok=True)
    all_path = OUTPUT / "paired_periods_all.parquet"
    long_path = OUTPUT / "targets_long_all.parquet"
    eligible_path = OUTPUT / "training_label_candidates.parquet"
    paired.to_parquet(all_path, index=False)
    long.to_parquet(long_path, index=False)
    eligible.to_parquet(eligible_path, index=False)
    # CSV sidecar is useful for inspection without requiring a parquet reader.
    long.to_csv(OUTPUT / "targets_long_all.csv", index=False)

    summary = {
        "dataset_name": "CAMS_EAC4_reanalysis_supervised_research_v1",
        "status": "RESEARCH_ONLY_NOT_TRAINING_APPROVED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_semantics": "modeled_reanalysis_value_not_ground_observation",
        "years": [2024, 2025],
        "governorates": int(paired["governorate_code"].nunique()),
        "paired_period_rows_all": int(len(paired)),
        "paired_complete_period_rows": int(paired["paired_complete"].sum()),
        "paired_incomplete_period_rows": int((~paired["paired_complete"]).sum()),
        "cross_pollutant_order_violations": int(
            (~paired["cross_pollutant_order_valid"]).sum()
        ),
        "long_target_rows_all": int(len(long)),
        "training_label_candidate_rows": int(len(eligible)),
        "eligible_rows_by_pollutant": {
            str(k): int(v) for k, v in eligible.groupby("pollutant").size().items()
        },
        "complete_rows_by_year": {
            str(k): int(v)
            for k, v in paired.groupby("year")["paired_complete"].sum().items()
        },
        "incomplete_rows_by_period": {
            str(k): int(v)
            for k, v in paired.loc[~paired["paired_complete"]]
            .groupby("period")
            .size()
            .items()
        },
        "input_files": {
            str(year): {
                "pm25": {
                    "path": str(spec["pm25"].relative_to(ROOT)),
                    "sha256": sha256(spec["pm25"]),
                },
                "pm10": {
                    "path": str(spec["pm10"].relative_to(ROOT)),
                    "sha256": sha256(spec["pm10"]),
                },
            }
            for year, spec in YEARS.items()
        },
        "outputs": {
            "paired_periods_all": all_path.name,
            "targets_long_all": long_path.name,
            "training_label_candidates": eligible_path.name,
            "targets_long_csv": "targets_long_all.csv",
        },
        "limitations": [
            "CAMS EAC4 is reanalysis and is not ground-monitor truth or an operational forecast.",
            "PM2.5 and PM10 are separate pollutant targets; no target blending is performed.",
            "Only rows with complete native samples for both pollutants and PM10 >= PM2.5 are eligible.",
            "Availability time and forecast origin are null; these rows are not operational forecast features.",
            "No OpenAQ measurements are mixed into this target cohort.",
            "No model training, registration, ML Gold publication, or production inference was performed.",
        ],
    }
    manifest = OUTPUT / "manifest.json"
    manifest.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
