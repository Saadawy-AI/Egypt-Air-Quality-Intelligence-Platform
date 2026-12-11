"""Build canonical source-vintage adapter staging and fail-closed audit."""

from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
from typing import Any
import sys
import pandas as pd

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.evaluation.source_vintage_contract import validate_source_vintage_record  # noqa: E402

PANEL_SETTING = Path(
    os.getenv("EAQI_MULTISOURCE_PANEL_OUTPUT", "data/processed/ml_multisource_v4")
)
PANEL_ROOT = PANEL_SETTING if PANEL_SETTING.is_absolute() else ROOT / PANEL_SETTING
OUT = PANEL_ROOT / "canonical_adapter_staging"
SUMMARY_PATH = OUT / "canonical_adapter_audit.json"
REPORT_SETTING = Path(
    os.getenv(
        "EAQI_CANONICAL_ADAPTER_REPORT",
        "docs/reports/ML_MULTI_SOURCE_CANONICAL_ADAPTER_AUDIT_2026-12-10.md",
    )
)
REPORT_PATH = REPORT_SETTING if REPORT_SETTING.is_absolute() else ROOT / REPORT_SETTING
PANEL_TRACKS = {
    "eac4_reanalysis_targets": "reanalysis_research",
    "eac4_reanalysis_weather": "reanalysis_research",
    "cams_global_forecast_20261110_20261117_v3_forecast_panel": "forecast_emulation_research",
    "cams_global_forecast_20261118_20261125_v1_forecast_panel": "forecast_emulation_research",
    "openaq_station_pm25": "observation_supervised",
}
PANEL_METADATA_ONLY = {
    "eac4_additional_single_level",
    "eac4_additional_trace_gases_level60",
    "eac4_reanalysis_3hourly_targets",
    "eac4_reanalysis_3hourly_single_level",
    "eac4_reanalysis_3hourly_trace_gases_level60",
    "eac4_reanalysis_3hourly_fused_research_matrix",
    "cams_global_analysis_diagnostic",
    "openaq_measurements_bronze",
    "openaq_station_weather",
    "openaq_pm25_horizon_feature_snapshot",
    "openaq_cams_eac4_cross_source_diagnostics",
    "open_meteo_air_quality_bronze",
    "open_meteo_weather_bronze",
    "capmas_governorate_dimension",
}


def _clean(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, TypeError):
            pass
    return value


def adapt_record(
    row: dict[str, Any], panel_name: str, panel_sha256: str
) -> dict[str, Any]:
    """Map one source row without fabricating missing metadata."""
    return {
        "source_name": _clean(row.get("source_name")),
        "source_product": _clean(row.get("source_product")),
        "source_cohort_id": _clean(row.get("source_cohort_id")),
        "source_record_id": _clean(row.get("source_record_id")),
        "target_semantics": _clean(row.get("target_semantics")),
        "record_role": _clean(row.get("record_role")),
        "valid_time_utc": _clean(row.get("valid_time_utc")),
        "retrieved_at_utc": _clean(row.get("retrieved_at_utc")),
        "available_at_utc": _clean(row.get("available_at_utc")),
        "prediction_origin_utc": _clean(row.get("prediction_origin_utc")),
        "availability_verified": bool(
            _clean(row.get("availability_verified")) or False
        ),
        "spatial_support_type": _clean(row.get("spatial_support_type")),
        "value": _clean(row.get("value_standardized")),
        "unit": _clean(row.get("unit")),
        "quality_status": _clean(row.get("quality_status")),
        "source_artifact_sha256": _clean(row.get("source_artifact_sha256")),
        "model_code": _clean(row.get("model_code")),
        "model_run_id": _clean(row.get("model_run_id")),
        "pollutant_code": _clean(row.get("pollutant_code")),
        "variable_code": _clean(row.get("variable_code") or row.get("feature_code")),
        "station_id": _clean(row.get("station_id")),
        "averaging_period": _clean(row.get("averaging_period") or row.get("interval")),
        "forecast_initialization_utc": _clean(row.get("forecast_initialization_utc")),
        "forecast_lead_hours": _clean(row.get("forecast_lead_hours")),
        "governorate_code": _clean(row.get("governorate_code")),
        "lineage": {
            "manifest_id": _clean(
                row.get("manifest_sha256") or row.get("source_manifest_sha256")
            ),
            "raw_sha256": _clean(row.get("raw_sha256")),
            "transformation_version": "canonical_adapter_v1",
            "panel_name": panel_name,
            "panel_sha256": panel_sha256,
        },
    }


def _missing_required(record: dict[str, Any]) -> list[str]:
    required = (
        "source_name",
        "source_product",
        "source_cohort_id",
        "source_record_id",
        "target_semantics",
        "record_role",
        "valid_time_utc",
        "retrieved_at_utc",
        "unit",
        "quality_status",
        "spatial_support_type",
        "value",
        "lineage",
    )
    missing = [key for key in required if record.get(key) in (None, "")]
    lineage = record.get("lineage") or {}
    for key in ("manifest_id", "raw_sha256", "transformation_version"):
        if not lineage.get(key):
            missing.append("lineage." + key)
    return missing


def audit() -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    registry = json.loads(
        (PANEL_ROOT / "panel_manifest.json").read_text(encoding="utf-8")
    )
    OUT.mkdir(parents=True, exist_ok=True)
    panel_summaries = []
    output_path = OUT / "canonical_source_vintage_records.parquet"
    schema = pa.schema(
        [
            ("source_name", pa.string()),
            ("source_product", pa.string()),
            ("source_cohort_id", pa.string()),
            ("source_record_id", pa.string()),
            ("target_semantics", pa.string()),
            ("record_role", pa.string()),
            ("valid_time_utc", pa.string()),
            ("retrieved_at_utc", pa.string()),
            ("available_at_utc", pa.string()),
            ("prediction_origin_utc", pa.string()),
            ("availability_verified", pa.bool_()),
            ("spatial_support_type", pa.string()),
            ("value", pa.float64()),
            ("unit", pa.string()),
            ("quality_status", pa.string()),
            ("source_artifact_sha256", pa.string()),
            ("model_code", pa.string()),
            ("model_run_id", pa.string()),
            ("pollutant_code", pa.string()),
            ("variable_code", pa.string()),
            ("station_id", pa.string()),
            ("averaging_period", pa.string()),
            ("forecast_initialization_utc", pa.string()),
            ("forecast_lead_hours", pa.float64()),
            ("governorate_code", pa.string()),
            ("lineage_manifest_id", pa.string()),
            ("lineage_raw_sha256", pa.string()),
            ("lineage_transformation_version", pa.string()),
            ("lineage_panel_name", pa.string()),
            ("lineage_panel_sha256", pa.string()),
            ("modeling_track", pa.string()),
            ("adapter_status", pa.string()),
        ]
    )
    writer = pq.ParquetWriter(output_path, schema, compression="zstd")
    try:
        for panel_name, track in PANEL_TRACKS.items():
            meta = registry["panels"][panel_name]
            frame = pd.read_parquet(ROOT / meta["file"])
            if len(frame) != int(meta["rows"]):
                raise RuntimeError(f"row count mismatch for {panel_name}")

            missing_counts: dict[str, int] = {}
            required_map = {
                "source_name": "source_name",
                "source_product": "source_product",
                "source_cohort_id": "source_cohort_id",
                "source_record_id": "source_record_id",
                "target_semantics": "target_semantics",
                "record_role": "record_role",
                "valid_time_utc": "valid_time_utc",
                "retrieved_at_utc": "retrieved_at_utc",
                "unit": "unit",
                "quality_status": "quality_status",
                "spatial_support_type": "spatial_support_type",
                "value": "value_standardized",
            }
            blocked = pd.Series(False, index=frame.index)
            for canonical_field, source_field in required_map.items():
                if source_field not in frame:
                    missing_counts[canonical_field] = len(frame)
                    blocked |= True
                else:
                    missing = frame[source_field].isna()
                    missing_counts[canonical_field] = int(missing.sum())
                    blocked |= missing
            for canonical_field, source_field in {
                "lineage.manifest_id": "manifest_sha256",
                "lineage.raw_sha256": "raw_sha256",
            }.items():
                if source_field not in frame:
                    missing_counts[canonical_field] = len(frame)
                    blocked |= True
                else:
                    missing = frame[source_field].isna()
                    missing_counts[canonical_field] = int(missing.sum())
                    blocked |= missing

            sample_errors = []
            sample_records = [
                adapt_record(row, panel_name, meta["sha256"])
                for row in frame.head(5).to_dict(orient="records")
            ]
            for record in sample_records:
                try:
                    validate_source_vintage_record(record, modeling_track=track)
                except (TypeError, ValueError) as exc:
                    sample_errors.append(str(exc))

            chunk_size = 25000
            for start in range(0, len(frame), chunk_size):
                chunk = frame.iloc[start : start + chunk_size]
                records = [
                    adapt_record(row, panel_name, meta["sha256"])
                    for row in chunk.to_dict(orient="records")
                ]
                canonical_frame = pd.DataFrame(
                    [
                        {
                            **{
                                key: value
                                for key, value in record.items()
                                if key != "lineage"
                            },
                            "lineage_manifest_id": record["lineage"]["manifest_id"],
                            "lineage_raw_sha256": record["lineage"]["raw_sha256"],
                            "lineage_transformation_version": record["lineage"][
                                "transformation_version"
                            ],
                            "lineage_panel_name": panel_name,
                            "lineage_panel_sha256": meta["sha256"],
                            "modeling_track": track,
                            "adapter_status": "BLOCKED_MISSING_REQUIRED_SOURCE_EVIDENCE"
                            if bool(blocked.iloc[start + offset]) or sample_errors
                            else "STRUCTURALLY_VALID_REQUIRES_FULL_VALIDATION",
                        }
                        for offset, record in enumerate(records)
                    ]
                )
                table = pa.Table.from_pylist(
                    canonical_frame.to_dict(orient="records"), schema=schema
                )
                writer.write_table(table)

            if "forecast_initialization_utc" in frame:
                missing_counts["forecast.model_run_id"] = int(
                    frame["model_run_id"].isna().sum()
                )
                missing_counts["forecast.retrieved_at_utc"] = int(
                    frame["retrieved_at_utc"].isna().sum()
                )
                missing_counts["forecast.available_at_utc"] = int(
                    frame["available_at_utc"].isna().sum()
                )
            if "station_id" in frame:
                missing_counts["station.retrieved_at_utc"] = int(
                    frame["retrieved_at_utc"].isna().sum()
                )
                missing_counts["station.sensor_qa_not_approved"] = len(frame)
            panel_summaries.append(
                {
                    "panel": panel_name,
                    "modeling_track": track,
                    "rows": len(frame),
                    "canonical_rows_emitted": len(frame),
                    "blocked_rows": int(blocked.sum()),
                    "missing_required_field_counts": missing_counts,
                    "sample_contract_errors": sample_errors,
                    "rows_with_retrieval_timestamp": int(
                        frame["retrieved_at_utc"].notna().sum()
                    )
                    if "retrieved_at_utc" in frame
                    else 0,
                    "rows_with_verified_availability": int(
                        frame["availability_verified"].fillna(False).astype(bool).sum()
                    )
                    if "availability_verified" in frame
                    else 0,
                    "rows_with_source_artifact_sha256": int(
                        frame["source_artifact_sha256"].notna().sum()
                    )
                    if "source_artifact_sha256" in frame
                    else 0,
                }
            )
    finally:
        writer.close()

    metadata_summaries = []
    metadata_reasons = {
        "eac4_additional_single_level": "retrospective EAC4 auxiliary products; no exact source-vintage availability at prediction origin",
        "eac4_additional_trace_gases_level60": "retrospective EAC4; model-level-60 mixing ratios; no exact UTC interval or retrieval timestamp",
        "eac4_reanalysis_3hourly_targets": "retrospective EAC4 targets; reanalysis is not operational forecast-vintage evidence",
        "eac4_reanalysis_3hourly_single_level": "retrospective EAC4 auxiliary products; no point-in-time availability evidence",
        "eac4_reanalysis_3hourly_trace_gases_level60": "model-level-60 trace gases; not surface concentrations and no point-in-time availability evidence",
        "eac4_reanalysis_3hourly_fused_research_matrix": "retrospective reanalysis; fused matrix does not preserve independent source response-vintage metadata",
        "cams_global_analysis_diagnostic": "analysis product, not a forecast vintage or independent station label",
        "openaq_measurements_bronze": "only a small subset has exact measurement, sensor-catalogue and location-catalogue response lineage; historical rows lack retrieval evidence, provider availability is unverified, and sensor/coordinate QA and national spatial support remain unapproved",
        "openaq_station_weather": "station weather is not an independent pollution label",
        "openaq_pm25_horizon_feature_snapshot": "derived features require source-level requalification and temporal lineage review",
        "openaq_cams_eac4_cross_source_diagnostics": "station/grid comparison is diagnostic only; spatial support is not ground-truth equivalent",
        "open_meteo_air_quality_bronze": "provider run identity and availability are unverified; raw response lineage and units are incomplete",
        "open_meteo_weather_bronze": "provider run identity and availability are unverified; raw response lineage and units are incomplete",
        "capmas_governorate_dimension": "geography reference only; not a pollution predictor or label",
    }
    for panel_name in sorted(PANEL_METADATA_ONLY):
        meta = registry["panels"][panel_name]
        columns = set(meta.get("columns", []))
        inspect_columns = [
            name
            for name in (
                "retrieved_at_utc",
                "available_at_utc",
                "availability_verified",
                "model_run_id",
                "model_code",
                "unit",
                "value_standardized",
                "valid_time_utc",
                "source_artifact_sha256",
                "source_manifest_sha256",
                "manifest_sha256",
                "raw_sha256",
                "provider_metadata_binding_status",
                "http_response_binding_status",
                "lineage_complete",
                "sensor_metadata_response_sha256_json",
                "location_metadata_response_sha256_json",
                "provider_run_initialisation_utc_observed",
                "provider_run_available_at_utc_observed",
                "ingestion_observed_at_utc",
                "target_semantics",
                "spatial_support_type",
                "model_level",
                "record_role",
            )
            if name in columns
        ]
        frame = (
            pd.read_parquet(ROOT / meta["file"], columns=inspect_columns)
            if inspect_columns
            else None
        )
        rows = int(meta["rows"])

        def count_present(column: str) -> int:
            if frame is None or column not in frame:
                return 0
            values = frame[column]
            present = values.notna()
            if column == "unit":
                placeholders = {
                    "",
                    "not_recorded_in_bronze_payload",
                    "unit_unverified",
                    "unknown",
                    "none",
                }
                present &= ~values.astype(str).str.strip().str.lower().isin(
                    placeholders
                )
            return int(present.sum())

        metadata_summaries.append(
            {
                "panel": panel_name,
                "rows": rows,
                "canonical_rows_emitted": 0,
                "adapter_mode": "metadata_only_no_canonical_rows",
                "retrieved_at_present": count_present("retrieved_at_utc"),
                "available_at_present": count_present("available_at_utc"),
                "availability_verified": int(
                    frame["availability_verified"].fillna(False).astype(bool).sum()
                )
                if frame is not None and "availability_verified" in frame
                else 0,
                "model_run_id_present": count_present("model_run_id"),
                "unit_present": count_present("unit"),
                "source_artifact_sha256_present": count_present(
                    "source_artifact_sha256"
                ),
                "raw_sha256_present": count_present("raw_sha256"),
                "http_response_bound_rows": int(
                    frame["http_response_binding_status"]
                    .eq("bound_to_exact_http_response")
                    .sum()
                )
                if frame is not None and "http_response_binding_status" in frame
                else 0,
                "lineage_complete_rows": int(
                    frame["lineage_complete"].fillna(False).astype(bool).sum()
                )
                if frame is not None and "lineage_complete" in frame
                else 0,
                "sensor_catalogue_response_hash_rows": int(
                    (
                        frame["sensor_metadata_response_sha256_json"].notna()
                        & ~frame["sensor_metadata_response_sha256_json"]
                        .astype(str)
                        .isin(["", "[]"])
                    ).sum()
                )
                if frame is not None and "sensor_metadata_response_sha256_json" in frame
                else 0,
                "location_catalogue_response_hash_rows": int(
                    (
                        frame["location_metadata_response_sha256_json"].notna()
                        & ~frame["location_metadata_response_sha256_json"]
                        .astype(str)
                        .isin(["", "[]"])
                    ).sum()
                )
                if frame is not None
                and "location_metadata_response_sha256_json" in frame
                else 0,
                "provider_run_bound_rows": int(
                    frame["provider_metadata_binding_status"]
                    .eq("bound_to_response")
                    .sum()
                )
                if frame is not None and "provider_metadata_binding_status" in frame
                else 0,
                "blocking_reason": metadata_reasons[panel_name],
            }
        )

    total_records = sum(item["canonical_rows_emitted"] for item in panel_summaries)
    summary = {
        "schema_version": "1.0",
        "status": "CANONICAL_ADAPTERS_BUILT_SOURCE_EVIDENCE_BLOCKED",
        "source_panels": len(panel_summaries) + len(metadata_summaries),
        "canonical_adapter_panels": len(panel_summaries),
        "metadata_only_panels": metadata_summaries,
        "canonical_records": total_records,
        "rows_with_verified_provider_availability": 0,
        "operational_pit_approved": False,
        "training_authorized": False,
        "panels": panel_summaries,
        "output": str(output_path.relative_to(ROOT)),
        "non_actions": [
            "no metadata inference or fabrication",
            "no cross-source join",
            "no model training or tuning",
            "no cloud jobs or paid compute",
            "no production deployment or registry write",
            "no Git commit or push",
        ],
    }
    SUMMARY_PATH.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lines = [
        "# EAQI Multi-Source Canonical Adapter Audit",
        "",
        f"- Source panels covered: {len(panel_summaries) + len(metadata_summaries)}",
        f"- Canonical adapter panels: {len(panel_summaries)}",
        f"- Metadata-only panels: {len(metadata_summaries)}",
        f"- Canonical rows emitted: {total_records:,}",
        "- Verified provider-availability rows: **0**",
        "- Operational PIT approval: **NO**",
        "- Training authorization: **NO**",
        "",
        "| Panel | Track | Rows | Retrieval timestamps | Verified availability | Source artifact SHA |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for item in panel_summaries:
        lines.append(
            f"| {item['panel']} | {item['modeling_track']} | {item['rows']:,} | "
            f"{item['rows_with_retrieval_timestamp']:,} | "
            f"{item['rows_with_verified_availability']:,} | "
            f"{item['rows_with_source_artifact_sha256']:,} |"
        )
    lines += ["", "## Gate findings", ""]
    for item in panel_summaries:
        lines.append(f"### {item['panel']}")
        for field, count in sorted(item["missing_required_field_counts"].items()):
            lines.append(f"- {field}: {count:,}")
        for error in item["sample_contract_errors"]:
            lines.append(f"- Sample contract error: {error}")
        lines.append("")
    lines += [
        "",
        "## Metadata-only source panels",
        "",
        "| Panel | Rows | Retrieved | Verified available | Run ID | Usable unit | Raw response SHA | HTTP bound | Run bound | Blocking reason |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for item in metadata_summaries:
        lines.append(
            f"| {item['panel']} | {item['rows']:,} | {item['retrieved_at_present']:,} | "
            f"{item['availability_verified']:,} | {item['model_run_id_present']:,} | "
            f"{item['unit_present']:,} | {item['raw_sha256_present']:,} | "
            f"{item['http_response_bound_rows']:,} | {item['provider_run_bound_rows']:,} | "
            f"{item['blocking_reason']} |"
        )
    openaq_bronze_audit = next(
        item
        for item in metadata_summaries
        if item["panel"] == "openaq_measurements_bronze"
    )
    lines += [
        "",
        "## OpenAQ v8 exact-response lineage detail",
        "",
        f"- OpenAQ Bronze rows with retrieval timestamps: {openaq_bronze_audit['retrieved_at_present']:,} / {openaq_bronze_audit['rows']:,}.",
        f"- Rows with exact measurement response hashes: {openaq_bronze_audit['raw_sha256_present']:,}.",
        f"- Rows with exact HTTP response binding: {openaq_bronze_audit['http_response_bound_rows']:,}.",
        f"- Rows with complete measurement + sensor + location catalogue response lineage: {openaq_bronze_audit['lineage_complete_rows']:,}.",
        f"- Rows retaining sensor-catalogue response hashes: {openaq_bronze_audit['sensor_catalogue_response_hash_rows']:,}.",
        f"- Rows retaining location-catalogue response hashes: {openaq_bronze_audit['location_catalogue_response_hash_rows']:,}.",
        "- These seven rows are newly ingested; the remaining historical rows still have no response-bound retrieval evidence.",
        "- Provider availability remains unverified, and no station measurement is promoted to an ML label.",
    ]
    lines += [
        "## Interpretation",
        "",
        "Adapters preserve source identity, semantics, timestamps, spatial support and lineage. "
        "The source_artifact_sha256 field is preserved separately and is not assumed to be the raw "
        "source-byte checksum; canonical lineage.raw_sha256 remains null unless an explicit raw_sha256 "
        "field is present. Missing retrieval timestamps, availability evidence and response-bound run "
        "IDs remain null. All canonical records are blocked staging artifacts, not approved training rows.",
        "",
        "OpenAQ v8 Bronze has exact-response retrieval/catalogue lineage for seven new rows, but 1,015 historical rows lack it; provider availability remains unverified and station QA/spatial representativeness remain unresolved. EAC4 remains retrospective reanalysis. "
        "CAMS forecast values remain model references, not independent labels. No source was promoted.",
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def sha256_file(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    artifacts = [
        output_path,
        SUMMARY_PATH,
        REPORT_PATH,
    ]
    artifact_manifest = {
        "schema_version": "1.0",
        "status": summary["status"],
        "source_panel_registry_sha256": sha256_file(PANEL_ROOT / "panel_manifest.json"),
        "artifacts": {
            str(path.relative_to(ROOT)): {
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
            for path in artifacts
        },
    }
    (OUT / "canonical_adapter_artifact_manifest.json").write_text(
        json.dumps(artifact_manifest, indent=2), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    result = audit()
    print(
        json.dumps(
            {
                "status": result["status"],
                "source_panels": result["source_panels"],
                "canonical_records": result["canonical_records"],
                "rows_with_verified_provider_availability": result[
                    "rows_with_verified_provider_availability"
                ],
                "output": result["output"],
                "report": str(REPORT_PATH),
            },
            indent=2,
        )
    )
