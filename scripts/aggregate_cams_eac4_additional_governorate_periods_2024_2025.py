from __future__ import annotations
import json
import hashlib
from pathlib import Path
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
import duckdb
import numpy as np
import pandas as pd
import xarray as xr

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
R = ROOT / "data/staging/research"
MAP = (
    ROOT
    / "data/reference/spatial/cams_eac4_v1/ref_cams_eac4_governorate_grid_weights.parquet"
)
OUT = R / "cams_eac4_additional_governorate_aggregation_2024_2025"
TZ = ZoneInfo("Africa/Cairo")
SINGLE = {
    "pm1": "pm1",
    "t2m": "t2m",
    "d2m": "d2m",
    "u10": "u10",
    "v10": "v10",
    "msl": "msl",
    "duaod550": "duaod550",
    "aod550": "aod550",
}
GASES = {"co": "co", "no2": "no2", "no": "no", "go3": "go3", "so2": "so2"}
PERIODS = {
    "morning": (time(6), time(12)),
    "midday": (time(12), time(18)),
    "evening_night": (time(18), time(6)),
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def expected_times(start, end):
    a = pd.Timestamp(start).tz_convert("UTC")
    b = pd.Timestamp(end).tz_convert("UTC")
    first = a.ceil("3h")
    return (
        pd.date_range(first, b, freq="3h", inclusive="left")
        if first < b
        else pd.DatetimeIndex([], tz="UTC")
    )


def boundary(day, t):
    return datetime.combine(day, t, tzinfo=TZ)


def sources_for(year, group):
    if year == 2024 and group == "single":
        folder = R / "cams_eac4_additional_single_level_2024"
        return sorted(folder.glob("2024-*/cams_eac4_single_2024-*.nc"))
    folder = R / f"cams_eac4_additional_{group}_annual_{year}"
    return [folder / f"cams_eac4_{group}_{year}_annual.nc"]


def convert(name, values):
    if name == "pm1":
        return values * 1e9, "ug m-3"
    if name in ("t2m", "d2m"):
        return values - 273.15, "degC"
    if name == "msl":
        return values / 100.0, "hPa"
    if name in ("u10", "v10"):
        return values, "m s-1"
    if name in ("duaod550", "aod550"):
        return values, "1"
    if name in GASES:
        return values, "kg kg-1"
    raise KeyError(name)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    mapping = con.execute("SELECT * FROM read_parquet(?)", [str(MAP)]).fetchdf()
    if len(mapping) != 339 or mapping.governorate_code.nunique() != 27:
        raise ValueError("Spatial map dimensions mismatch")
    if mapping.duplicated(["governorate_code", "grid_cell_id"]).any():
        raise ValueError("Duplicate spatial weights")
    if not np.allclose(
        mapping.groupby("governorate_code").area_weight.sum().to_numpy(), 1, atol=1e-8
    ):
        raise ValueError("Weights do not sum to one")
    overall = {
        "status": "RESEARCH_ONLY_READ_ONLY_DERIVATION",
        "timezone": "Africa/Cairo",
        "native_cadence": "3-hourly UTC",
        "mapping": "cams_eac4_gov_area_weighted_v1",
        "years": {},
    }
    for year in (2024, 2025):
        yout = OUT / str(year)
        yout.mkdir(exist_ok=True)
        yr = {"groups": {}}
        for group, variables in (("single", SINGLE), ("gases", GASES)):
            src = sources_for(year, group)
            if not src or any(not p.exists() for p in src):
                raise FileNotFoundError(f"{year} {group}: missing source files")
            opened = [xr.open_dataset(p) for p in src]
            try:
                ds = (
                    xr.concat(opened, dim="valid_time").sortby("valid_time")
                    if len(opened) > 1
                    else opened[0]
                )
                ts = pd.DatetimeIndex(pd.to_datetime(ds.valid_time.values))
                expected = pd.date_range(
                    f"{year}-01-01", f"{year + 1}-01-01", freq="3h", inclusive="left"
                )
                if (
                    ts.has_duplicates
                    or len(ts) != len(expected)
                    or len(expected.difference(ts))
                    or len(ts.difference(expected))
                ):
                    raise ValueError(
                        f"{year} {group}: timestamp continuity failed expected={len(expected)} actual={len(ts)}"
                    )
                hparts = []
                pparts = []
                stats = {}
                for name, var in variables.items():
                    if var not in ds.data_vars:
                        raise ValueError(f"{year} {group}: missing variable {var}")
                    da = ds[var]
                    if "model_level" in da.dims:
                        if list(np.asarray(ds.model_level.values).reshape(-1)) != [60]:
                            raise ValueError("Gas model level != 60")
                        da = da.squeeze("model_level", drop=True)
                    da = da.transpose("valid_time", "latitude", "longitude")
                    grid = da.to_dataframe(name="raw_value").reset_index()
                    raw = grid.raw_value.to_numpy(dtype="float64")
                    if raw.size == 0 or not np.isfinite(raw).all():
                        raise ValueError(f"{name}: non-finite source grid values")
                    grid["value"], unit = convert(name, raw)
                    grid.drop(columns=["raw_value"], inplace=True)
                    if grid.duplicated(["valid_time", "latitude", "longitude"]).any():
                        raise ValueError(f"{name}: duplicate grid keys")
                    joined = grid.merge(
                        mapping,
                        on=["latitude", "longitude"],
                        how="inner",
                        validate="many_to_many",
                    )
                    if len(joined) != len(ts) * len(mapping):
                        raise ValueError(
                            f"{name}: spatial join count mismatch {len(joined)}"
                        )
                    joined["weighted"] = joined.value * joined.area_weight
                    h = joined.groupby(
                        ["valid_time", "governorate_code", "governorate_name"],
                        as_index=False,
                    ).agg(
                        weighted_sum=("weighted", "sum"),
                        weight_sum=("area_weight", "sum"),
                        spatial_coverage_ratio=("spatial_coverage_ratio", "first"),
                        matched_grid_cells=("grid_cell_id", "nunique"),
                    )
                    h[name] = h.weighted_sum / h.weight_sum
                    h["valid_time"] = pd.to_datetime(h.valid_time, utc=True)
                    if (
                        h.duplicated(["governorate_code", "valid_time"]).any()
                        or h.governorate_code.nunique() != 27
                    ):
                        raise ValueError(f"{name}: invalid governorate output")
                    local = h.valid_time.dt.tz_convert(TZ)
                    h["local_date"] = local.dt.date
                    h["local_hour"] = local.dt.hour
                    h["variable"] = name
                    h["unit"] = unit
                    h["year"] = year
                    h["source_group"] = group
                    h.drop(columns=["weighted_sum", "weight_sum"], inplace=True)
                    hparts.append(h)
                    rec = []
                    for day in sorted(set(h.local_date)):
                        for period, (st, et) in PERIODS.items():
                            endday = (
                                day + timedelta(days=1)
                                if period == "evening_night"
                                else day
                            )
                            exp = expected_times(
                                boundary(day, st), boundary(endday, et)
                            )
                            if not len(exp):
                                raise ValueError(f"No expected samples {day} {period}")
                            for gov in sorted(h.governorate_code.unique()):
                                sub = h[
                                    (h.governorate_code == gov)
                                    & (h.valid_time.isin(exp))
                                ]
                                actual = pd.DatetimeIndex(sub.valid_time)
                                missing = exp.difference(actual)
                                complete = not len(missing) and len(actual) == len(exp)
                                rec.append(
                                    {
                                        "year": year,
                                        "source_group": group,
                                        "variable": name,
                                        "unit": unit,
                                        "governorate_code": gov,
                                        "governorate_name": sub.governorate_name.iloc[0]
                                        if len(sub)
                                        else h.loc[
                                            h.governorate_code == gov,
                                            "governorate_name",
                                        ].iloc[0],
                                        "period_start_date": day.isoformat(),
                                        "period": period,
                                        "expected_samples": len(exp),
                                        "sample_count": len(actual),
                                        "missing_samples": len(missing),
                                        "value_mean": float(sub[name].mean())
                                        if complete
                                        else np.nan,
                                        "spatial_coverage_ratio": float(
                                            sub.spatial_coverage_ratio.iloc[0]
                                        )
                                        if len(sub)
                                        else np.nan,
                                        "is_complete": bool(complete),
                                    }
                                )
                    p = pd.DataFrame(rec)
                    pparts.append(p)
                    stats[name] = {
                        "native_timestamps": len(ts),
                        "source_files": len(src),
                        "grid_values": int(raw.size),
                        "governorate_timestamp_rows": len(h),
                        "period_groups": len(p),
                        "complete_period_groups": int(p.is_complete.sum()),
                        "incomplete_period_groups": int((~p.is_complete).sum()),
                        "unit": unit,
                        "spatial_coverage_min": float(h.spatial_coverage_ratio.min()),
                        "spatial_coverage_max": float(h.spatial_coverage_ratio.max()),
                        "governorates": int(h.governorate_code.nunique()),
                        "duplicate_gov_timestamps": int(
                            h.duplicated(["governorate_code", "valid_time"]).sum()
                        ),
                    }
                    print(
                        f"AGG_OK {year} {group} {name}: rows={len(h)} periods={len(p)} complete={int(p.is_complete.sum())}",
                        flush=True,
                    )
                hourly = pd.concat(hparts, ignore_index=True)
                periods = pd.concat(pparts, ignore_index=True)
                hp = yout / f"{group}_governorate_3hourly.parquet"
                pp = yout / f"{group}_governorate_3period.parquet"
                hourly.to_parquet(hp, index=False)
                periods.to_parquet(pp, index=False)
                yr["groups"][group] = {
                    "variables": stats,
                    "hourly_rows": len(hourly),
                    "period_rows": len(periods),
                    "complete_period_rows": int(periods.is_complete.sum()),
                    "incomplete_period_rows": int((~periods.is_complete).sum()),
                    "hourly_file": hp.name,
                    "period_file": pp.name,
                    "hourly_sha256": sha(hp),
                    "period_sha256": sha(pp),
                }
            finally:
                for obj in opened:
                    obj.close()
        (yout / "aggregation_manifest.json").write_text(
            json.dumps(yr, indent=2), encoding="utf-8"
        )
        overall["years"][str(year)] = {
            "groups": {
                k: {
                    z: v[z]
                    for z in (
                        "hourly_rows",
                        "period_rows",
                        "complete_period_rows",
                        "incomplete_period_rows",
                    )
                }
                for k, v in yr["groups"].items()
            }
        }
    (OUT / "manifest.json").write_text(json.dumps(overall, indent=2), encoding="utf-8")
    print("ADDITIONAL_VARIABLE_SPATIAL_PERIOD_AGGREGATION_PASSED", flush=True)
    print("OUTPUT", OUT, flush=True)


if __name__ == "__main__":
    main()
