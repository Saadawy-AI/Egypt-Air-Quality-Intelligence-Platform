"""Spatially qualify OpenAQ v2 and produce explicitly exploratory CAMS matches."""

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
OBS = ROOT / "data/staging/research/openaq_observations_v2/observations_all.parquet"
SPATIAL = (
    ROOT
    / "data/staging/research/openaq_spatial_assignment_v1/location_governorate_spatial_candidates.csv"
)
CAMS = (
    ROOT
    / "data/staging/research/cams_eac4_reanalysis_supervised_v1/targets_long_all.parquet"
)
OUT = ROOT / "data/staging/research/openaq_spatially_enriched_v2_full"
OUT.mkdir(parents=True, exist_ok=True)
if any(OUT.iterdir()):
    raise SystemExit(f"Refusing to overwrite non-empty output: {OUT}")
obs = pq.read_table(OBS).to_pandas()
sp = pd.read_csv(SPATIAL)[
    [
        "location_id",
        "candidate_governorate",
        "status",
        "direct_polygon_governorate",
        "swapped_coordinate_governorate",
    ]
]
sp = sp.rename(
    columns={
        "candidate_governorate": "governorate_spatial_candidate",
        "status": "spatial_assignment_status",
    }
)
obs["location_id"] = pd.to_numeric(obs["location_id"], errors="coerce").astype("Int64")
sp["location_id"] = pd.to_numeric(sp["location_id"], errors="coerce").astype("Int64")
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
    obs.pollutant.eq("pm25")
    & obs.unit_standard.eq("ug/m3")
    & obs.governorate_enriched.notna()
].copy()
pm["timestamp_utc"] = pd.to_datetime(pm.timestamp_utc, utc=True)
cam = pq.read_table(CAMS).to_pandas()
cam = cam[cam.pollutant.astype(str).str.upper().isin(["PM25", "PM2.5"])].copy()
cam["interval_start_utc"] = pd.to_datetime(cam.interval_start_utc, utc=True)
cam["interval_end_utc"] = pd.to_datetime(cam.interval_end_utc, utc=True)
cam["gov_key"] = cam.governorate_name.astype(str).str.casefold().str.strip()
pm["gov_key"] = pm.governorate_enriched.astype(str).str.casefold().str.strip()
pieces = []
for gov, group in pm.groupby("gov_key"):
    cg = cam[cam.gov_key.eq(gov)]
    for _, row in group.iterrows():
        hit = cg[
            (cg.interval_start_utc <= row.timestamp_utc)
            & (row.timestamp_utc < cg.interval_end_utc)
        ]
        for _, cr in hit.iterrows():
            pieces.append(
                {
                    "observation_id": row.observation_id,
                    "observation_variant_id": row.observation_variant_id,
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
        columns=["observation_id", "sensor_id", "timestamp_utc", "governorate"]
    )
matched.to_parquet(
    OUT / "openaq_cams_eac4_spatially_qualified_exploratory.parquet", index=False
)
summary = {
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "input_observation_variants": int(len(obs)),
    "validated_governorate_rows": int(obs.governorate_enriched.notna().sum()),
    "new_candidate_assignments": int(obs.governorate_assignment_is_candidate.sum()),
    "rows_quarantined_for_spatial_conflict_or_ambiguity": int(
        obs.spatial_review_required.sum()
    ),
    "unresolved_governorate_rows": int(obs.governorate_enriched.isna().sum()),
    "pm25_spatially_qualified_rows": int(len(pm)),
    "qualified_exploratory_cams_matches": int(len(matched)),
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
    "interpretation": "OpenAQ point measurements and governorate-area-weighted CAMS EAC4 period means are not spatially equivalent and CAMS EAC4 is modeled reanalysis, not ground truth.",
}
(OUT / "manifest.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
)
report = (
    ROOT / "docs/reports/OPENAQ_SPATIAL_ENRICHMENT_AND_CAMS_MATCH_V2_FULL_2026-12-10.md"
)
report.write_text(
    "# OpenAQ v2 spatial enrichment and CAMS exploratory matching\n\n"
    f"Generated: {summary['generated_at_utc']}\n\n"
    "## Spatial QA\n"
    f"- Input observation variants: {summary['input_observation_variants']}\n"
    f"- Rows with validated governorate assignment: {summary['validated_governorate_rows']}\n"
    f"- New assignments from existing CAPMAS point-in-polygon evidence: {summary['new_candidate_assignments']}\n"
    f"- Rows held for spatial review: {summary['rows_quarantined_for_spatial_conflict_or_ambiguity']}\n"
    f"- Unresolved governorate rows: {summary['unresolved_governorate_rows']}\n"
    f"- PM2.5 rows spatially qualified: {summary['pm25_spatially_qualified_rows']}\n\n"
    "## CAMS EAC4 exploratory matching\n"
    f"- Timestamp-in-period matches: {summary['qualified_exploratory_cams_matches']}\n"
    f"- Matched sensors: {summary['matched_sensors']}\n"
    "- Interpretation remains station-point observation vs governorate-area-weighted modeled period mean; not ground truth, not point-to-grid collocation, and not point-in-time eligible.\n\n"
    "## Guardrails\n"
    "- Coordinate-axis swaps are not applied automatically.\n"
    "- Unresolved or ambiguous spatial assignments remain unassigned.\n"
    "- Source observations are unchanged; no ML training approval is granted.\n",
    encoding="utf-8",
)
print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
