import json
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
OBS = ROOT / "data/staging/research/openaq_observations_v1/observations_all.parquet"
CAMS = (
    ROOT
    / "data/staging/research/cams_eac4_reanalysis_supervised_v1/targets_long_all.parquet"
)
OUT = ROOT / "data/staging/research/openaq_temporal_cross_source_v1"
OUT.mkdir(parents=True, exist_ok=True)
REPORT = ROOT / "docs/reports/ML_OPENAQ_TEMPORAL_AND_CROSS_SOURCE_V1_2026-12-09.md"
REPORT.parent.mkdir(parents=True, exist_ok=True)
obs = pq.read_table(OBS).to_pandas()
obs["timestamp_utc"] = pd.to_datetime(obs["timestamp_utc"], utc=True, errors="coerce")
obs = obs.dropna(subset=["timestamp_utc"])
cam = pq.read_table(CAMS).to_pandas()
cam["interval_start_utc"] = pd.to_datetime(
    cam["interval_start_utc"], utc=True, errors="coerce"
)
cam["interval_end_utc"] = pd.to_datetime(
    cam["interval_end_utc"], utc=True, errors="coerce"
)
cam["pollutant_key"] = cam["pollutant"].astype(str).str.lower()
coverage = []
for (sid, poll), g in obs.groupby(["sensor_id", "pollutant"], dropna=False):
    ts = pd.DatetimeIndex(sorted(g.timestamp_utc.dropna().unique()))
    if not len(ts):
        continue
    full = pd.date_range(ts.min().floor("h"), ts.max().ceil("h"), freq="h", tz="UTC")
    present = pd.DatetimeIndex(ts.floor("h").unique())
    absent = full.difference(present)
    runs = []
    if len(absent):
        s = prev = absent[0]
        n = 1
        for x in absent[1:]:
            if x - prev == pd.Timedelta(hours=1):
                n += 1
            else:
                runs.append(n)
                n = 1
            prev = x
        runs.append(n)
    coverage.append(
        {
            "sensor_id": int(sid),
            "pollutant": poll,
            "unit": g.unit_standard.dropna().iloc[0]
            if g.unit_standard.notna().any()
            else None,
            "location_id": int(g.location_id.dropna().iloc[0])
            if g.location_id.notna().any()
            else None,
            "location_name": g.location_name.dropna().iloc[0]
            if g.location_name.notna().any()
            else None,
            "governorate": g.governorate.dropna().iloc[0]
            if g.governorate.notna().any()
            else None,
            "n_observations": len(g),
            "unique_observation_hours": len(present),
            "first_utc": ts.min().isoformat(),
            "last_utc": ts.max().isoformat(),
            "expected_hourly_slots": len(full),
            "missing_hour_slots": len(absent),
            "hourly_slot_coverage": len(present) / len(full) if len(full) else None,
            "median_gap_between_observations_hours": float(
                pd.Series(ts).diff().dropna().dt.total_seconds().median() / 3600
            )
            if len(ts) > 1
            else None,
            "longest_missing_run_hours": max(runs, default=0),
            "missing_runs_count": len(runs),
        }
    )
cov = pd.DataFrame(coverage).sort_values(["pollutant", "sensor_id"])
cov.to_csv(OUT / "sensor_pollutant_hourly_coverage.csv", index=False)

# PM2.5 continuity: no imputation.
pm = obs[
    (obs.pollutant.astype(str).str.lower().isin(["pm2.5", "pm25"]))
    & (obs.unit_standard == "ug/m3")
].copy()
pm_rows = []
for (sid, loc), g in pm.groupby(["sensor_id", "location_id"], dropna=False):
    ts = pd.DatetimeIndex(sorted(g.timestamp_utc.unique()))
    hrs = pd.DatetimeIndex(pd.Series(ts).dt.floor("h").drop_duplicates())
    full = (
        pd.date_range(hrs.min(), hrs.max(), freq="h", tz="UTC")
        if len(hrs)
        else pd.DatetimeIndex([], tz="UTC")
    )
    miss = full.difference(hrs)
    pm_rows.append(
        {
            "sensor_id": int(sid),
            "location_id": int(loc) if pd.notna(loc) else None,
            "location_name": g.location_name.dropna().iloc[0]
            if g.location_name.notna().any()
            else None,
            "governorate": g.governorate.dropna().iloc[0]
            if g.governorate.notna().any()
            else None,
            "observations": len(g),
            "unique_hours": len(hrs),
            "expected_hour_slots": len(full),
            "hourly_coverage": len(hrs) / len(full) if len(full) else None,
            "missing_hours": len(miss),
            "exact_1h_pairs": int(
                (pd.Series(ts).diff() == pd.Timedelta(hours=1)).sum()
            ),
            "exact_24h_pairs": int(
                (pd.Series(ts).diff() == pd.Timedelta(hours=24)).sum()
            ),
            "training_readiness": "not_approved_sparse_irregular_research_only",
        }
    )
pmprof = pd.DataFrame(pm_rows)
pmprof.to_csv(OUT / "pm25_continuity_assessment.csv", index=False)

# Exact local period and explicit governorate matching only; CAMS is area-weighted.
local = pm.timestamp_utc.dt.tz_convert("Africa/Cairo")
pm["local_date"] = local.dt.strftime("%Y-%m-%d")
h = local.dt.hour
pm["period"] = h.map(
    lambda x: (
        "morning" if 6 <= x < 12 else ("midday" if 12 <= x < 18 else "evening_night")
    )
)
pm["gov_key"] = pm.governorate.astype("string").str.strip().str.casefold()
cam["gov_key"] = cam.governorate_name.astype("string").str.strip().str.casefold()
cam["date_key"] = cam.period_start_date.astype(str)
cam["period_key"] = cam.period.astype(str)
cm = cam[cam.pollutant_key.isin(["pm25", "pm2.5"])].copy()
merged = pm.merge(
    cm,
    left_on=["gov_key", "local_date", "period"],
    right_on=["gov_key", "date_key", "period_key"],
    how="inner",
    suffixes=("_openaq", "_cams"),
)
if len(merged):
    merged["observation_minus_cams_ug_m3"] = merged.value_openaq.astype(
        float
    ) - merged.value_cams.astype(float)
    merged["match_semantics"] = (
        "station_ground_observation_vs_governorate_area_weighted_CAMS_EAC4_period_mean"
    )
    merged["spatial_method"] = "explicit_governorate_name_assignment_only"
    merged["not_ground_truth_equivalent"] = True
    merged["pit_eligible"] = False
    cols = [
        c
        for c in [
            "sensor_id",
            "location_id",
            "location_name",
            "latitude",
            "longitude",
            "timestamp_utc",
            "local_date",
            "period",
            "governorate",
            "governorate_name",
            "pollutant",
            "value_openaq",
            "value_cams",
            "unit_standard",
            "unit_cams",
            "interval_start_utc",
            "interval_end_utc",
            "observation_minus_cams_ug_m3",
            "match_semantics",
            "spatial_method",
            "not_ground_truth_equivalent",
            "pit_eligible",
            "source_record_id",
            "source_dataset_version",
        ]
        if c in merged.columns
    ]
    merged[cols].to_parquet(
        OUT / "openaq_cams_eac4_governorate_period_matched.parquet", index=False
    )
else:
    pd.DataFrame({"status": ["no eligible explicit-governorate matches"]}).to_parquet(
        OUT / "openaq_cams_eac4_governorate_period_matched.parquet", index=False
    )
match_summary = {
    "pm25_openaq_rows": len(pm),
    "rows_with_governorate": int(pm.governorate.notna().sum()),
    "rows_without_governorate": int(pm.governorate.isna().sum()),
    "governorate_period_matches": len(merged),
    "unique_matched_sensors": int(merged.sensor_id.nunique()) if len(merged) else 0,
    "unique_matched_governorates": int(merged.governorate_name.nunique())
    if len(merged)
    else 0,
    "match_interpretation": "descriptive only; station point observation vs area-weighted modeled period mean",
}

# Existing exact-time weather join: quantify overlap, retain exploratory label.
weather_path = (
    ROOT
    / "data/analytics/cross_source_analysis/openaq_weather_exact_timestamp_join.csv"
)
weather_summary = {
    "existing_artifact_present": weather_path.exists(),
    "artifact_is_historical_pit_approved": False,
}
weather_overlap = 0
if weather_path.exists():
    w = pd.read_csv(weather_path, low_memory=False)
    if {"sensor_id", "timestamp", "pm25_ug_m3"}.issubset(w.columns):
        w["timestamp_utc"] = pd.to_datetime(w.timestamp, utc=True, errors="coerce")
        v1keys = set(zip(pm.sensor_id.astype("Int64"), pm.timestamp_utc))
        weather_overlap = sum(
            (sid, ts) in v1keys
            for sid, ts in zip(w.sensor_id, w.timestamp_utc)
            if pd.notna(sid) and pd.notna(ts)
        )
        wk = w.merge(
            pm[
                [
                    "sensor_id",
                    "timestamp_utc",
                    "pollutant",
                    "unit_standard",
                    "governorate",
                ]
            ].drop_duplicates(),
            on=["sensor_id", "timestamp_utc"],
            how="inner",
            suffixes=("_legacy", "_v1"),
        )
        wk["pit_eligible"] = False
        wk["dataset_status"] = "research_exploratory_not_training_approved"
        wk.to_csv(OUT / "openaq_weather_v1_overlap_exploratory.csv", index=False)
    weather_summary.update(
        {
            "legacy_weather_join_rows": len(w),
            "exact_overlapping_pm25_sensor_timestamp_keys": int(weather_overlap),
            "weather_feature_columns": [
                c
                for c in w.columns
                if c
                in [
                    "temperature_2m",
                    "relative_humidity_2m",
                    "dew_point_2m",
                    "precipitation",
                    "surface_pressure",
                    "wind_speed_10m",
                    "wind_direction_10m",
                    "cloud_cover",
                ]
            ],
            "caveat": "provider model/run initialization and availability are not bound to each individual response; not PIT approved",
        }
    )

readiness = {
    "openaq_observation_supervised": {
        "status": "not_training_approved",
        "reason": "Sparse/irregular PM2.5 series, limited sensors/locations and many missing governorate assignments.",
    },
    "cams_eac4_reanalysis_supervised": {
        "status": "research_candidate_only",
        "reason": "Modeled reanalysis targets; not ground truth and not PIT predictors.",
    },
    "cross_source_calibration": {
        "status": "exploratory_only",
        "reason": "Spatial/temporal support differs; explicit governorate-period comparison only.",
    },
    "operational_forecast": {
        "status": "not_eligible",
        "reason": "No historical forecast-vintage features with proven per-response run, initialization and availability time.",
    },
    "weather_features": {
        "status": "exploratory_only_not_pit",
        "reason": "Existing exact-time join does not prove historical availability at forecast origin.",
    },
    "training_performed": False,
    "model_registered": False,
    "production_inference_scheduled": False,
}
summary = {
    "stage_1_sensor_pollutant_groups": len(cov),
    "stage_1_total_unique_observation_hours": int(cov.unique_observation_hours.sum())
    if len(cov)
    else 0,
    "stage_2_pm25_rows": len(pm),
    "stage_2_pm25_sensor_profiles": len(pmprof),
    "stage_3": match_summary,
    "stage_4": weather_summary,
    "stage_5_readiness": readiness,
}
(OUT / "manifest.json").write_text(
    json.dumps(summary, indent=2, default=str), encoding="utf-8"
)
lines = [
    "# OpenAQ Temporal Coverage and Cross-Source Assessment v1",
    "",
    "Generated: 2026-12-09",
    "",
    "## Stage 1 — Sensor/pollutant temporal coverage",
    f"- Sensor-pollutant groups: {len(cov)}",
    "- Hourly coverage is measured over each sensor/pollutant's own observed time window; gaps are not imputed.",
    "- Detailed output: sensor_pollutant_hourly_coverage.csv",
    "",
    "## Stage 2 — PM2.5 continuity",
    f"- PM2.5 rows: {len(pm)}",
    f"- Sensor/location profiles: {len(pmprof)}",
    "- No interpolation or synthetic observations were created.",
    "",
    "## Stage 3 — OpenAQ ↔ CAMS EAC4",
    f"- PM2.5 observations: {len(pm)}",
    f"- Rows with explicit governorate: {int(pm.governorate.notna().sum())}",
    f"- Exact governorate/date/period matches: {len(merged)}",
    "- Station point observation is compared with governorate-area-weighted CAMS EAC4 period mean; not point-to-grid collocation or ground-truth equivalence.",
    "- All matches remain point-in-time ineligible.",
    "",
    "## Stage 4 — OpenAQ ↔ weather",
    f"- Existing exploratory weather artifact present: {weather_path.exists()}",
    f"- Legacy rows overlapping current v1 PM2.5 sensor/timestamp keys: {weather_overlap}",
    "- Existing weather join remains exploratory because provider vintage and per-response availability are not proven.",
    "",
    "## Stage 5 — ML readiness",
    "- OpenAQ observation-supervised: not approved; sparse/irregular coverage and governorate gaps.",
    "- CAMS EAC4 reanalysis-supervised: research candidate only; explicitly modeled targets.",
    "- Cross-source calibration: exploratory only.",
    "- Operational forecast: not eligible until historical forecast vintages and point-in-time availability are proven.",
    "- No training, registration, ML Gold publication, DAG/checkpoint changes or production inference performed.",
    "",
    "## Outputs",
    "- sensor_pollutant_hourly_coverage.csv",
    "- pm25_continuity_assessment.csv",
    "- openaq_cams_eac4_governorate_period_matched.parquet",
    "- openaq_weather_v1_overlap_exploratory.csv (if compatible)",
    "- manifest.json",
]
REPORT.write_text("\n".join(lines), encoding="utf-8")
print(json.dumps(summary, indent=2, default=str))
print("OUTPUT_DIR", OUT)
print("REPORT", REPORT)
