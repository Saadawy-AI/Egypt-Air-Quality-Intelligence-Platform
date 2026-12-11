from __future__ import annotations
import json
from pathlib import Path
from datetime import timedelta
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
PILOT = ROOT / "data/staging/research/cams_eac4_ads_pilot_20250115_egypt"
MAPPING = (
    ROOT
    / "data/reference/spatial/cams_eac4_v1/ref_cams_eac4_governorate_grid_weights.parquet"
)
OUT_3H = PILOT / "governorate_pm25_3hourly.csv"
OUT_PERIOD = PILOT / "governorate_pm25_3period.csv"
OUT_AUDIT = PILOT / "spatial_period_audit.json"
TZ = ZoneInfo("Africa/Cairo")


def main() -> None:
    nc_path = PILOT / "cams_eac4_pm25_egypt_20250115.nc"
    if not nc_path.exists() or not MAPPING.exists():
        raise FileNotFoundError("Pilot NetCDF or validated spatial mapping is missing")

    # DuckDB reads the existing Parquet mapping reliably; PyArrow's pandas
    # read_parquet path currently raises a repetition-level histogram error.
    con = duckdb.connect()
    mapping = con.execute("SELECT * FROM read_parquet(?)", [str(MAPPING)]).fetchdf()
    if len(mapping) != 339 or mapping["governorate_code"].nunique() != 27:
        raise ValueError("Unexpected mapping record/governorate count")
    if mapping.duplicated(["governorate_code", "grid_cell_id"]).any():
        raise ValueError("Duplicate governorate/grid mapping keys")
    weight_sums = mapping.groupby("governorate_code")["area_weight"].sum()
    if not np.allclose(weight_sums.to_numpy(), 1.0, atol=1e-8):
        raise ValueError("Area weights do not sum to one per governorate")

    ds = xr.open_dataset(nc_path)
    pm = ds["pm2p5"]
    if pm.attrs.get("units") != "kg m**-3":
        raise ValueError("Unexpected EAC4 PM2.5 source unit")
    grid = pm.to_dataframe(name="pm25_ug_m3").reset_index()
    grid["pm25_ug_m3"] *= 1_000_000_000.0
    grid["latitude"] = grid["latitude"].astype(float)
    grid["longitude"] = grid["longitude"].astype(float)
    ds.close()

    grid_keys = grid[["valid_time", "latitude", "longitude"]]
    if grid_keys.duplicated().any():
        raise ValueError("Duplicate source timestamp/grid coordinates")
    if grid["valid_time"].nunique() != 8:
        raise ValueError("Expected exactly eight native timestamps")

    # Exact coordinate alignment; no nearest-neighbour matching or interpolation.
    joined = grid.merge(
        mapping,
        on=["latitude", "longitude"],
        how="inner",
        validate="many_to_many",
    )
    expected_join_rows = 8 * len(mapping)
    if len(joined) != expected_join_rows:
        raise ValueError(
            f"Spatial join mismatch: {len(joined)} != {expected_join_rows}"
        )
    if joined["pm25_ug_m3"].isna().any():
        raise ValueError("Missing grid PM2.5 values in the joined sample")

    joined["weighted_pm25"] = joined["pm25_ug_m3"] * joined["area_weight"]
    hourly = joined.groupby(
        ["valid_time", "governorate_code", "governorate_name"], as_index=False
    ).agg(
        weighted_sum=("weighted_pm25", "sum"),
        weight_sum=("area_weight", "sum"),
        spatial_coverage_ratio=("spatial_coverage_ratio", "first"),
        matched_grid_cells=("grid_cell_id", "nunique"),
    )
    hourly["pm25_ug_m3"] = hourly["weighted_sum"] / hourly["weight_sum"]
    hourly["valid_time"] = pd.to_datetime(hourly["valid_time"], utc=True)
    hourly = hourly.sort_values(["governorate_code", "valid_time"])
    if len(hourly) != 27 * 8:
        raise ValueError("Expected 216 governorate/timestamp rows")
    if hourly.duplicated(["governorate_code", "valid_time"]).any():
        raise ValueError("Duplicate governorate/timestamp output rows")
    hourly.to_csv(OUT_3H, index=False)

    # Convert UTC instants to Africa/Cairo; 00:00-06:00 belongs to the
    # preceding local calendar date's overnight period.
    local_times = hourly["valid_time"].dt.tz_convert(TZ)
    hourly["local_time"] = local_times
    hourly["local_date"] = local_times.dt.date
    hourly["local_hour"] = local_times.dt.hour

    def classify(row):
        h = int(row["local_hour"])
        d = row["local_date"]
        if 6 <= h < 12:
            return pd.Series(
                {"period_start_date": d, "period": "morning", "expected_samples": 2}
            )
        if 12 <= h < 18:
            return pd.Series(
                {"period_start_date": d, "period": "midday", "expected_samples": 2}
            )
        start_date = d if h >= 18 else d - timedelta(days=1)
        return pd.Series(
            {
                "period_start_date": start_date,
                "period": "evening_night",
                "expected_samples": 4,
            }
        )

    labels = hourly.apply(classify, axis=1)
    for col in labels.columns:
        hourly[col] = labels[col].values

    periods = hourly.groupby(
        ["governorate_code", "governorate_name", "period_start_date", "period"],
        as_index=False,
    ).agg(
        sample_count=("pm25_ug_m3", "count"),
        expected_samples=("expected_samples", "first"),
        pm25_mean_ug_m3=("pm25_ug_m3", "mean"),
        spatial_coverage_ratio=("spatial_coverage_ratio", "first"),
    )
    periods["is_complete"] = periods["sample_count"] == periods["expected_samples"]
    periods.loc[~periods["is_complete"], "pm25_mean_ug_m3"] = np.nan
    periods.to_csv(OUT_PERIOD, index=False)

    complete = periods[periods["is_complete"]]
    incomplete = periods[~periods["is_complete"]]
    summary = {
        "status": "RESEARCH_ONLY_READ_ONLY_DERIVATION",
        "input_dataset": "cams-global-reanalysis-eac4",
        "input_date_utc": "2025-01-15",
        "timezone": "Africa/Cairo",
        "spatial_mapping_version": "cams_eac4_gov_area_weighted_v1",
        "spatial_method": "exact coordinate join + area-weighted governorate mean",
        "source_grid_rows": int(len(grid)),
        "mapping_rows": int(len(mapping)),
        "matched_grid_mapping_rows": int(len(joined)),
        "governorates": int(hourly["governorate_code"].nunique()),
        "governorate_timestamp_rows": int(len(hourly)),
        "duplicate_governorate_timestamp_rows": int(
            hourly.duplicated(["governorate_code", "valid_time"]).sum()
        ),
        "spatial_coverage_ratio_min": float(hourly["spatial_coverage_ratio"].min()),
        "spatial_coverage_ratio_max": float(hourly["spatial_coverage_ratio"].max()),
        "period_groups": int(len(periods)),
        "complete_period_groups": int(len(complete)),
        "incomplete_period_groups": int(len(incomplete)),
        "complete_periods_by_type": {
            str(k): int(v) for k, v in complete.groupby("period").size().items()
        },
        "incomplete_periods_by_type": {
            str(k): int(v) for k, v in incomplete.groupby("period").size().items()
        },
        "incomplete_period_start_dates": sorted(
            {str(x) for x in incomplete["period_start_date"]}
        ),
        "period_rule": {
            "morning": "06:00-12:00 local; 2 native 3-hourly samples",
            "midday": "12:00-18:00 local; 2 native 3-hourly samples",
            "evening_night": "18:00-06:00 next day local; 4 native 3-hourly samples; after-midnight samples attributed to prior date",
            "strict_completeness": "period mean is null unless every expected native sample is present",
        },
        "outputs": [OUT_3H.name, OUT_PERIOD.name],
        "validation": "PASSED",
        "limitations": [
            "One UTC day only; the two overnight boundary periods are truncated by the request window.",
            "EAC4 is reanalysis, not ground-monitor observations or an operational forecast.",
            "No PM10 was requested or derived.",
            "No Bronze/Silver/Gold publication or training was performed.",
        ],
    }
    OUT_AUDIT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("SPATIAL_JOIN: PASSED")
    print("GOVERNORATES:", summary["governorates"])
    print(
        "3H_ROWS:",
        summary["governorate_timestamp_rows"],
        "| DUPLICATES:",
        summary["duplicate_governorate_timestamp_rows"],
    )
    print(
        "MAPPING_ROWS:",
        summary["mapping_rows"],
        "| MATCHED_ROWS:",
        summary["matched_grid_mapping_rows"],
    )
    print(
        "SPATIAL_COVERAGE_RATIO_MIN_MAX:",
        round(summary["spatial_coverage_ratio_min"], 6),
        round(summary["spatial_coverage_ratio_max"], 6),
    )
    print(
        "PERIOD_GROUPS:",
        summary["period_groups"],
        "| COMPLETE:",
        summary["complete_period_groups"],
        "| INCOMPLETE:",
        summary["incomplete_period_groups"],
    )
    print("COMPLETE_BY_TYPE:", summary["complete_periods_by_type"])
    print("INCOMPLETE_BY_TYPE:", summary["incomplete_periods_by_type"])
    print("OUTPUTS:", OUT_3H.name, OUT_PERIOD.name, OUT_AUDIT.name)
    print("SPATIAL_PERIOD_PILOT: SUCCESS")


if __name__ == "__main__":
    main()
