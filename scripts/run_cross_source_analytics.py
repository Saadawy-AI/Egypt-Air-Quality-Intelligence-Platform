from __future__ import annotations
import json
import math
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
OUT = ROOT / "data" / "analytics" / "cross_source_analysis"
OUT.mkdir(parents=True, exist_ok=True)

recent = pd.read_json(
    ROOT / "data/staging/openaq_pm25_recent_30d_20261123.jsonl", lines=True
)
recent["timestamp"] = pd.to_datetime(recent["timestamp"], utc=True, errors="coerce")
recent["pm25_ug_m3"] = pd.to_numeric(
    recent["data"].map(lambda x: x.get("value")), errors="coerce"
)
recent["sensor_id"] = recent["metadata"].map(lambda x: x.get("sensor_id"))
recent["location_id"] = recent["metadata"].map(lambda x: x.get("location_id"))
recent["coverage_pct"] = pd.to_numeric(
    recent["metadata"].map(lambda x: x.get("coverage_percent")), errors="coerce"
)
weather = pd.read_csv(
    ROOT
    / "data/staging/research/openaq_weather_reanalysis_cairo_best_match_20260907_20261118.csv"
)
weather["timestamp"] = pd.to_datetime(
    weather["window_start"], utc=True, errors="coerce"
)
weather_cols = [
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "precipitation",
    "surface_pressure",
    "wind_speed_10m",
    "wind_direction_10m",
    "cloud_cover",
]
for c in weather_cols:
    weather[c] = pd.to_numeric(weather[c], errors="coerce")
if recent.timestamp.duplicated().any() or weather.timestamp.duplicated().any():
    raise ValueError("Duplicate timestamps found; refusing ambiguous exact-time join.")
joined = recent.merge(
    weather[["timestamp"] + weather_cols],
    on="timestamp",
    how="inner",
    validate="one_to_one",
)
joined.to_csv(OUT / "openaq_weather_exact_timestamp_join.csv", index=False)
weather_corr = []
for c in weather_cols:
    z = joined[["pm25_ug_m3", c]].dropna()
    weather_corr.append(
        {
            "weather_variable": c,
            "n_exact_pairs": int(len(z)),
            "pearson_r": float(z.pm25_ug_m3.corr(z[c])) if len(z) >= 30 else None,
            "spearman_rho": float(z.pm25_ug_m3.corr(z[c], method="spearman"))
            if len(z) >= 30
            else None,
        }
    )
weather_corr = pd.DataFrame(weather_corr)
weather_corr.to_csv(OUT / "openaq_weather_correlations.csv", index=False)

weather_meta = json.loads(
    (
        ROOT
        / "data/staging/research/openaq_weather_reanalysis_cairo_best_match_20260907_20261118.json"
    ).read_text(encoding="utf-8")
)
station = recent[
    ["latitude", "longitude", "sensor_id", "location_id"]
].drop_duplicates()
if len(station) != 1:
    raise ValueError(f"Expected one recent station; got {len(station)}")
slat, slon = float(station.iloc[0].latitude), float(station.iloc[0].longitude)
wlat, wlon = float(weather_meta["latitude"]), float(weather_meta["longitude"])
R = 6371.0088
p1, p2 = math.radians(slat), math.radians(wlat)
dp = math.radians(wlat - slat)
dl = math.radians(wlon - slon)
a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
distance_km = 2 * R * math.asin(math.sqrt(a))

hist = pd.read_json(ROOT / "data/staging/openaq_pm25_historical.jsonl", lines=True)
hist = hist[hist.governorate.eq("Cairo")].copy()
hist["valid_time_utc"] = pd.to_datetime(
    hist.timestamp, utc=True, errors="coerce"
).dt.tz_localize(None)
hist["openaq_pm25_ug_m3"] = pd.to_numeric(
    hist.data.map(lambda x: x.get("value")), errors="coerce"
)
hist["sensor_id"] = hist.metadata.map(lambda x: x.get("sensor_id"))
hist = hist[hist.sensor_id.astype(str).eq("7041505")]
hist_hour = hist.groupby("valid_time_utc", as_index=False).agg(
    openaq_pm25_ug_m3=("openaq_pm25_ug_m3", "mean"),
    openaq_sensor_rows=("openaq_pm25_ug_m3", "count"),
)
cams_payload = json.loads(
    (ROOT / "data/analytics/cams_eac4_snapshot.json").read_text(encoding="utf-8")
)
if (
    cams_payload.get("validation_status") != "passed"
    or cams_payload.get("independent_monthly_verification") != "passed"
):
    raise RuntimeError("CAMS EAC4 source validation gates did not pass.")
cams_hourly = pd.DataFrame(cams_payload["hourly"])
cams_hourly["valid_time_utc"] = pd.to_datetime(
    cams_hourly.valid_time_utc, errors="coerce"
)
cams_cairo = cams_hourly[
    cams_hourly.governorate_code.astype(str).str.zfill(2).eq("01")
][["valid_time_utc", "pm25_ug_m3", "spatial_coverage_percent", "effective_grid_cells"]]
cams_join = hist_hour.merge(
    cams_cairo, on="valid_time_utc", how="inner", validate="one_to_one"
)
cams_join.to_csv(OUT / "openaq_cams_eac4_exact_timestamp_join.csv", index=False)
if len(cams_join):
    diff = cams_join.pm25_ug_m3 - cams_join.openaq_pm25_ug_m3
    cams_comparison = {
        "n_exact_timestamp_pairs": int(len(cams_join)),
        "start_utc": str(cams_join.valid_time_utc.min()),
        "end_utc": str(cams_join.valid_time_utc.max()),
        "pearson_r": float(cams_join.openaq_pm25_ug_m3.corr(cams_join.pm25_ug_m3)),
        "spearman_rho": float(
            cams_join.openaq_pm25_ug_m3.corr(cams_join.pm25_ug_m3, method="spearman")
        ),
        "mean_bias_cams_minus_openaq_ug_m3": float(diff.mean()),
        "mae_ug_m3": float(diff.abs().mean()),
        "rmse_ug_m3": float(np.sqrt(np.mean(np.square(diff)))),
        "openaq_mean_ug_m3": float(cams_join.openaq_pm25_ug_m3.mean()),
        "cams_eac4_mean_ug_m3": float(cams_join.pm25_ug_m3.mean()),
    }
else:
    cams_comparison = {"n_exact_timestamp_pairs": 0}

global_monthly = pd.read_csv(
    ROOT
    / "data/processed/analytics_backfill/cams_global_pm25_2025-12_2026-11/fact_governorate_air_quality_monthly.csv"
)
global_monthly.to_csv(OUT / "cams_global_monthly_profile.csv", index=False)
global_profile = {
    "rows": int(len(global_monthly)),
    "governorates": int(global_monthly.governorate_code.nunique()),
    "months": int(global_monthly.month_start_date.nunique()),
    "period_start": str(global_monthly.month_start_date.min()),
    "period_end": str(global_monthly.month_start_date.max()),
    "rows_temporal_coverage_100pct": int(
        (global_monthly.temporal_coverage_pct == 100).sum()
    ),
    "rows_spatial_coverage_100pct": int(
        (global_monthly.spatial_coverage_pct == 100).sum()
    ),
    "note": "CAMS Global monthly model product; not temporally overlapping with CAMS EAC4 Jan-2024 and not a station observation.",
}
kpis = {
    "analysis_generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
    "openaq_recent_station": {
        "rows": int(len(recent)),
        "valid_pm25_rows": int(recent.pm25_ug_m3.notna().sum()),
        "unique_sensors": int(recent.sensor_id.nunique()),
        "start_utc": str(recent.timestamp.min()),
        "end_utc": str(recent.timestamp.max()),
        "station_latitude": slat,
        "station_longitude": slon,
    },
    "weather_reanalysis": {
        "rows": int(len(weather)),
        "start_utc": str(weather.timestamp.min()),
        "end_utc": str(weather.timestamp.max()),
        "weather_grid_latitude": wlat,
        "weather_grid_longitude": wlon,
        "station_to_weather_grid_distance_km": round(distance_km, 2),
        "exact_timestamp_pairs": int(len(joined)),
        "join_coverage_within_weather_period_pct": float(
            len(joined)
            / max(
                1,
                int(
                    recent.timestamp.between(
                        weather.timestamp.min(), weather.timestamp.max()
                    ).sum()
                ),
            )
            * 100
        ),
        "correlations": weather_corr.to_dict("records"),
        "interpretation": "Exploratory temporal association only: weather grid point is about 43 km from the OpenAQ sensor, so this is not a co-located station-weather validation and is not causal.",
    },
    "cams_eac4_vs_openaq": {
        **cams_comparison,
        "cams_eac4_source_validation": cams_payload.get("validation_status"),
        "cams_eac4_independent_monthly_verification": cams_payload.get(
            "independent_monthly_verification"
        ),
        "spatial_comparison_caveat": "Governorate area-weighted reanalysis compared with one OpenAQ sensor; spatial supports differ.",
        "temporal_comparison": "Exact UTC timestamps only; no interpolation.",
    },
    "cams_global_monthly": global_profile,
    "overall_readiness": "CROSS_SOURCE_ANALYTICS_PARTIAL",
    "blockers": [
        "OpenAQ recent 30-day file contains one sensor only; it does not represent all 27 governorates.",
        "Weather reanalysis point is approximately 43 km from the OpenAQ sensor; weather correlations are exploratory regional proxies.",
        "CAMS EAC4 Jan-2024 vs OpenAQ exact-time comparison is one governorate/sensor and one month; it is not nationwide model validation.",
        "CAMS Global monthly product covers Dec-2025 to Nov-2026 and cannot be directly compared with Jan-2024 EAC4.",
        "No independent, co-located regulatory-grade ground-monitor network has been qualified for nationwide validation.",
    ],
}
(OUT / "cross_source_kpis.json").write_text(
    json.dumps(kpis, indent=2, ensure_ascii=False), encoding="utf-8"
)
weather_lines = "\n".join(
    f"| {r.weather_variable} | {r.n_exact_pairs} | {r.pearson_r:.3f} | {r.spearman_rho:.3f} |"
    for r in weather_corr.itertuples(index=False)
)
report = f"""# EAQI Cross-Source Analytics Report

## Scope
This report combines only local, previously retrieved artifacts. No new API extraction was performed.
All timestamp joins are exact UTC joins; no interpolation, forward fill, or backfill is used.

## OpenAQ PM2.5 vs weather reanalysis
- OpenAQ: {len(recent):,} records, one sensor, {recent.timestamp.min()} to {recent.timestamp.max()}.
- Weather reanalysis: {len(weather):,} hourly rows, {weather.timestamp.min()} to {weather.timestamp.max()}.
- Exact timestamp pairs: {len(joined):,}.
- Sensor-to-weather-grid distance: {distance_km:.2f} km.
- Exploratory temporal association only; not co-located validation and not causal.

| Weather variable | Exact pairs | Pearson r | Spearman rho |
|---|---:|---:|---:|
{weather_lines}

## OpenAQ Cairo vs CAMS EAC4 Cairo
- Exact UTC pairs: {cams_comparison.get("n_exact_timestamp_pairs", 0):,}.
- Period: {cams_comparison.get("start_utc", "n/a")} to {cams_comparison.get("end_utc", "n/a")}.
- Pearson r: {cams_comparison.get("pearson_r", float("nan")):.3f}.
- Spearman rho: {cams_comparison.get("spearman_rho", float("nan")):.3f}.
- Mean bias (CAMS EAC4 minus OpenAQ): {cams_comparison.get("mean_bias_cams_minus_openaq_ug_m3", float("nan")):.2f} µg/m³.
- MAE: {cams_comparison.get("mae_ug_m3", float("nan")):.2f} µg/m³.
- RMSE: {cams_comparison.get("rmse_ug_m3", float("nan")):.2f} µg/m³.
- One Cairo OpenAQ sensor is compared with governorate area-weighted CAMS EAC4; spatial supports differ.

## CAMS Global monthly profile
- Rows: {global_profile["rows"]}; governorates: {global_profile["governorates"]}; months: {global_profile["months"]}.
- Period: {global_profile["period_start"]} to {global_profile["period_end"]}.
- 100% temporal coverage rows: {global_profile["rows_temporal_coverage_100pct"]}.
- 100% spatial coverage rows: {global_profile["rows_spatial_coverage_100pct"]}.
- Separate product and period; not directly comparable with Jan-2024 EAC4.

## Readiness conclusion
**CROSS_SOURCE_ANALYTICS_PARTIAL.** Defensible exploratory comparisons are now available, but not complete nationwide co-located validation.

Remaining blockers:
1. OpenAQ recent coverage is one sensor only.
2. Weather point and OpenAQ sensor are separated by about 43 km.
3. CAMS EAC4/OpenAQ overlap covers one governorate and one month.
4. CAMS Global monthly and EAC4 periods differ.
5. A qualified independent regulatory-grade monitor dataset is needed for nationwide validation.

## Output files
- openaq_weather_exact_timestamp_join.csv
- openaq_weather_correlations.csv
- openaq_cams_eac4_exact_timestamp_join.csv
- cams_global_monthly_profile.csv
- cross_source_kpis.json
- CROSS_SOURCE_ANALYTICS_REPORT.md
"""
(OUT / "CROSS_SOURCE_ANALYTICS_REPORT.md").write_text(report, encoding="utf-8")
print(
    json.dumps(
        {
            "status": "PASS",
            "output_dir": str(OUT),
            "files": sorted(x.name for x in OUT.iterdir()),
            "kpis": kpis,
        },
        indent=2,
        ensure_ascii=False,
    )
)
