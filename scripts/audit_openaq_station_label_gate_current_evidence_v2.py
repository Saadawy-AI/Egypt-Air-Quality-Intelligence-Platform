"""Evaluate current OpenAQ PM2.5 sensor events against the research-label gate.

This runner consumes only frozen local evidence. It creates blocked decision
records where required QA/calibration/owner approvals are absent; it does not
approve sensors or labels.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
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

from ml.evaluation.openaq_station_label_gate import (  # noqa: E402
    evaluate_openaq_station_label_evidence,
)

V9 = ROOT / "data/processed/ml_multisource_v9"
SENSOR_LEDGER = V9 / "openaq_sensor_readiness_v2/sensor_readiness_ledger.csv"
REFERENCE_VIEW = (
    V9 / "openaq_station_reference_v3/openaq_pm25_pm10_reference_event_groups.csv"
)
SPATIAL_AUDIT = (
    ROOT / "data/processed/ml_multisource_v8/openaq_spatial_qa/"
    "historical_station_panel_spatial_audit.csv"
)
LIVE_RUN = (
    ROOT / "data/staging/openaq_live_ingestion/openaq_live_20261210T140401Z_0c86160c"
)
OUTPUT = V9 / "openaq_station_label_gate_v2"
REPORT = ROOT / "docs/reports/OPENAQ_STATION_LABEL_GATE_V2_2026-12-10.md"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_verified_reference(
    reference_frame: pd.DataFrame, sensor_id: str, event_time: str | None
):
    if event_time is None:
        return None
    rows = reference_frame.loc[
        reference_frame["station_id"].astype(str).eq(sensor_id)
        & pd.to_datetime(
            reference_frame["valid_time_utc"], utc=True, errors="coerce"
        ).eq(pd.to_datetime(event_time, utc=True, errors="coerce"))
    ]
    if len(rows) > 1:
        raise RuntimeError(
            f"Multiple reference event groups for sensor/time: {sensor_id}/{event_time}"
        )
    return None if rows.empty else rows.iloc[0].to_dict()


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError(f"Refusing to overwrite versioned gate output: {OUTPUT}")
    for path in (SENSOR_LEDGER, REFERENCE_VIEW, SPATIAL_AUDIT):
        if not path.is_file():
            raise RuntimeError(f"Required evidence artifact is missing: {path}")
    for name in ("ingestion_summary.json", "normalized_records.json"):
        if not (LIVE_RUN / name).is_file():
            raise RuntimeError(
                f"Live OpenAQ evidence file is missing: {LIVE_RUN / name}"
            )

    live_summary_path = LIVE_RUN / "ingestion_summary.json"
    live_records_path = LIVE_RUN / "normalized_records.json"
    live_summary = json.loads(live_summary_path.read_text(encoding="utf-8"))
    live_payload = json.loads(live_records_path.read_text(encoding="utf-8"))
    if live_summary.get("status") != "PUBLISHED_TO_LOCAL_KAFKA":
        raise RuntimeError("The live OpenAQ source run did not complete successfully.")
    records = live_payload.get("records")
    if not isinstance(records, list) or len(records) != live_summary.get(
        "valid_records"
    ):
        raise RuntimeError("Live OpenAQ records do not match their run summary.")
    for record in records:
        if record.get("source") != "openaq":
            raise RuntimeError("Unexpected source in OpenAQ-only live artifact.")

    sensor_ledger = pd.read_csv(SENSOR_LEDGER)
    reference = pd.read_csv(REFERENCE_VIEW)
    spatial = pd.read_csv(SPATIAL_AUDIT)
    sensor_manifest_path = V9 / "openaq_sensor_readiness_v2/artifact_manifest.json"
    reference_manifest_path = V9 / "openaq_station_reference_v3/artifact_manifest.json"
    if not sensor_manifest_path.is_file() or not reference_manifest_path.is_file():
        raise RuntimeError("Sensor/reference artifact manifest is missing.")
    sensor_manifest = json.loads(sensor_manifest_path.read_text(encoding="utf-8"))
    reference_manifest = json.loads(reference_manifest_path.read_text(encoding="utf-8"))
    sensor_entry = sensor_manifest["artifacts"]["sensor_readiness_ledger.csv"]
    reference_entry = reference_manifest["artifacts"][
        "openaq_pm25_pm10_reference_event_groups.csv"
    ]
    if sha256(SENSOR_LEDGER) != sensor_entry["sha256"]:
        raise RuntimeError("Sensor readiness ledger checksum mismatch.")
    if sha256(REFERENCE_VIEW) != reference_entry["sha256"]:
        raise RuntimeError("Reference view v3 checksum mismatch.")
    pm_sensors = sensor_ledger.loc[
        sensor_ledger["parameter_name"].astype(str).str.lower().eq("pm25")
    ].copy()
    spatial["station_id"] = spatial["station_id"].astype(str)
    spatial["location_id"] = spatial["location_id"].astype(str)

    live_pm_by_sensor: dict[str, list[dict]] = {}
    for record in records:
        metadata = record.get("metadata") or {}
        pollutant = str((record.get("data") or {}).get("pollutant") or "").upper()
        if pollutant not in {"PM25", "PM2.5", "PM2_5", "PM10"}:
            continue
        sensor_id = metadata.get("sensor_id")
        if sensor_id is not None:
            live_pm_by_sensor.setdefault(str(sensor_id), []).append(record)

    decisions = []
    for sensor in pm_sensors.to_dict(orient="records"):
        sensor_id = str(sensor["sensor_id"])
        location_id = str(sensor["location_id"])
        live_candidates = sorted(
            live_pm_by_sensor.get(sensor_id, []),
            key=lambda item: str(item.get("timestamp") or ""),
            reverse=True,
        )
        live_record = live_candidates[0] if live_candidates else None
        event_time = live_record.get("timestamp") if live_record else None
        record_metadata = (live_record.get("metadata") or {}) if live_record else {}
        data = (live_record.get("data") or {}) if live_record else {}
        lineage = {}
        measurement_response = {}
        sensor_catalogue_descriptors = []
        location_catalogue_descriptors = []
        if live_record and isinstance(
            record_metadata.get("source_response_lineage_json"), str
        ):
            lineage = json.loads(record_metadata["source_response_lineage_json"])
            measurement_response = lineage.get("measurement_response") or {}
            sensor_catalogue_descriptors = (
                lineage.get("sensor_metadata_responses") or []
            )
            location_catalogue_descriptors = (
                lineage.get("location_metadata_responses") or []
            )
            # Fail closed: the gate must not rely on a single measurement response
            # while losing the sensor/location catalogue responses for this event.
            if not sensor_catalogue_descriptors or not location_catalogue_descriptors:
                raise RuntimeError(
                    f"Sensor/location catalogue lineage missing for sensor {sensor_id}"
                )

        reference_event = load_verified_reference(reference, sensor_id, event_time)
        if reference_event is None:
            variants = 0
            historical_variants = 0
            conflict_quarantined = False
            source_record_ids = []
        else:
            variants = int(reference_event.get("distinct_value_unit_variants") or 0)
            historical_variants = int(
                reference_event.get("historical_distinct_value_unit_variants") or 0
            )
            conflict_quarantined = str(reference_event.get("decision", "")).startswith(
                "QUARANTINE"
            )
            try:
                source_record_ids = json.loads(
                    reference_event.get("source_record_ids_json") or "[]"
                )
            except json.JSONDecodeError:
                source_record_ids = []

        coordinate_rows = spatial.loc[
            spatial["station_id"].eq(sensor_id) & spatial["location_id"].eq(location_id)
        ]
        spatial_item = (
            None if coordinate_rows.empty else coordinate_rows.iloc[0].to_dict()
        )
        if spatial_item:
            match_status = str(spatial_item.get("original_axis_match_status") or "")
            name_agreement = bool(spatial_item.get("original_axis_name_agreement"))
            invalid_bbox_overlap = bool(
                spatial_item.get("invalid_geometry_bbox_overlap")
            )
            axis_diagnostic = str(spatial_item.get("axis_order_diagnostic") or "")
            coordinate_verified = (
                match_status == "UNIQUE_POINT_IN_POLYGON_MATCH"
                and name_agreement
                and not invalid_bbox_overlap
                and "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP" not in axis_diagnostic
            )
        else:
            match_status = "NO_SPATIAL_EVIDENCE"
            axis_diagnostic = ""
            coordinate_verified = False

        if live_record and not source_record_ids:
            source_record_id = (
                f"{record_metadata.get('kafka_topic', 'openaq-measurements')}:"
                f"{record_metadata.get('kafka_partition', 'unknown')}:"
                f"{record_metadata.get('kafka_offset', 'unknown')}"
            )
        else:
            source_record_id = source_record_ids[0] if source_record_ids else None

        evidence = {
            "sensor_id": sensor_id,
            "station_id": sensor_id,
            "location_id": location_id,
            "pollutant_code": data.get("pollutant") or sensor.get("parameter_name"),
            "value": data.get("value"),
            "unit": data.get("unit") or sensor.get("unit"),
            "valid_time_utc": event_time,
            "source_record_id": source_record_id,
            "raw_response_body_sha256": measurement_response.get(
                "response_body_sha256"
            ),
            "http_response_binding_status": measurement_response.get("binding_status"),
            "response_received_at_utc": measurement_response.get(
                "response_received_at_utc"
            ),
            "sensor_catalogue_response_descriptors": sensor_catalogue_descriptors,
            "location_catalogue_response_descriptors": location_catalogue_descriptors,
            "averaging_period_seconds": None,
            "averaging_period_reviewed": False,
            "quality_flags_reviewed": False,
            "quality_flags_clear": False,
            "sensor_quality_approved": False,
            "sensor_quality_approval_reference": None,
            "calibration_certificate_sha256": None,
            "calibration_valid_from_utc": None,
            "calibration_valid_to_utc": None,
            "calibration_independently_verified": False,
            "temporal_coverage_reviewed": False,
            "temporal_coverage_passed": False,
            "distinct_value_unit_variants": variants,
            "historical_conflict_variants": historical_variants,
            "event_conflict_quarantined": conflict_quarantined,
            "coordinate_match_status": match_status,
            "coordinate_axis_swap_suspected": (
                "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP" in axis_diagnostic
            ),
            "coordinate_order_independently_verified": coordinate_verified,
            "is_mobile_station": bool(sensor.get("is_mobile", False)),
            "comparison_target_support": "station_point",
            "license_reuse_reviewed": False,
            "license_reuse_approved": False,
            "license_review_reference": None,
            "data_owner_approved_for_research": False,
            "data_owner_approval_reference": None,
            "reviewer_id": None,
            "reviewed_at_utc": None,
        }
        gate_result = evaluate_openaq_station_label_evidence(evidence)
        decisions.append(
            {
                "sensor_id": sensor_id,
                "location_id": location_id,
                "parameter_name": sensor.get("parameter_name"),
                "provider": sensor.get("provider"),
                "owner": sensor.get("owner"),
                "is_monitor": bool(sensor.get("is_monitor")),
                "event_time_utc": event_time,
                "value": data.get("value") if live_record else None,
                "unit": data.get("unit") if live_record else sensor.get("unit"),
                "retrieved_at_utc": measurement_response.get(
                    "response_received_at_utc"
                ),
                "raw_response_body_sha256": measurement_response.get(
                    "response_body_sha256"
                ),
                "source_record_id": source_record_id,
                "sensor_catalogue_lineage_complete": bool(sensor_catalogue_descriptors),
                "location_catalogue_lineage_complete": bool(
                    location_catalogue_descriptors
                ),
                "distinct_value_unit_variants": variants,
                "historical_conflict_variants": historical_variants,
                "event_conflict_quarantined": conflict_quarantined,
                "coordinate_match_status": match_status,
                "coordinate_order_independently_verified": coordinate_verified,
                "decision": gate_result["decision"],
                "blocking_requirements_json": json.dumps(
                    gate_result["blocking_requirements"], ensure_ascii=False
                ),
                "checks_json": json.dumps(gate_result["checks"], sort_keys=True),
                "candidate_label_eligible": gate_result["candidate_label_eligible"],
                "operational_pit_predictor_eligible": gate_result[
                    "operational_pit_predictor_eligible"
                ],
                "governorate_area_label_eligible": gate_result[
                    "governorate_area_label_eligible"
                ],
                "evidence_sha256": gate_result["evidence_sha256"],
            }
        )

    ledger = pd.DataFrame(decisions)
    if (
        ledger["candidate_label_eligible"].any()
        or ledger["operational_pit_predictor_eligible"].any()
    ):
        raise RuntimeError(
            "Current OpenAQ data was unexpectedly promoted by the label gate."
        )
    if ledger["governorate_area_label_eligible"].any():
        raise RuntimeError(
            "A station-point observation was promoted to governorate area support."
        )

    OUTPUT.mkdir(parents=True, exist_ok=False)
    csv_path = OUTPUT / "station_label_gate_decisions.csv"
    json_path = OUTPUT / "station_label_gate_summary.json"
    ledger.to_csv(csv_path, index=False, encoding="utf-8")
    summary = {
        "status": "OPENAQ_STATION_LABEL_GATE_EVALUATED",
        "pm25_sensors_evaluated": int(len(ledger)),
        "eligible_station_point_research_labels": int(
            ledger["candidate_label_eligible"].sum()
        ),
        "eligible_operational_predictors": int(
            ledger["operational_pit_predictor_eligible"].sum()
        ),
        "eligible_governorate_area_labels": int(
            ledger["governorate_area_label_eligible"].sum()
        ),
        "decision_counts": {
            str(key): int(value)
            for key, value in ledger["decision"].value_counts().items()
        },
        "live_rows_with_exact_measurement_response": int(
            sum(
                bool(row["raw_response_body_sha256"]) and bool(row["retrieved_at_utc"])
                for row in decisions
            )
        ),
        "live_rows_with_sensor_catalogue_response_lineage": int(
            sum(bool(row["sensor_catalogue_lineage_complete"]) for row in decisions)
        ),
        "live_rows_with_location_catalogue_response_lineage": int(
            sum(bool(row["location_catalogue_lineage_complete"]) for row in decisions)
        ),
        "blocking_requirement_counts": {
            key: int(
                ledger["blocking_requirements_json"]
                .str.contains(f'"{key}"', regex=False)
                .sum()
            )
            for key in sorted(
                {
                    item
                    for values in ledger["blocking_requirements_json"]
                    for item in json.loads(values)
                }
            )
        },
        "source_hashes": {
            "sensor_readiness_ledger": sha256(SENSOR_LEDGER),
            "sensor_readiness_manifest_v2": sha256(sensor_manifest_path),
            "reference_view_v3": sha256(REFERENCE_VIEW),
            "reference_view_manifest_v3": sha256(reference_manifest_path),
            "capmas_spatial_audit": sha256(SPATIAL_AUDIT),
            "live_run_summary": sha256(LIVE_RUN / "ingestion_summary.json"),
            "live_run_normalized_records": sha256(LIVE_RUN / "normalized_records.json"),
        },
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "policy": {
            "station_point_research_validation_only": True,
            "governorate_area_label_promotion": False,
            "operational_pit_predictor_promotion": False,
            "sensor_quality_or_calibration_inferred": False,
        },
    }
    json_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    artifacts = {}
    for file_path in (csv_path, json_path):
        artifacts[file_path.name] = {
            "path": file_path.relative_to(ROOT).as_posix(),
            "bytes": file_path.stat().st_size,
            "sha256": sha256(file_path),
        }
    manifest = {
        "schema_version": "1.0",
        "artifact_type": "openaq_station_label_gate_decisions",
        "source_policy": summary["policy"],
        "artifacts": artifacts,
        "source_hashes": summary["source_hashes"],
    }
    output_manifest_path = OUTPUT / "artifact_manifest.json"
    output_manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    output_hash_checks = {
        name: sha256(OUTPUT / name) == item["sha256"]
        and (OUTPUT / name).stat().st_size == item["bytes"]
        for name, item in artifacts.items()
    }
    if not all(output_hash_checks.values()):
        raise RuntimeError(
            "Station label gate v2 output artifact integrity check failed."
        )
    manifest_readback = json.loads(output_manifest_path.read_text(encoding="utf-8"))
    if (
        manifest_readback.get("source_policy", {}).get(
            "governorate_area_label_promotion"
        )
        is not False
    ):
        raise RuntimeError(
            "Station label gate v2 manifest unexpectedly allows area promotion."
        )
    if (
        manifest_readback.get("source_policy", {}).get(
            "operational_pit_predictor_promotion"
        )
        is not False
    ):
        raise RuntimeError(
            "Station label gate v2 manifest unexpectedly allows PIT promotion."
        )
    lines = [
        "# OpenAQ Station Label Gate — Current Evidence Evaluation v2",
        "",
        "- All PM2.5 inventory sensors were checked against the fail-closed station-label evidence contract.",
        "- Only a station-point research-validation track can pass this gate; governorate-area labels and operational predictors are always false.",
        "- Passing would require exact source-response lineage, explicit averaging-period review, source flags review, independently approved sensor QA, an in-date calibration certificate, temporal coverage review, no event conflicts, original-axis CAPMAS coordinate verification, license review, data-owner approval, and reviewer sign-off.",
        "- No approval evidence was assumed from isMonitor metadata, a polygon match, a recent event, or a retrieval timestamp.",
        "- Measurement responses and their sensor/location catalogue responses are each checked for exact HTTP-response binding, SHA-256, HTTP success and response-received timestamp.",
        "",
        "## Summary",
        "",
    ]
    for key, value in summary.items():
        if key in {
            "decision_counts",
            "blocking_requirement_counts",
            "source_hashes",
            "policy",
        }:
            continue
        lines.append(f"- {key}: {value}")
    lines += ["", "### Decisions", ""]
    for key, value in summary["decision_counts"].items():
        lines.append(f"- {key}: {value}")
    lines += ["", "### Most common blockers", ""]
    for key, value in sorted(
        summary["blocking_requirement_counts"].items(),
        key=lambda item: (-item[1], item[0]),
    ):
        lines.append(f"- {key}: {value}")
    lines += [
        "",
        "## Sensor-level results",
        "",
        "| Sensor | Event time (UTC) | Value | Decision | Blockers |",
        "|---|---|---:|---|---|",
    ]
    for row in ledger.to_dict(orient="records"):
        lines.append(
            f"| {row['sensor_id']} | {row['event_time_utc'] or 'No measurement'} "
            f"| {row['value'] if row['value'] is not None else '—'} "
            f"| {row['decision']} | {row['blocking_requirements_json']} |"
        )
    lines += [
        "",
        "## Non-actions",
        "",
        "- No source measurement was changed or deleted.",
        "- No sensor or event was approved as a label.",
        "- No station point was promoted to a governorate-area label.",
        "- No model training/tuning, API call, Kafka publish, Databricks/Azure action, paid compute, deployment, Git commit or push occurred.",
        "",
        "- Output Parquet/CSV and JSON summary hashes were verified against the generated artifact manifest.",
        f"Decision ledger: {csv_path.relative_to(ROOT).as_posix()}.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["status"],
                "summary": summary,
                "output": str(OUTPUT),
                "artifact_hashes_verified": output_hash_checks,
                "report": str(REPORT),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
