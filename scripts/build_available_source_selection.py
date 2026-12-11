"""Build a checksum-verified selection of currently available EAQI source tracks.

This is a local, read-only packaging step. It does not merge distinct source
semantics, call provider APIs, trigger ingestion, train models, or start cloud
compute.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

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
PANEL_MANIFEST = ROOT / "data/processed/ml_multisource_v9/panel_manifest.json"
PIT_SUMMARY = (
    ROOT
    / "data/processed/ml_multisource_v9/pit_readiness_audit/pit_readiness_summary.json"
)
DERIVED_ROOT = (
    ROOT / "data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1"
)
DERIVED_MANIFEST = DERIVED_ROOT / "manifest.research_training_approved.json"
APPROVAL_PATH = (
    ROOT
    / "07_Machine_Learning/Training/training_release_approval_eaqi_five_day_research.json"
)
COHORT_PATH = DERIVED_ROOT / "training_cohort_5day_26gov.parquet"
MODEL_ROOT = (
    ROOT / "07_Machine_Learning/Models/research/eaqi_five_day_emulation/"
    "b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2"
)
MODEL_BUNDLE = MODEL_ROOT / "model_bundle.json"
OUTPUT_ROOT = ROOT / "data/processed/available_sources_v1"
OUTPUT_MANIFEST = OUTPUT_ROOT / "available_source_selection_manifest.json"

PANEL_ROLES = {
    "eac4_reanalysis_targets": (
        "research_target_reference",
        "Available for retrospective modeled-target research only; not ground observations or operational predictors.",
    ),
    "eac4_reanalysis_weather": (
        "research_covariate_reference",
        "Retrospective reanalysis covariates; keep within separate EAC4 research experiments.",
    ),
    "eac4_additional_single_level": (
        "research_covariate_discovery",
        "Retrospective auxiliary fields; use only after variable-specific semantic/unit review.",
    ),
    "eac4_additional_trace_gases_level60": (
        "research_diagnostic_only",
        "Model-level-60 mixing ratios are not surface concentrations; never relabel as surface observations.",
    ),
    "eac4_reanalysis_3hourly_targets": (
        "research_target_reference",
        "Retrospective EAC4 target track; not a forecast-vintage panel.",
    ),
    "eac4_reanalysis_3hourly_single_level": (
        "research_covariate_discovery",
        "Retrospective EAC4 single-level covariates; not point-in-time eligible.",
    ),
    "eac4_reanalysis_3hourly_trace_gases_level60": (
        "research_diagnostic_only",
        "Model-level trace gases require physical/vertical representativeness review.",
    ),
    "eac4_reanalysis_3hourly_fused_research_matrix": (
        "research_exploration_only",
        "Fused retrospective diagnostic matrix; lineage is not sufficient for operational joins.",
    ),
    "cams_global_forecast_20261110_20261117_v3_forecast_panel": (
        "forecast_model_reference",
        "CAMS Global forecast model output for 24h/48h research comparison; not station truth.",
    ),
    "cams_global_forecast_20261118_20261125_v1_forecast_panel": (
        "forecast_model_reference",
        "Separate CAMS Global extension cohort for 24h/48h research comparison; do not silently concatenate cohorts.",
    ),
    "cams_global_analysis_diagnostic": (
        "diagnostic_only",
        "Analysis product, not forecast vintage and not independent observed truth.",
    ),
    "openaq_station_pm25": (
        "observation_reference_pending_qa",
        "Sparse PM2.5 station point data; current sensor/coordinate/owner QA gate has zero approved training rows.",
    ),
    "openaq_station_weather": (
        "station_context_only",
        "Station weather context is not a pollution label.",
    ),
    "openaq_measurements_bronze": (
        "raw_station_reference_pending_qa",
        "Keep raw station records for lineage/QA; do not use as training labels until sensor QA and approval pass.",
    ),
    "openaq_pm25_horizon_feature_snapshot": (
        "derived_diagnostic_only",
        "Derived feature snapshot requires source-level requalification; not an independent label.",
    ),
    "open_meteo_air_quality_bronze": (
        "provider_baseline_archive_not_training_ready",
        "Available raw/model-output archive; response-bound provider run and verified availability are not established.",
    ),
    "open_meteo_weather_bronze": (
        "weather_baseline_archive_not_training_ready",
        "Available weather archive; historical provider vintage/availability evidence is incomplete.",
    ),
    "capmas_governorate_dimension": (
        "geography_reference",
        "Spatial reference only; not a pollutant feature or label.",
    ),
    "openaq_cams_eac4_cross_source_diagnostics": (
        "cross_source_diagnostic_only",
        "Source comparisons are diagnostics; do not promote to labels or model targets.",
    ),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def verify_panel_artifacts(panel_manifest: dict[str, Any]) -> list[dict[str, Any]]:
    panels = panel_manifest.get("panels")
    if not isinstance(panels, dict) or not panels:
        raise ValueError("Panel manifest contains no panel registry.")

    if set(panels) != set(PANEL_ROLES):
        raise ValueError(
            "Panel role map does not match registered panels. "
            f"Unmapped={sorted(set(panels) - set(PANEL_ROLES))}; "
            f"stale={sorted(set(PANEL_ROLES) - set(panels))}"
        )

    verified = []
    for panel_id, spec in sorted(panels.items()):
        relative = Path(spec["file"])
        path = (ROOT / relative).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Panel artifact is missing: {relative}")
        actual_sha = sha256_file(path)
        if actual_sha != spec.get("sha256"):
            raise ValueError(f"SHA-256 mismatch for panel {panel_id}")
        metadata = pq.read_metadata(path)
        actual_rows = int(metadata.num_rows)
        if actual_rows != int(spec["rows"]):
            raise ValueError(
                f"Parquet row-count mismatch for {panel_id}: "
                f"{actual_rows} != {spec['rows']}"
            )
        role, decision = PANEL_ROLES[panel_id]
        verified.append(
            {
                "panel_id": panel_id,
                "path": relative.as_posix(),
                "rows": actual_rows,
                "bytes": int(path.stat().st_size),
                "sha256": actual_sha,
                "columns": int(metadata.num_columns),
                "role": role,
                "use_decision": decision,
            }
        )
    return verified


def verify_primary_research_model() -> dict[str, Any]:
    manifest = load_json(DERIVED_MANIFEST)
    approval = load_json(APPROVAL_PATH)
    bundle = load_json(MODEL_BUNDLE)

    if manifest.get("training_approved") is not True:
        raise ValueError(
            "Derived five-day research cohort is not marked training-approved."
        )
    if approval.get("status") != "approved":
        raise ValueError("Five-day model release approval is not approved.")
    if "noaa_gfs_eac4_emulation_research" not in approval.get("approved_tasks", []):
        raise ValueError(
            "Five-day approval does not include the NOAA GFS → EAC4 research task."
        )
    if manifest.get("operational_forecast_eligible") is not False:
        raise ValueError("Research cohort must remain operationally ineligible.")
    if manifest.get("point_in_time_features_verified") is not False:
        raise ValueError(
            "This cohort must not claim point-in-time feature verification."
        )
    snapshot_id = manifest.get("data_snapshot_id")
    if not snapshot_id or approval.get("data_snapshot_id") != snapshot_id:
        raise ValueError(
            "Training approval and derived cohort snapshot IDs do not match."
        )
    if bundle.get("data_snapshot_id") != snapshot_id:
        raise ValueError("Model bundle and training cohort snapshot IDs do not match.")
    if sha256_file(DERIVED_MANIFEST) != approval.get("dataset_manifest_sha256"):
        raise ValueError(
            "Derived training manifest does not match scoped approval hash."
        )
    if sha256_file(DERIVED_MANIFEST) != bundle.get("dataset_manifest_sha256"):
        raise ValueError("Derived training manifest does not match model bundle hash.")

    cohort_sha = sha256_file(COHORT_PATH)
    expected_cohort = manifest["outputs"]["training_cohort_parquet"]
    if cohort_sha != expected_cohort["sha256"]:
        raise ValueError("Five-day training cohort Parquet hash mismatch.")
    cohort_rows = int(pq.read_metadata(COHORT_PATH).num_rows)
    if cohort_rows != int(expected_cohort["rows"]):
        raise ValueError("Five-day training cohort Parquet row count mismatch.")

    model_files = {}
    for pollutant, spec in bundle["models"].items():
        model_path = (ROOT / spec["model_path"]).resolve()
        actual_sha = sha256_file(model_path)
        if actual_sha != spec["model_sha256"]:
            raise ValueError(f"Model hash mismatch for {pollutant}")
        model_files[pollutant] = {
            "path": model_path.relative_to(ROOT).as_posix(),
            "sha256": actual_sha,
            "algorithm": spec["selected_candidate"],
            "test_model_metrics": spec["test_model"],
            "test_seasonal_baseline_metrics": spec["test_seasonal_baseline"],
            "beats_baseline_on_both_mae_rmse": bool(
                spec["test_both_metrics_gate_passed"]
            ),
        }

    if not all(
        item["beats_baseline_on_both_mae_rmse"] for item in model_files.values()
    ):
        raise ValueError(
            "The five-day research model pair did not clear both baseline metrics."
        )

    return {
        "status": "verified_research_training_artifacts",
        "snapshot_id": snapshot_id,
        "cohort_path": COHORT_PATH.relative_to(ROOT).as_posix(),
        "cohort_sha256": cohort_sha,
        "cohort_rows": cohort_rows,
        "governorates": int(manifest["governorates"]),
        "forecast_origins": int(manifest["forecast_origin_count"]),
        "rows_by_pollutant": manifest["rows_by_pollutant"],
        "feature_count": len(manifest["feature_columns"]),
        "horizon_days": int(manifest["forecast_horizon"].get("forecast_days", 5)),
        "model_bundle_path": MODEL_BUNDLE.relative_to(ROOT).as_posix(),
        "models": model_files,
        "training_approval_path": APPROVAL_PATH.relative_to(ROOT).as_posix(),
        "operational_forecast_eligible": False,
        "point_in_time_features_verified": False,
        "target_semantics": "CAMS_EAC4_MODELED_REANALYSIS_NOT_GROUND_OBSERVATION",
    }


def build_manifest() -> dict[str, Any]:
    panel_manifest = load_json(PANEL_MANIFEST)
    pit_summary = load_json(PIT_SUMMARY)
    panels = verify_panel_artifacts(panel_manifest)
    primary_model = verify_primary_research_model()

    return {
        "schema_version": "1.0.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection_status": "AVAILABLE_RESEARCH_AND_REFERENCE_TRACKS_SELECTED",
        "policy": {
            "do_not_merge_source_semantics": True,
            "do_not_infer_availability": True,
            "do_not_substitute_model_outputs_for_station_labels": True,
            "do_not_treat_cams_open_meteo_as_independent_without_run_identity": True,
            "operational_training_allowed": False,
            "operational_forecast_release_allowed": False,
            "source_panel_row_total_is_non_additive": True,
        },
        "primary_product_track": {
            "name": "five_day_26_governorate_pm25_pm10_research_emulator",
            "feature_source": "NOAA_GFS_0.25_degree_archived_forecast_weather",
            "target_source": "CAMS_EAC4_modeled_reanalysis_PM2.5_PM10",
            "selection": "USE_NOW_FOR_LOCAL_RESEARCH_PROTOTYPE_ONLY",
            "reason": "This is the exact 26-governorate, five-day, three-period cohort with a separate scoped training approval and existing verified model artifacts.",
            "research_model": primary_model,
            "product_contract": {
                "governorates": 26,
                "excluded_governorate": "Damietta",
                "forecast_days": 5,
                "periods": ["morning", "midday", "evening_night"],
                "pollutants": ["PM25", "PM10"],
                "period_timezone": "Africa/Cairo",
                "pm_unit": "ug/m3",
            },
        },
        "additional_available_tracks": [
            {
                "track": "cams_global_forecast_research",
                "assets": [
                    "cams_global_forecast_20261110_20261117_v3_forecast_panel",
                    "cams_global_forecast_20261118_20261125_v1_forecast_panel",
                ],
                "use": "separate 24h/48h provider-model benchmark only",
                "limits": [
                    "Forecast model outputs, not independent ground truth.",
                    "26/27 governorate grid-cell support in these cohorts.",
                    "Historical canonical panels lack verified provider-availability and exact response-bound retrieval/run lineage.",
                    "Keep v3 and extension cohorts separate unless their full vintage/schema/unit compatibility is revalidated.",
                ],
            },
            {
                "track": "eac4_retrospective_research",
                "assets": [
                    "eac4_reanalysis_targets",
                    "eac4_reanalysis_weather",
                    "eac4_additional_single_level",
                    "eac4_additional_trace_gases_level60",
                    "eac4_reanalysis_3hourly_targets",
                    "eac4_reanalysis_3hourly_single_level",
                    "eac4_reanalysis_3hourly_trace_gases_level60",
                    "eac4_reanalysis_3hourly_fused_research_matrix",
                ],
                "use": "separate retrospective model/seasonal and covariate-discovery track",
                "limits": [
                    "Reanalysis is retrospective, not an operational forecast-vintage predictor.",
                    "EAC4 targets are modeled values, not station observations.",
                    "Model-level trace gases are not surface concentrations.",
                    "Do not fuse this track with live forecast inputs without a new justified design and separate approval.",
                ],
            },
            {
                "track": "openaq_observation_reference",
                "assets": [
                    "openaq_station_pm25",
                    "openaq_station_weather",
                    "openaq_measurements_bronze",
                ],
                "use": "station inventory/QA and local diagnostic reference only",
                "limits": [
                    "No PM10 station label inventory in the latest source qualification.",
                    "Sensor/coordinate/averaging-period and data-owner gate remains open; zero rows are approved as training labels.",
                    "Sparse station-point measurements do not represent all governorate-area averages.",
                ],
            },
            {
                "track": "open_meteo_provider_archive",
                "assets": [
                    "open_meteo_air_quality_bronze",
                    "open_meteo_weather_bronze",
                ],
                "use": "provider baseline/ingestion source, not historical training vintages",
                "limits": [
                    "Current Bronze historical rows are not response-bound to a verified provider run and provider availability time.",
                    "Air Quality and direct CAMS Global share model lineage; do not count them as independent ensemble members.",
                    "The latest local source qualification does not establish five complete days of PM2.5 and PM10 periods for the full product geography.",
                ],
            },
            {
                "track": "geography_and_diagnostics",
                "assets": [
                    "capmas_governorate_dimension",
                    "openaq_pm25_horizon_feature_snapshot",
                    "openaq_cams_eac4_cross_source_diagnostics",
                    "cams_global_analysis_diagnostic",
                ],
                "use": "spatial-reference and QA/diagnostic support only",
                "limits": [
                    "CAPMAS is a geography dimension, not a pollutant predictor/target.",
                    "Derived cross-source views are not independent observations.",
                    "CAMS Analysis is not a forecast-vintage product.",
                ],
            },
        ],
        "verified_source_panels": panels,
        "panel_count": len(panels),
        "panel_rows_non_additive": sum(item["rows"] for item in panels),
        "pit_audit": {
            "summary_path": PIT_SUMMARY.relative_to(ROOT).as_posix(),
            "registered_panels": int(
                pit_summary.get(
                    "registered_panels_audited", pit_summary.get("registered_panels", 0)
                )
            ),
            "pit_ready_rows": int(pit_summary.get("pit_ready_rows", 0)),
            "status": pit_summary.get("decision", pit_summary.get("status")),
            "operational_training_allowed": False,
        },
        "not_selected_yet": {
            "official_station_deliveries": ["CHMESR", "EEAA"],
            "reason": "No actual station inventory/measurement release has been received in the local workspace.",
            "future_candidates": ["NASA GEOS-CF", "ECMWF AIFS-COMPO"],
            "reason_candidates": "No complete, qualified machine-readable Egypt cohort is currently staged.",
        },
        "execution_boundary": {
            "provider_api_calls": 0,
            "kafka_or_event_hubs_publications": 0,
            "airflow_or_databricks_jobs": 0,
            "paid_cloud_compute": False,
            "model_training_performed": False,
            "deployment_or_registry_write": False,
            "git_commit_or_push": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT_MANIFEST)
    args = parser.parse_args()
    manifest = build_manifest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": manifest["selection_status"],
                "panel_count": manifest["panel_count"],
                "panel_rows_non_additive": manifest["panel_rows_non_additive"],
                "primary_cohort_rows": manifest["primary_product_track"][
                    "research_model"
                ]["cohort_rows"],
                "primary_snapshot_id": manifest["primary_product_track"][
                    "research_model"
                ]["snapshot_id"],
                "operational_forecast_eligible": False,
                "output": str(args.output.resolve()),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
