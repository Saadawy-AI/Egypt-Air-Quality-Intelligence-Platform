"""Fail-closed PIT readiness audit across registered multi-source ML panels.

This audit only reads local panel artifacts. It does not join labels, fit models,
or grant source eligibility.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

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
PANEL_SETTING = Path(
    os.getenv("EAQI_MULTISOURCE_PANEL_OUTPUT", "data/processed/ml_multisource_v4")
)
PANEL_ROOT = PANEL_SETTING if PANEL_SETTING.is_absolute() else ROOT / PANEL_SETTING
OUT = PANEL_ROOT / "pit_readiness_audit"
REPORT_SETTING = Path(
    os.getenv(
        "EAQI_PIT_READINESS_REPORT",
        "docs/reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_2026-12-10.md",
    )
)
REPORT = REPORT_SETTING if REPORT_SETTING.is_absolute() else ROOT / REPORT_SETTING

PANEL_FAMILIES = {
    "eac4_reanalysis_targets": "CAMS_EAC4_REANALYSIS",
    "eac4_reanalysis_weather": "CAMS_EAC4_REANALYSIS",
    "eac4_additional_single_level": "CAMS_EAC4_REANALYSIS",
    "eac4_additional_trace_gases_level60": "CAMS_EAC4_REANALYSIS",
    "eac4_reanalysis_3hourly_targets": "CAMS_EAC4_REANALYSIS",
    "eac4_reanalysis_3hourly_single_level": "CAMS_EAC4_REANALYSIS",
    "eac4_reanalysis_3hourly_trace_gases_level60": "CAMS_EAC4_REANALYSIS",
    "eac4_reanalysis_3hourly_fused_research_matrix": "CAMS_EAC4_REANALYSIS",
    "cams_global_forecast_20261110_20261117_v3_forecast_panel": "CAMS_GLOBAL_FORECAST",
    "cams_global_forecast_20261118_20261125_v1_forecast_panel": "CAMS_GLOBAL_FORECAST",
    "cams_global_analysis_diagnostic": "CAMS_GLOBAL_ANALYSIS",
    "openaq_station_pm25": "OPENAQ_STATION",
    "openaq_measurements_bronze": "OPENAQ_STATION",
    "openaq_station_weather": "OPENAQ_STATION_WEATHER",
    "openaq_pm25_horizon_feature_snapshot": "OPENAQ_DERIVED",
    "open_meteo_air_quality_bronze": "OPEN_METEO_AIR_QUALITY",
    "open_meteo_weather_bronze": "OPEN_METEO_WEATHER",
    "capmas_governorate_dimension": "CAPMAS_GEOGRAPHY",
    "openaq_cams_eac4_cross_source_diagnostics": "CROSS_SOURCE_DIAGNOSTIC",
}


def _non_null_count(frame: pd.DataFrame, column: str) -> int:
    return int(frame[column].notna().sum()) if column in frame else 0


def _true_count(frame: pd.DataFrame, column: str) -> int:
    return int(frame[column].fillna(False).astype(bool).sum()) if column in frame else 0


def _verified_availability_count(frame: pd.DataFrame) -> int:
    if "available_at_utc" not in frame or "availability_verified" not in frame:
        return 0
    available = frame["available_at_utc"].notna()
    verified = frame["availability_verified"].fillna(False).astype(bool)
    return int((available & verified).sum())


def _source_blockers(family: str, frame: pd.DataFrame) -> list[str]:
    blockers: list[str] = []
    if family == "CAMS_EAC4_REANALYSIS":
        blockers.append("retrospective_reanalysis_not_operational_forecast_vintage")
    elif family == "CAMS_GLOBAL_ANALYSIS":
        blockers.append("analysis_product_not_forecast_vintage")
    elif family in {
        "CAMS_GLOBAL_FORECAST",
        "OPEN_METEO_AIR_QUALITY",
        "OPEN_METEO_WEATHER",
    }:
        if _non_null_count(frame, "retrieved_at_utc") != len(frame):
            blockers.append("retrieval_timestamp_missing_for_some_or_all_rows")
        if _verified_availability_count(frame) != len(frame):
            blockers.append("provider_availability_timestamp_not_verified_for_all_rows")
        if _true_count(frame, "availability_verified") != len(frame):
            blockers.append("availability_not_verified_for_all_rows")
        if _non_null_count(frame, "model_run_id") != len(frame):
            blockers.append("response_bound_model_run_id_missing_for_some_or_all_rows")
        if family == "OPEN_METEO_AIR_QUALITY":
            blockers.append(
                "current_archive_does_not_bind_model_metadata_to_exact_response"
            )
        if family == "OPEN_METEO_WEATHER":
            blockers.append("weather_provider_run_metadata_not_supplied")
    elif family == "OPENAQ_STATION":
        if _non_null_count(frame, "retrieved_at_utc") != len(frame):
            blockers.append("source_retrieval_timestamp_missing_for_some_or_all_rows")
        if _verified_availability_count(frame) != len(frame):
            blockers.append(
                "observation_availability_timestamp_not_verified_for_all_rows"
            )
        blockers.append("station_sensor_and_coordinate_qa_not_approved")
        blockers.append("station_point_support_not_national_governorate_support")
    elif family == "OPENAQ_STATION_WEATHER":
        blockers.append("station_weather_is_not_an_independent_pollution_label")
    elif family == "OPENAQ_DERIVED":
        blockers.append("derived_features_require_source_level_requalification")
    elif family == "CROSS_SOURCE_DIAGNOSTIC":
        blockers.append("diagnostic_pairings_are_not_training_labels")
    elif family == "CAPMAS_GEOGRAPHY":
        blockers.append("geography_dimension_is_join_metadata_not_a_predictor_or_label")
    return blockers


def audit_panel(name: str, frame: pd.DataFrame, family: str) -> dict[str, Any]:
    rows = len(frame)
    retrieved = _non_null_count(frame, "retrieved_at_utc")
    available = _non_null_count(frame, "available_at_utc")
    verified = _true_count(frame, "availability_verified")
    verified_available = _verified_availability_count(frame)
    model_runs = _non_null_count(frame, "model_run_id")
    explicit_pit = _true_count(frame, "point_in_time_eligible")
    eligibility = (
        frame["eligibility_status"].astype(str).value_counts().to_dict()
        if "eligibility_status" in frame
        else {}
    )
    return {
        "panel": name,
        "source_family": family,
        "rows": int(rows),
        "retrieved_at_present_rows": retrieved,
        "available_at_field_present_rows": available,
        "availability_verified_rows": verified,
        "verified_provider_availability_rows": verified_available,
        "model_run_id_present_rows": model_runs,
        "explicit_pit_eligible_rows": explicit_pit,
        "eligibility_status_counts": {str(k): int(v) for k, v in eligibility.items()},
        "pit_ready_rows": 0,
        "blockers": _source_blockers(family, frame),
    }


def run_audit() -> dict[str, Any]:
    registry = json.loads(
        (PANEL_ROOT / "panel_manifest.json").read_text(encoding="utf-8")
    )
    results = []
    missing_registry_panels = []
    for name, family in PANEL_FAMILIES.items():
        meta = registry.get("panels", {}).get(name)
        if meta is None:
            missing_registry_panels.append(name)
            continue
        path = ROOT / meta["file"]
        frame = pd.read_parquet(path)
        if len(frame) != meta["rows"]:
            raise RuntimeError(
                f"row count mismatch for {name}: {len(frame)} != {meta['rows']}"
            )
        results.append(audit_panel(name, frame, family))

    summary = {
        "schema_version": "1.0",
        "status": "PIT_READINESS_AUDIT_COMPLETE_NO_SOURCE_FAMILY_APPROVED",
        "registered_panels_audited": len(results),
        "missing_registry_panels": missing_registry_panels,
        "total_panel_rows_non_additive": int(sum(item["rows"] for item in results)),
        "pit_ready_rows": 0,
        "source_families": sorted({item["source_family"] for item in results}),
        "panels": results,
        "non_actions": [
            "no source joins or label substitution",
            "no model training or tuning",
            "no Databricks/Azure/cloud jobs or paid compute",
            "no production registry, ML Gold or inference",
            "no Git commit or push",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pit_readiness_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    pd.DataFrame(results).drop(columns=["eligibility_status_counts"]).to_csv(
        OUT / "panel_pit_readiness.csv", index=False
    )
    lines = [
        "# EAQI Multi-Source PIT Readiness Audit",
        "",
        f"- Registered panels audited: {len(results)}",
        f"- Total panel rows (non-additive; source panels overlap): {summary['total_panel_rows_non_additive']:,}",
        "- PIT-ready rows: **0**",
        "- Decision: **no multi-source panel is approved for operational as-of joins or new model training**.",
        "",
        "| Panel | Family | Rows | Retrieved field | Available field | Verified available | Run ID | PIT flag |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for item in results:
        lines.append(
            f"| {item['panel']} | {item['source_family']} | {item['rows']:,} | "
            f"{item['retrieved_at_present_rows']:,} | {item['available_at_field_present_rows']:,} | "
            f"{item['verified_provider_availability_rows']:,} | {item['model_run_id_present_rows']:,} | "
            f"{item['explicit_pit_eligible_rows']:,} |"
        )
    lines += ["", "## Blocking reasons", ""]
    for item in results:
        if item["blockers"]:
            lines.append(f"### {item['panel']}")
            lines.extend(f"- {reason}" for reason in item["blockers"])
            lines.append("")
    lines += [
        "## Interpretation",
        "",
        "Panel row totals are not independent observations: several panels are alternate grains, "
        "derived views, or overlapping representations of the same source records. No cross-source "
        "join was performed. Missing timestamps, provider run IDs, or availability evidence were "
        "not inferred. CAMS EAC4 and CAMS Analysis remain retrospective/diagnostic products; "
        "OpenAQ remains sparse station-point evidence; CAMS Forecast and Open-Meteo remain PIT-blocked "
        "until response-bound provider lineage is proven.",
        "",
        "No model fitting, tuning, cloud action, deployment, registry write, Git commit, or push occurred.",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def file_sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    artifact_paths = [
        OUT / "pit_readiness_summary.json",
        OUT / "panel_pit_readiness.csv",
        REPORT,
    ]
    artifact_manifest = {
        "schema_version": "1.0",
        "status": summary["status"],
        "source_panel_registry_sha256": file_sha256(PANEL_ROOT / "panel_manifest.json"),
        "artifacts": {
            str(path.relative_to(ROOT)): {
                "sha256": file_sha256(path),
                "bytes": path.stat().st_size,
            }
            for path in artifact_paths
        },
    }
    (OUT / "pit_readiness_artifact_manifest.json").write_text(
        json.dumps(artifact_manifest, indent=2), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    result = run_audit()
    print(
        json.dumps(
            {
                "status": result["status"],
                "registered_panels_audited": result["registered_panels_audited"],
                "total_panel_rows_non_additive": result[
                    "total_panel_rows_non_additive"
                ],
                "pit_ready_rows": result["pit_ready_rows"],
                "missing_registry_panels": result["missing_registry_panels"],
                "report": str(REPORT),
                "output": str(OUT),
            },
            indent=2,
        )
    )
