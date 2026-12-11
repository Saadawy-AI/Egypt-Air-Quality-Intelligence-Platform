from __future__ import annotations
import json
from datetime import datetime, time, timedelta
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
TZ = ZoneInfo("Africa/Cairo")
PATCH = (
    ROOT
    / "data/staging/research/cams_eac4_2024_leap_day_patch_20240229/cams_eac4_pm25_pm10_egypt_2024-02-29.nc"
)
MAPPING_PATH = (
    ROOT
    / "data/reference/spatial/cams_eac4_v1/ref_cams_eac4_governorate_grid_weights.parquet"
)
PERIODS = {
    "morning": (time(6), time(12)),
    "midday": (time(12), time(18)),
    "evening_night": (time(18), time(6)),
}


def expected_times(day, st, et, night):
    start = datetime.combine(day, st, tzinfo=TZ)
    end = datetime.combine(day + timedelta(days=1) if night else day, et, tzinfo=TZ)
    s = pd.Timestamp(start).tz_convert("UTC")
    e = pd.Timestamp(end).tz_convert("UTC")
    first = s.ceil("3h")
    return (
        pd.date_range(first, e, freq="3h", inclusive="left")
        if first < e
        else pd.DatetimeIndex([], tz="UTC")
    )


def build_patch(mapping, pollutant):
    var = "pm2p5" if pollutant == "pm25" else "pm10"
    col = f"{pollutant}_ug_m3"
    ds = xr.open_dataset(PATCH)
    da = ds[var]
    if da.attrs.get("units") != "kg m**-3":
        raise ValueError(f"{var}: wrong units")
    grid = da.to_dataframe(name=col).reset_index()
    grid[col] *= 1e9
    ds.close()
    if len(grid) != 8 * 14 * 18:
        raise ValueError(f"{var}: unexpected patch grid size {len(grid)}")
    joined = grid.merge(
        mapping, on=["latitude", "longitude"], how="inner", validate="many_to_many"
    )
    if len(joined) != 8 * len(mapping):
        raise ValueError(f"{var}: spatial join mismatch")
    joined["weighted"] = joined[col] * joined["area_weight"]
    h = joined.groupby(
        ["valid_time", "governorate_code", "governorate_name"], as_index=False
    ).agg(
        weighted_sum=("weighted", "sum"),
        weight_sum=("area_weight", "sum"),
        spatial_coverage_ratio=("spatial_coverage_ratio", "first"),
        matched_grid_cells=("grid_cell_id", "nunique"),
    )
    h[col] = h.weighted_sum / h.weight_sum
    h["valid_time"] = pd.to_datetime(h.valid_time, utc=True)
    h["source_month"] = "2024-02-29_PATCH"
    local = h.valid_time.dt.tz_convert(TZ)
    h["local_time"] = local
    h["local_date"] = local.dt.date
    h["local_hour"] = local.dt.hour
    return h.drop(columns=["weighted_sum", "weight_sum"])


def audit(pollutant, mapping):
    base = (
        ROOT
        / "data/staging/research"
        / (
            "cams_eac4_full_year_2024"
            if pollutant == "pm25"
            else "cams_eac4_pm10_full_year_2024"
        )
    )
    hourly_path = base / f"governorate_{pollutant}_3hourly_all_months.csv"
    df = pd.read_csv(hourly_path)
    df["valid_time"] = pd.to_datetime(df.valid_time, utc=True)
    col = f"{pollutant}_ug_m3"
    patch = build_patch(mapping, pollutant)
    df["governorate_code"] = pd.to_numeric(
        df["governorate_code"], errors="raise"
    ).astype("int64")
    patch["governorate_code"] = pd.to_numeric(
        patch["governorate_code"], errors="raise"
    ).astype("int64")
    keys = ["governorate_code", "valid_time"]
    if patch.duplicated(keys).any() or df.duplicated(keys).any():
        raise ValueError("Duplicate keys before patch")
    if set(map(tuple, patch[keys].to_numpy())).intersection(
        set(map(tuple, df[keys].to_numpy()))
    ):
        raise ValueError("Patch keys already exist")
    df = pd.concat([df, patch], ignore_index=True, sort=False)
    df = df.sort_values(["governorate_code", "valid_time"]).reset_index(drop=True)
    if df.duplicated(keys).any():
        raise ValueError("Duplicate keys after patch")
    df.to_csv(
        base / f"governorate_{pollutant}_3hourly_all_months_leap_corrected.csv",
        index=False,
    )
    govs = sorted(df.governorate_code.unique())
    if len(govs) != 27:
        raise ValueError("Expected 27 governorates")
    lookup = {
        g: x.set_index("valid_time")[col].sort_index()
        for g, x in df.groupby("governorate_code")
    }
    names = df.groupby("governorate_code").governorate_name.first().to_dict()
    rows = []
    for day in pd.date_range("2024-01-01", "2024-12-31", freq="D").date:
        for period, (st, et) in PERIODS.items():
            exp = expected_times(day, st, et, period == "evening_night")
            for gov in govs:
                vals = lookup[gov].reindex(exp)
                n = int(vals.notna().sum())
                ok = n == len(exp)
                rows.append(
                    {
                        "year": 2024,
                        "governorate_code": int(gov),
                        "governorate_name": str(names[gov]),
                        "period_start_date": day.isoformat(),
                        "period": period,
                        "expected_samples": len(exp),
                        "sample_count": n,
                        "missing_samples": len(exp) - n,
                        f"{pollutant}_mean_ug_m3": float(vals.mean()) if ok else np.nan,
                        "is_complete": bool(ok),
                        "missing_utc_timestamps": ";".join(
                            str(x) for x in exp[vals.isna()]
                        )
                        if not ok
                        else "",
                    }
                )
    out = pd.DataFrame(rows)
    out.to_csv(
        base / f"governorate_{pollutant}_3period_yearwide_leap_corrected.csv",
        index=False,
    )
    inc = out[~out.is_complete]
    comp = out[out.is_complete]
    summary = {
        "status": "RESEARCH_ONLY_YEARWIDE_REAGGREGATION_WITH_LEAP_PATCH",
        "year": 2024,
        "pollutant": pollutant,
        "timezone": "Africa/Cairo",
        "leap_day_patch": "2024-02-29 PM2.5+PM10 native 3-hourly data; area-weighted to 27 CAPMAS governorates",
        "governorates": len(govs),
        "governorate_timestamp_rows": len(df),
        "period_groups": len(out),
        "complete_groups": len(comp),
        "incomplete_groups": len(inc),
        "incomplete_by_period": {
            str(k): int(v) for k, v in inc.groupby("period").size().items()
        },
        "incomplete_dates": inc.groupby(
            ["period_start_date", "period", "expected_samples", "sample_count"]
        )
        .size()
        .reset_index(name="governorate_groups")
        .to_dict("records"),
        "expected_samples_dst_aware": {
            str(k): sorted({int(v) for v in g.expected_samples})
            for k, g in out.groupby("period")
        },
        "outputs": [
            f"governorate_{pollutant}_3hourly_all_months_leap_corrected.csv",
            f"governorate_{pollutant}_3period_yearwide_leap_corrected.csv",
        ],
        "limitations": [
            "EAC4 is modeled reanalysis, not ground observations or operational forecasts.",
            "Strict 100% native 3-hourly sample coverage required.",
            "No training or production publication.",
        ],
    }
    (base / f"yearwide_{pollutant}_period_audit_leap_corrected.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(
        "LEAP_CORRECTED_YEARWIDE_AUDIT",
        pollutant,
        "complete",
        len(comp),
        "incomplete",
        len(inc),
        "by_period",
        summary["incomplete_by_period"],
        "details",
        summary["incomplete_dates"],
        flush=True,
    )


def main():
    con = duckdb.connect()
    mapping = con.execute(
        "SELECT * FROM read_parquet(?)", [str(MAPPING_PATH)]
    ).fetchdf()
    if len(mapping) != 339 or mapping.governorate_code.nunique() != 27:
        raise ValueError("Mapping dimensions invalid")
    if not np.allclose(
        mapping.groupby("governorate_code").area_weight.sum().to_numpy(), 1.0, atol=1e-8
    ):
        raise ValueError("Weights do not sum to one")
    audit("pm25", mapping)
    audit("pm10", mapping)


if __name__ == "__main__":
    main()
