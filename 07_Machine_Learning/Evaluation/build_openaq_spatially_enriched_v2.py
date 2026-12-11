from pathlib import Path
import json
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
BASE = ROOT / "data/staging/research/openaq_observations_v1/observations_all.parquet"
SPATIAL = (
    ROOT
    / "data/staging/research/openaq_spatial_assignment_v1/location_governorate_spatial_candidates.csv"
)
CAMS = (
    ROOT
    / "data/staging/research/cams_eac4_reanalysis_supervised_v1/targets_long_all.parquet"
)
OUT = ROOT / "data/staging/research/openaq_spatially_enriched_v2"
OUT.mkdir(parents=True, exist_ok=True)
obs = pq.ParquetFile(BASE).read().to_pandas()
sp = pd.read_csv(SPATIAL)[["location_id", "candidate_governorate", "status"]]
sp = sp.rename(
    columns={
        "candidate_governorate": "governorate_spatial_candidate",
        "status": "spatial_assignment_status",
    }
)
obs = obs.merge(sp, on="location_id", how="left", validate="many_to_one")
obs["governorate_original"] = obs["governorate"]
trusted = obs.spatial_assignment_status.eq(
    "unique_polygon_match_consistent_with_existing_label"
)
obs["governorate_enriched"] = obs.governorate_spatial_candidate.where(trusted)
obs["governorate_assignment_method"] = (
    "CAPMAS_point_in_polygon_validated_against_existing_label"
)
obs.loc[~trusted, "governorate_assignment_method"] = (
    "unresolved_spatial_conflict_or_ambiguity"
)
obs["spatial_review_required"] = ~trusted
obs["governorate_assignment_is_candidate"] = (
    obs.governorate_original.isna() & obs.governorate_enriched.notna()
)
obs.to_parquet(OUT / "observations_spatially_enriched_candidate.parquet", index=False)
pm = obs[
    obs.pollutant.astype(str).str.lower().isin(["pm2.5", "pm25"])
    & obs.unit_standard.eq("ug/m3")
    & obs.governorate_enriched.notna()
].copy()
pm["timestamp_utc"] = pd.to_datetime(pm.timestamp_utc, utc=True)
cam = pq.ParquetFile(CAMS).read().to_pandas()
cam = cam[cam.pollutant.astype(str).str.upper().isin(["PM25", "PM2.5"])].copy()
cam["interval_start_utc"] = pd.to_datetime(cam.interval_start_utc, utc=True)
cam["interval_end_utc"] = pd.to_datetime(cam.interval_end_utc, utc=True)
cam["gov_key"] = cam.governorate_name.astype(str).str.casefold().str.strip()
pm["gov_key"] = pm.governorate_enriched.astype(str).str.casefold().str.strip()
pieces = []
for gov, g in pm.groupby("gov_key"):
    c = cam[cam.gov_key.eq(gov)]
    for _, row in g.iterrows():
        hit = c[
            (c.interval_start_utc <= row.timestamp_utc)
            & (row.timestamp_utc < c.interval_end_utc)
        ]
        for _, cr in hit.iterrows():
            pieces.append(
                {
                    "sensor_id": row.sensor_id,
                    "location_id": row.location_id,
                    "location_name": row.location_name,
                    "latitude": row.latitude,
                    "longitude": row.longitude,
                    "timestamp_utc": row.timestamp_utc,
                    "governorate": row.governorate_enriched,
                    "governorate_assignment_method": row.governorate_assignment_method,
                    "openaq_value_ug_m3": float(row.value),
                    "cams_value_ug_m3": float(cr.value),
                    "difference_openaq_minus_cams_ug_m3": float(row.value)
                    - float(cr.value),
                    "cams_period": cr.period,
                    "cams_interval_start_utc": cr.interval_start_utc,
                    "cams_interval_end_utc": cr.interval_end_utc,
                    "cams_spatial_support_type": cr.spatial_support_type,
                    "cams_target_semantics": cr.target_semantics,
                    "match_semantics": "station_point_observation_vs_governorate_area_weighted_reanalysis_period_mean",
                    "point_in_time_eligible": False,
                    "ground_truth_equivalent": False,
                }
            )
matched = pd.DataFrame(pieces)
if matched.empty:
    matched = pd.DataFrame(
        columns=["sensor_id", "location_id", "timestamp_utc", "governorate"]
    )
matched.to_parquet(
    OUT / "openaq_cams_eac4_spatially_qualified_exploratory.parquet", index=False
)
summary = {
    "input_observation_rows": int(len(obs)),
    "pm25_observation_rows": int(
        len(obs[obs.pollutant.astype(str).str.lower().isin(["pm2.5", "pm25"])])
    ),
    "original_governorate_non_null_rows": int(obs.governorate_original.notna().sum()),
    "validated_governorate_rows": int(obs.governorate_enriched.notna().sum()),
    "new_candidate_assignments": int(obs.governorate_assignment_is_candidate.sum()),
    "rows_quarantined_for_spatial_conflict": int(obs.spatial_review_required.sum()),
    "unresolved_governorate_rows": int(obs.governorate_enriched.isna().sum()),
    "qualified_exploratory_matches": int(len(matched)),
    "matched_sensors": int(matched.sensor_id.nunique()) if len(matched) else 0,
    "spatially_excluded_location_ids": sorted(
        obs.loc[obs.spatial_review_required, "location_id"]
        .dropna()
        .astype(int)
        .unique()
        .tolist()
    ),
    "source_dataset_modified": False,
    "training_approval": False,
    "pit_eligible": False,
}
(OUT / "manifest.json").write_text(
    json.dumps(summary, indent=2, default=str), encoding="utf-8"
)
report = ROOT / "docs/reports/OPENAQ_SPATIAL_ENRICHMENT_AND_CAMS_MATCH_V2_2026-12-10.md"
report.write_text(
    "# OpenAQ spatial enrichment and CAMS exploratory matching v2\n\nGenerated: 2026-12-10\n\n"
    + "## Spatial QA\n"
    + f"- Source rows: {len(obs)}; explicit governorate labels before QA: {summary['original_governorate_non_null_rows']}\n"
    + f"- Rows with validated governorate after polygon/label agreement: {summary['validated_governorate_rows']}\n"
    + f"- New candidate assignments from CAPMAS point-in-polygon: {summary['new_candidate_assignments']}\n"
    + f"- Rows quarantined for coordinate/spatial conflict: {summary['rows_quarantined_for_spatial_conflict']}\n"
    + "- A location whose direct coordinates fall in Alexandria but whose swapped coordinates fall in Cairo was excluded from enrichment; its original label was preserved only as source metadata, not trusted as a spatial assignment.\n\n"
    + "## CAMS exploratory match\n"
    + f"- Exact UTC PM2.5 observations inside CAMS governorate-period intervals: {len(matched)}\n"
    + "- Comparison remains station point observation vs governorate-area-weighted modeled reanalysis; not ground truth and not PIT eligible.\n\n## Outputs\n"
    + "- observations_spatially_enriched_candidate.parquet\n- openaq_cams_eac4_spatially_qualified_exploratory.parquet\n- manifest.json\n",
    encoding="utf-8",
)
print(json.dumps(summary, indent=2, default=str))
