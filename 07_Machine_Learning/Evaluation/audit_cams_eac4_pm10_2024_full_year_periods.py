from __future__ import annotations
import json
from datetime import date, datetime, time, timedelta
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
BASE = ROOT / "data/staging/research/cams_eac4_pm10_full_year_2024"
MAPPING = (
    ROOT
    / "data/reference/spatial/cams_eac4_v1/ref_cams_eac4_governorate_grid_weights.parquet"
)
MONTHS = [f"2024-{m:02d}" for m in range(1, 13)]
TZ = ZoneInfo("Africa/Cairo")
PERIODS = {
    "morning": (time(6), time(12)),
    "midday": (time(12), time(18)),
    "evening_night": (time(18), time(6)),
}


def expected_native_times(
    local_start: datetime, local_end: datetime
) -> pd.DatetimeIndex:
    start_utc = pd.Timestamp(local_start).tz_convert("UTC")
    end_utc = pd.Timestamp(local_end).tz_convert("UTC")
    first = start_utc.ceil("3h")
    if first >= end_utc:
        return pd.DatetimeIndex([], tz="UTC")
    return pd.date_range(first, end_utc, freq="3h", inclusive="left")


def local_boundary(day: date, t: time) -> datetime:
    return datetime.combine(day, t, tzinfo=TZ)


def process_month(
    month: str, mapping: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    folder = BASE / month
    nc = folder / f"cams_eac4_pm10_egypt_{month}.nc"
    ds = xr.open_dataset(nc)
    da = ds["pm10"]
    if da.attrs.get("units") != "kg m**-3":
        raise ValueError(f"{month}: unexpected source units")
    grid = da.to_dataframe(name="pm10_ug_m3").reset_index()
    grid["pm10_ug_m3"] *= 1_000_000_000.0
    grid["latitude"] = grid["latitude"].astype(float)
    grid["longitude"] = grid["longitude"].astype(float)
    ds.close()

    if grid.duplicated(["valid_time", "latitude", "longitude"]).any():
        raise ValueError(f"{month}: duplicate source grid keys")
    joined = grid.merge(
        mapping, on=["latitude", "longitude"], how="inner", validate="many_to_many"
    )
    if len(joined) != len(grid["valid_time"].unique()) * len(mapping):
        raise ValueError(f"{month}: exact spatial join count mismatch")
    if joined["pm10_ug_m3"].isna().any():
        raise ValueError(f"{month}: null values after spatial join")
    joined["weighted_pm10"] = joined["pm10_ug_m3"] * joined["area_weight"]
    hourly = joined.groupby(
        ["valid_time", "governorate_code", "governorate_name"], as_index=False
    ).agg(
        weighted_sum=("weighted_pm10", "sum"),
        weight_sum=("area_weight", "sum"),
        spatial_coverage_ratio=("spatial_coverage_ratio", "first"),
        matched_grid_cells=("grid_cell_id", "nunique"),
    )
    hourly["pm10_ug_m3"] = hourly["weighted_sum"] / hourly["weight_sum"]
    hourly["valid_time"] = pd.to_datetime(hourly["valid_time"], utc=True)
    if hourly.duplicated(["governorate_code", "valid_time"]).any():
        raise ValueError(f"{month}: duplicate governorate timestamp output")
    if hourly["governorate_code"].nunique() != 27:
        raise ValueError(f"{month}: not all 27 governorates represented")
    hourly["source_month"] = month
    local = hourly["valid_time"].dt.tz_convert(TZ)
    hourly["local_time"] = local
    hourly["local_date"] = local.dt.date
    hourly["local_hour"] = local.dt.hour

    # Build period groups from local calendar dates. Expected source instants are
    # derived from timezone-aware period boundaries and the UTC 3-hour source grid.
    local_dates = sorted(set(hourly["local_date"]))
    records = []
    for day in local_dates:
        for period, (start_t, end_t) in PERIODS.items():
            start_dt = local_boundary(day, start_t)
            end_day = day + timedelta(days=1) if period == "evening_night" else day
            end_dt = local_boundary(end_day, end_t)
            expected = expected_native_times(start_dt, end_dt)
            if len(expected) == 0:
                raise ValueError(
                    f"{month} {day} {period}: no expected native timestamps"
                )
            for gov in sorted(hourly["governorate_code"].unique()):
                subset = hourly[
                    (hourly["governorate_code"] == gov)
                    & (hourly["valid_time"].isin(expected))
                ]
                actual = pd.DatetimeIndex(subset["valid_time"])
                missing = expected.difference(actual)
                extra = actual.difference(expected)
                complete = (
                    len(missing) == 0
                    and len(extra) == 0
                    and len(actual) == len(expected)
                )
                records.append(
                    {
                        "source_month": month,
                        "governorate_code": gov,
                        "governorate_name": subset["governorate_name"].iloc[0]
                        if len(subset)
                        else hourly.loc[
                            hourly.governorate_code == gov, "governorate_name"
                        ].iloc[0],
                        "period_start_date": day.isoformat(),
                        "period": period,
                        "expected_samples": int(len(expected)),
                        "sample_count": int(len(actual)),
                        "missing_samples": int(len(missing)),
                        "pm10_mean_ug_m3": float(subset["pm10_ug_m3"].mean())
                        if complete
                        else np.nan,
                        "spatial_coverage_ratio": float(
                            subset["spatial_coverage_ratio"].iloc[0]
                        )
                        if len(subset)
                        else np.nan,
                        "is_complete": bool(complete),
                    }
                )
    periods = pd.DataFrame(records)
    # retain exact per-month data, including boundary periods marked incomplete
    hourly.drop(columns=["weighted_sum", "weight_sum"], inplace=True)
    summary = {
        "month": month,
        "source_grid_time_rows": int(len(grid)),
        "native_timestamps": int(grid["valid_time"].nunique()),
        "governorate_timestamp_rows": int(len(hourly)),
        "governorates": int(hourly["governorate_code"].nunique()),
        "period_groups": int(len(periods)),
        "complete_period_groups": int(periods["is_complete"].sum()),
        "incomplete_period_groups": int((~periods["is_complete"]).sum()),
        "complete_by_period": {
            str(k): int(v)
            for k, v in periods[periods.is_complete].groupby("period").size().items()
        },
        "incomplete_by_period": {
            str(k): int(v)
            for k, v in periods[~periods.is_complete].groupby("period").size().items()
        },
        "expected_sample_counts_by_period": {
            str(k): sorted({int(x) for x in v})
            for k, v in periods.groupby("period")["expected_samples"]
        },
        "spatial_coverage_min": float(hourly["spatial_coverage_ratio"].min()),
        "spatial_coverage_max": float(hourly["spatial_coverage_ratio"].max()),
        "duplicate_gov_timestamp_rows": int(
            hourly.duplicated(["governorate_code", "valid_time"]).sum()
        ),
    }
    hourly.to_csv(folder / "governorate_pm10_3hourly.csv", index=False)
    periods.to_csv(folder / "governorate_pm10_3period.csv", index=False)
    (folder / "spatial_period_audit.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return hourly, periods, summary


def main():
    if not MAPPING.exists():
        raise FileNotFoundError(MAPPING)
    con = duckdb.connect()
    mapping = con.execute("SELECT * FROM read_parquet(?)", [str(MAPPING)]).fetchdf()
    if len(mapping) != 339 or mapping["governorate_code"].nunique() != 27:
        raise ValueError("Spatial mapping dimensions differ from validated metadata")
    if mapping.duplicated(["governorate_code", "grid_cell_id"]).any():
        raise ValueError("Duplicate spatial mapping keys")
    sums = mapping.groupby("governorate_code")["area_weight"].sum()
    if not np.allclose(sums.to_numpy(), 1.0, atol=1e-8):
        raise ValueError("Area weights do not sum to one")

    hourly_all, periods_all, summaries = [], [], []
    for month in MONTHS:
        h, p, s = process_month(month, mapping)
        hourly_all.append(h)
        periods_all.append(p)
        summaries.append(s)
        print(
            f"AGGREGATED: {month} | 3h_rows={len(h)} | period_groups={len(p)} | complete={int(p.is_complete.sum())} | incomplete={int((~p.is_complete).sum())}",
            flush=True,
        )

    hourly = pd.concat(hourly_all, ignore_index=True)
    periods = pd.concat(periods_all, ignore_index=True)
    hourly.to_csv(BASE / "governorate_pm10_3hourly_all_months.csv", index=False)
    periods.to_csv(BASE / "governorate_pm10_3period_all_months.csv", index=False)
    summary = {
        "status": "RESEARCH_ONLY_READ_ONLY_DERIVATION",
        "months": MONTHS,
        "timezone": "Africa/Cairo",
        "source_cadence": "3-hourly UTC",
        "spatial_mapping_version": "cams_eac4_gov_area_weighted_v1",
        "spatial_method": "exact coordinate join + area-weighted polygon-intersection weights",
        "period_semantics": {
            "morning": "06:00-12:00 local",
            "midday": "12:00-18:00 local",
            "evening_night": "18:00-06:00 next local date",
            "night_attribution": "00:00-06:00 samples belong to preceding local date",
            "strict_completeness": "all expected UTC-native 3-hourly samples inside timezone-aware local boundaries must be present",
            "dst_handling": "expected sample count is derived from timezone-aware local boundaries; DST transition nights may contain 3 or 5 native samples rather than assuming a fixed four",
        },
        "total_governorate_timestamp_rows": int(len(hourly)),
        "total_period_groups": int(len(periods)),
        "total_complete_period_groups": int(periods.is_complete.sum()),
        "total_incomplete_period_groups": int((~periods.is_complete).sum()),
        "complete_by_period": {
            str(k): int(v)
            for k, v in periods[periods.is_complete].groupby("period").size().items()
        },
        "incomplete_by_period": {
            str(k): int(v)
            for k, v in periods[~periods.is_complete].groupby("period").size().items()
        },
        "expected_sample_counts_by_period": {
            str(k): sorted({int(x) for x in v})
            for k, v in periods.groupby("period")["expected_samples"]
        },
        "monthly_audits": summaries,
        "outputs": [
            "governorate_pm10_3hourly_all_months.csv",
            "governorate_pm10_3period_all_months.csv",
        ],
        "limitations": [
            "Full calendar year 2024 continuous monthly coverage.",
            "EAC4 is reanalysis, not ground-monitor observations or an operational forecast.",
            "Both pollutants are kept in separate cohorts.",
            "No training or production publication performed.",
        ],
    }
    (BASE / "spatial_period_multiseason_audit.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print("MULTISEASON_SPATIAL_PERIOD_AUDIT: PASSED")
    print("GOV_TIMESTAMP_ROWS:", len(hourly), "PERIOD_GROUPS:", len(periods))
    print(
        "COMPLETE:",
        int(periods.is_complete.sum()),
        "INCOMPLETE:",
        int((~periods.is_complete).sum()),
    )
    print("COMPLETE_BY_PERIOD:", summary["complete_by_period"])
    print("INCOMPLETE_BY_PERIOD:", summary["incomplete_by_period"])
    print("EXPECTED_SAMPLE_COUNTS:", summary["expected_sample_counts_by_period"])
    print("OUTPUT:", str(BASE))


if __name__ == "__main__":
    main()
