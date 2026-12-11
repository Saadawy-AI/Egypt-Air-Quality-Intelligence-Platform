from __future__ import annotations
import json
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import duckdb
import numpy as np
import pandas as pd
import xarray as xr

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
PILOT = ROOT / "data/staging/research/cams_eac4_pm10_pilot_20250115_egypt"
MAPPING = (
    ROOT
    / "data/reference/spatial/cams_eac4_v1/ref_cams_eac4_governorate_grid_weights.parquet"
)
TZ = ZoneInfo("Africa/Cairo")


def main():
    con = duckdb.connect()
    mapping = con.execute("SELECT * FROM read_parquet(?)", [str(MAPPING)]).fetchdf()
    if len(mapping) != 339 or mapping.governorate_code.nunique() != 27:
        raise ValueError("Unexpected spatial mapping shape")
    if mapping.duplicated(["governorate_code", "grid_cell_id"]).any():
        raise ValueError("Duplicate mapping keys")
    if not np.allclose(
        mapping.groupby("governorate_code").area_weight.sum().to_numpy(), 1.0, atol=1e-8
    ):
        raise ValueError("Area weights do not sum to one")
    ds = xr.open_dataset(PILOT / "cams_eac4_pm10_egypt_20250115.nc")
    da = ds["pm10"]
    if da.attrs.get("units") != "kg m**-3":
        raise ValueError("Unexpected PM10 source units")
    grid = da.to_dataframe(name="pm10_ug_m3").reset_index()
    grid["pm10_ug_m3"] *= 1e9
    joined = grid.merge(
        mapping, on=["latitude", "longitude"], how="inner", validate="many_to_many"
    )
    if len(joined) != 8 * len(mapping) or joined.pm10_ug_m3.isna().any():
        raise ValueError("Spatial join or value validation failed")
    joined["weighted"] = joined.pm10_ug_m3 * joined.area_weight
    hourly = joined.groupby(
        ["valid_time", "governorate_code", "governorate_name"], as_index=False
    ).agg(
        weighted_sum=("weighted", "sum"),
        weight_sum=("area_weight", "sum"),
        spatial_coverage_ratio=("spatial_coverage_ratio", "first"),
        matched_grid_cells=("grid_cell_id", "nunique"),
    )
    hourly["pm10_ug_m3"] = hourly.weighted_sum / hourly.weight_sum
    hourly["valid_time"] = pd.to_datetime(hourly.valid_time, utc=True)
    if (
        len(hourly) != 216
        or hourly.duplicated(["governorate_code", "valid_time"]).any()
    ):
        raise ValueError("Expected 216 unique governorate/timestamp rows")
    local = hourly.valid_time.dt.tz_convert(TZ)
    hourly["local_date"] = local.dt.date
    hourly["local_hour"] = local.dt.hour

    def classify(row):
        h = int(row.local_hour)
        d = row.local_date
        if 6 <= h < 12:
            return d, "morning", 2
        if 12 <= h < 18:
            return d, "midday", 2
        return (d if h >= 18 else d - timedelta(days=1)), "evening_night", 4

    labels = hourly.apply(classify, axis=1, result_type="expand")
    labels.columns = ["period_start_date", "period", "expected_samples"]
    hourly = pd.concat([hourly, labels], axis=1)
    periods = hourly.groupby(
        ["governorate_code", "governorate_name", "period_start_date", "period"],
        as_index=False,
    ).agg(
        sample_count=("pm10_ug_m3", "count"),
        expected_samples=("expected_samples", "first"),
        pm10_mean_ug_m3=("pm10_ug_m3", "mean"),
        spatial_coverage_ratio=("spatial_coverage_ratio", "first"),
    )
    periods["is_complete"] = periods.sample_count == periods.expected_samples
    periods.loc[~periods.is_complete, "pm10_mean_ug_m3"] = np.nan
    hourly.to_csv(PILOT / "governorate_pm10_3hourly.csv", index=False)
    periods.to_csv(PILOT / "governorate_pm10_3period.csv", index=False)
    summary = {
        "status": "RESEARCH_ONLY_READ_ONLY_DERIVATION",
        "pollutant": "PM10",
        "timezone": "Africa/Cairo",
        "source_dataset": "cams-global-reanalysis-eac4",
        "mapping_version": "cams_eac4_gov_area_weighted_v1",
        "mapping_rows": len(mapping),
        "matched_grid_mapping_rows": len(joined),
        "governorates": int(hourly.governorate_code.nunique()),
        "governorate_timestamp_rows": len(hourly),
        "duplicate_rows": int(
            hourly.duplicated(["governorate_code", "valid_time"]).sum()
        ),
        "period_groups": len(periods),
        "complete_period_groups": int(periods.is_complete.sum()),
        "incomplete_period_groups": int((~periods.is_complete).sum()),
        "complete_by_period": {
            str(k): int(v)
            for k, v in periods[periods.is_complete].groupby("period").size().items()
        },
        "incomplete_by_period": {
            str(k): int(v)
            for k, v in periods[~periods.is_complete].groupby("period").size().items()
        },
        "spatial_coverage_min": float(hourly.spatial_coverage_ratio.min()),
        "spatial_coverage_max": float(hourly.spatial_coverage_ratio.max()),
        "complete_pm10_min": float(
            periods.loc[periods.is_complete, "pm10_mean_ug_m3"].min()
        ),
        "complete_pm10_mean": float(
            periods.loc[periods.is_complete, "pm10_mean_ug_m3"].mean()
        ),
        "complete_pm10_max": float(
            periods.loc[periods.is_complete, "pm10_mean_ug_m3"].max()
        ),
        "outputs": ["governorate_pm10_3hourly.csv", "governorate_pm10_3period.csv"],
        "limitations": [
            "One UTC day only; overnight periods are truncated at request edges.",
            "EAC4 is reanalysis, not ground-monitor observations or operational forecast.",
            "PM10 multi-season extraction and temporal evaluation remain outstanding.",
        ],
    }
    (PILOT / "spatial_period_audit.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print("PM10_SPATIAL_JOIN: PASSED")
    print(
        "GOVERNORATES:",
        summary["governorates"],
        "3H_ROWS:",
        len(hourly),
        "DUPLICATES:",
        summary["duplicate_rows"],
    )
    print(
        "PERIOD_GROUPS:",
        len(periods),
        "COMPLETE:",
        summary["complete_period_groups"],
        "INCOMPLETE:",
        summary["incomplete_period_groups"],
    )
    print("COMPLETE_BY_PERIOD:", summary["complete_by_period"])
    print(
        "SPATIAL_COVERAGE_MIN_MAX:",
        summary["spatial_coverage_min"],
        summary["spatial_coverage_max"],
    )
    print(
        "PM10_COMPLETE_PERIOD_MIN_MEAN_MAX:",
        summary["complete_pm10_min"],
        summary["complete_pm10_mean"],
        summary["complete_pm10_max"],
    )
    print("PM10_SPATIAL_PERIOD_PILOT_SUCCESS")


if __name__ == "__main__":
    main()
