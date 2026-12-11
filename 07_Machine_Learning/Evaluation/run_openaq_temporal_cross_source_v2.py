"""Refresh OpenAQ v2 temporal and cross-source readiness artifacts."""

import json
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq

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
V2 = ROOT / "data/staging/research/openaq_observations_v2"
SPATIAL = ROOT / "data/staging/research/openaq_spatially_enriched_v2_full"
OUT = ROOT / "data/staging/research/openaq_temporal_cross_source_v2"
OUT.mkdir(parents=True, exist_ok=True)
if any(OUT.iterdir()):
    raise SystemExit(f"Refusing to overwrite non-empty output: {OUT}")
obs = pq.read_table(V2 / "observations_all.parquet").to_pandas()
pm = obs[obs.pollutant.eq("pm25") & obs.unit_standard.eq("ug/m3")].copy()
pm["timestamp_utc"] = pd.to_datetime(pm.timestamp_utc, utc=True)
coverage = pd.read_csv(V2 / "sensor_pollutant_temporal_coverage.csv")
pm_coverage = coverage[coverage.pollutant.eq("pm25")].copy()
pm_coverage.to_csv(OUT / "pm25_sensor_temporal_coverage.csv", index=False)
profiles = (
    pm.groupby(["sensor_id", "location_id", "location_name"], dropna=False)
    .agg(
        observation_variants=("observation_variant_id", "nunique"),
        unique_timestamps=("timestamp_utc", "nunique"),
        first_utc=("timestamp_utc", "min"),
        last_utc=("timestamp_utc", "max"),
        governorate_labels=(
            "governorate",
            lambda s: "|".join(sorted(set(str(x) for x in s.dropna()))),
        ),
    )
    .reset_index()
)
profiles.to_csv(OUT / "pm25_sensor_profiles.csv", index=False)

spatial = pq.read_table(
    SPATIAL / "observations_spatially_enriched_candidate.parquet"
).to_pandas()
spatial_pm = spatial[
    spatial.pollutant.eq("pm25") & spatial.governorate_enriched.notna()
].copy()
cams_path = SPATIAL / "openaq_cams_eac4_spatially_qualified_exploratory.parquet"
cams = pq.read_table(cams_path).to_pandas()
cams.to_parquet(
    OUT / "openaq_cams_eac4_governorate_period_matched.parquet", index=False
)
matched_ids = (
    set(cams.observation_variant_id.dropna().astype(str))
    if len(cams) and "observation_variant_id" in cams
    else set()
)
unmatched = spatial_pm[
    ~spatial_pm.observation_variant_id.astype(str).isin(matched_ids)
].copy()
unmatched.to_parquet(
    OUT / "openaq_pm25_spatially_qualified_unmatched_to_cams.parquet", index=False
)

weather_path = (
    ROOT
    / "data/analytics/cross_source_analysis/openaq_weather_exact_timestamp_join.csv"
)
weather_summary = {
    "existing_artifact_present": weather_path.exists(),
    "historical_point_in_time_approved": False,
}
weather_overlap = 0
if weather_path.exists():
    w = pd.read_csv(weather_path, low_memory=False)
    w["timestamp_utc"] = pd.to_datetime(w.timestamp, utc=True, errors="coerce")
    w["sensor_id"] = pd.to_numeric(w.sensor_id, errors="coerce").astype("Int64")
    pm["sensor_id_num"] = pd.to_numeric(pm.sensor_id, errors="coerce").astype("Int64")
    v2keys = set(zip(pm.sensor_id_num, pm.timestamp_utc))
    weather_overlap = sum(
        (sid, ts) in v2keys
        for sid, ts in zip(w.sensor_id, w.timestamp_utc)
        if pd.notna(sid) and pd.notna(ts)
    )
    wmatch = w.merge(
        pm[
            [
                "sensor_id_num",
                "timestamp_utc",
                "observation_id",
                "observation_variant_id",
                "pollutant",
                "unit_standard",
            ]
        ].drop_duplicates(),
        left_on=["sensor_id", "timestamp_utc"],
        right_on=["sensor_id_num", "timestamp_utc"],
        how="inner",
        validate="many_to_many",
    )
    wmatch["dataset_status"] = "research_exploratory_not_training_approved"
    wmatch["pit_eligible"] = False
    wmatch.to_csv(OUT / "openaq_weather_v2_overlap_exploratory.csv", index=False)
    weather_summary.update(
        {
            "legacy_weather_rows": len(w),
            "exact_sensor_timestamp_overlaps_with_v2": int(weather_overlap),
            "weather_features": [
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
            "caveat": "Provider/model run vintage and per-response availability are not proven; exact-time alignment alone is not point-in-time eligibility.",
        }
    )

summary = {
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "pm25_observation_variants": int(len(pm)),
    "pm25_unique_event_identities": int(pm.observation_id.nunique()),
    "pm25_sensors": int(pm.sensor_id.nunique()),
    "pm25_locations": int(pm.location_id.nunique()),
    "pm25_governorate_labels_in_raw_source": int(pm.governorate.notna().sum()),
    "pm25_temporal_profiles": len(pm_coverage),
    "pm25_exact_lag_pairs": {
        "1h": int(pm_coverage.exact_1h_pairs.sum()),
        "24h": int(pm_coverage.exact_24h_pairs.sum()),
        "48h": int(pm_coverage.exact_48h_pairs.sum()),
        "168h": int(pm_coverage.exact_168h_pairs.sum()),
    },
    "spatially_qualified_pm25_variants": int(len(spatial_pm)),
    "cams_period_matches": int(len(cams)),
    "spatially_qualified_pm25_without_cams_match": int(len(unmatched)),
    "weather": weather_summary,
    "ml_readiness": {
        "openaq_observation_supervised": {
            "status": "not_training_approved",
            "reason": "Only three PM2.5 sensors across distinct, non-contiguous periods; one location has unresolved coordinate-axis conflict; no nationwide representativeness.",
        },
        "cams_eac4_reanalysis_supervised": {
            "status": "research_candidate_only",
            "reason": "Modeled reanalysis targets, not ground truth; separate semantic track.",
        },
        "cross_source_calibration": {
            "status": "exploratory_only",
            "reason": "Station point vs governorate-area-weighted CAMS period means; spatial supports differ.",
        },
        "operational_forecasting": {
            "status": "not_eligible",
            "reason": "Historical per-response forecast vintage and availability-at-origin evidence is insufficient.",
        },
        "weather_predictors": {
            "status": "exploratory_only_not_pit",
            "reason": "Historical weather artifact lacks proven per-response provider/model initialization and availability time.",
        },
        "training_performed": False,
        "model_registered": False,
        "production_inference_scheduled": False,
    },
}
(OUT / "manifest.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
)
report = ROOT / "docs/reports/ML_OPENAQ_TEMPORAL_AND_CROSS_SOURCE_V2_2026-12-10.md"
lines = [
    "# OpenAQ v2 Temporal Coverage and Cross-Source Assessment",
    "",
    f"Generated: {summary['generated_at_utc']}",
    "",
    "## PM2.5 temporal coverage",
    f"- Observation variants retained: {len(pm)}",
    f"- Unique semantic event identities: {pm.observation_id.nunique()}",
    f"- Independent sensors: {pm.sensor_id.nunique()} across {pm.location_id.nunique()} locations.",
    f"- Exact 1h/24h/48h/168h timestamp pairs: {summary['pm25_exact_lag_pairs']}.",
    "- Coverage is calculated per sensor/pollutant observed window; gaps are not filled and time span is not treated as continuity.",
    "",
    "## CAMS EAC4 matching",
    f"- Spatially qualified PM2.5 variants: {len(spatial_pm)}",
    f"- Timestamp-in-period exploratory matches: {len(cams)}",
    f"- Spatially qualified PM2.5 variants without a CAMS period match: {len(unmatched)}",
    "- These compare station point measurements with governorate-area-weighted modeled period means; not ground truth and not point-to-grid collocation.",
    "",
    "## Weather matching",
    f"- Exact sensor/timestamp overlaps with the legacy weather artifact: {weather_overlap}",
    "- Exploratory only: provider/model vintage and availability-at-origin are not proven.",
    "",
    "## ML readiness",
    "- OpenAQ observation-supervised: not training approved; sparse, multi-period sensor coverage and unresolved spatial conflict.",
    "- CAMS EAC4 supervised: research candidate only, explicitly modeled targets.",
    "- Cross-source calibration: exploratory only due spatial-support differences.",
    "- Operational forecast: not eligible until historical forecast vintages and point-in-time availability are proven.",
    "- No training, model registration, ML Gold publication, DAG/checkpoint changes, or production inference performed.",
    "",
    "## Outputs",
    "- pm25_sensor_temporal_coverage.csv",
    "- pm25_sensor_profiles.csv",
    "- openaq_cams_eac4_governorate_period_matched.parquet",
    "- openaq_pm25_spatially_qualified_unmatched_to_cams.parquet",
    "- openaq_weather_v2_overlap_exploratory.csv (if compatible)",
    "- manifest.json",
]
report.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
print("REPORT", report)
