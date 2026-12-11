"""Build a derived OpenAQ station label evidence-gap matrix from verified v2 gates.

Offline-only; no source measurements are modified and no approval is inferred.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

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
SENSOR_LEDGER = (
    ROOT
    / "data/processed/ml_multisource_v9/openaq_sensor_readiness_v2/sensor_readiness_ledger.csv"
)
SENSOR_MANIFEST = (
    ROOT
    / "data/processed/ml_multisource_v9/openaq_sensor_readiness_v2/artifact_manifest.json"
)
GATE_LEDGER = (
    ROOT
    / "data/processed/ml_multisource_v9/openaq_station_label_gate_v2/station_label_gate_decisions.csv"
)
GATE_MANIFEST = (
    ROOT
    / "data/processed/ml_multisource_v9/openaq_station_label_gate_v2/artifact_manifest.json"
)
OUTPUT = ROOT / "data/processed/ml_multisource_v9/openaq_station_label_gap_matrix_v4"
REPORT = ROOT / "docs/reports/OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_V4_2026-12-10.md"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified_csv(path: Path, manifest_path: Path) -> tuple[pd.DataFrame, str]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = manifest["artifacts"][path.name]
    if sha256(path) != entry["sha256"]:
        raise RuntimeError(f"Source artifact hash mismatch: {path}")
    if path.stat().st_size != entry["bytes"]:
        raise RuntimeError(f"Source artifact byte count mismatch: {path}")
    return pd.read_csv(path), sha256(manifest_path)


def age_text(value) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    hours = float(value)
    if hours < 24:
        return f"{hours:.1f} h"
    return f"{hours / 24:.1f} days"


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError(
            f"Refusing to overwrite versioned evidence-gap matrix: {OUTPUT}"
        )
    sensors, sensor_manifest_hash = verified_csv(SENSOR_LEDGER, SENSOR_MANIFEST)
    gates, gate_manifest_hash = verified_csv(GATE_LEDGER, GATE_MANIFEST)

    pm_sensors = sensors.loc[
        sensors["parameter_name"].astype(str).str.lower().isin(["pm25", "pm10"])
    ].copy()
    if pm_sensors["sensor_id"].astype(str).duplicated().any():
        raise RuntimeError("Sensor readiness ledger contains duplicate sensor IDs.")
    if gates["sensor_id"].astype(str).duplicated().any():
        raise RuntimeError("Station label gate contains duplicate sensor IDs.")
    merged = pm_sensors.merge(
        gates,
        on=["sensor_id", "location_id"],
        how="left",
        suffixes=("_sensor", "_gate"),
        validate="one_to_one",
    )

    matrix = []
    for row in merged.to_dict(orient="records"):
        sensor_id = str(row["sensor_id"])
        blockers_raw = row.get("blocking_requirements_json_gate")
        blockers = (
            json.loads(blockers_raw)
            if isinstance(blockers_raw, str) and blockers_raw
            else []
        )
        if row.get("live_pm25_pm10_records", 0) == 0:
            priority = "P0 — no observed PM measurement"
            first_action = "Obtain a valid PM2.5/PM10 observation and response lineage before any label assessment."
        elif bool(row.get("coordinate_axis_review_required")):
            priority = "P0 — coordinate integrity hold"
            first_action = "Confirm original coordinate order and point-in-polygon assignment with the provider before spatial use."
        elif (
            pd.notna(row.get("inventory_latest_event_age_hours"))
            and float(row["inventory_latest_event_age_hours"]) > 24
        ):
            priority = "P1 — stale catalogue latest event"
            first_action = "Obtain a genuinely current instrument observation; the API latest response currently returns an old event."
        else:
            priority = "P2 — research reference only"
            first_action = "Obtain independent sensor QA, calibration/maintenance evidence, averaging-period and quality-flag review, license review, owner approval and reviewer sign-off."

        if sensor_id == "17538372":
            interpretation = (
                "Low-cost AirGradient site; provider marks it non-monitor. One live PM2.5 event has exact measurement, "
                "sensor-catalogue and location-catalogue response lineage. Event is close to retrieval, but no independent "
                "sensor QA/calibration or owner approval exists; 10 historical station-time groups are quarantined."
            )
        elif sensor_id == "2003558":
            interpretation = (
                "AirNow monitor metadata, but coordinate order is unresolved and CAPMAS reference geometry overlap is blocked. "
                "Its latest value is from 2023-09-25 and was returned again by the 2026 API request; it is not a current reading."
            )
        elif sensor_id == "7041505":
            interpretation = (
                "AirNow monitor metadata and original-axis Cairo polygon match, but latest event remains 2025-03-04. "
                "The latest API response returned this stale event; QA/calibration and owner approvals are absent."
            )
        elif sensor_id == "17769647":
            interpretation = (
                "Catalogue PM2.5 sensor exists at the AirGradient site, but no event observations or valid last-measurement timestamp "
                "were found in the frozen inventory or the approved live run."
            )
        else:
            interpretation = "PM sensor; see raw evidence ledger and gate decision for reviewed attributes."

        matrix.append(
            {
                "sensor_id": sensor_id,
                "location_id": str(row["location_id"]),
                "location_name": row.get("location_name"),
                "pollutant": row.get(
                    "parameter_name_sensor", row.get("parameter_name_gate")
                ),
                "provider": row.get("provider_sensor", row.get("provider_gate")),
                "owner": row.get("owner_sensor", row.get("owner_gate")),
                "provider_monitor_flag": bool(
                    row.get("is_monitor_sensor", row.get("is_monitor_gate", False))
                ),
                "catalogue_latest_event_utc": row.get("inventory_last_event_utc"),
                "catalogue_latest_event_age": age_text(
                    row.get("inventory_latest_event_age_hours")
                ),
                "historical_unique_timestamps": int(
                    row.get("historical_unique_event_timestamps") or 0
                ),
                "historical_max_gap_hours": (
                    None
                    if pd.isna(row.get("historical_max_observed_gap_hours"))
                    else float(row.get("historical_max_observed_gap_hours"))
                ),
                "historical_gaps_over_24h": int(
                    row.get("historical_gaps_over_24h") or 0
                ),
                "historical_conflict_groups": int(
                    row.get("historical_station_time_conflict_groups") or 0
                ),
                "live_pm_measurement_records": int(
                    row.get("live_pm25_pm10_records") or 0
                ),
                "live_event_utc": row.get("event_time_utc"),
                "live_value": row.get("value"),
                "live_retrieved_at_utc": row.get("retrieved_at_utc"),
                "sensor_readiness_decision": row.get("decision_sensor"),
                "label_gate_decision": row.get("decision_gate", row.get("decision")),
                "priority": priority,
                "blocking_requirements_json": json.dumps(blockers, ensure_ascii=False),
                "first_required_action": first_action,
                "interpretation": interpretation,
                "candidate_label_eligible": bool(
                    row.get("candidate_label_eligible_gate", False)
                ),
                "operational_pit_predictor_eligible": bool(
                    row.get("operational_pit_predictor_eligible_gate", False)
                ),
            }
        )

    output = pd.DataFrame(matrix)
    if (
        output["candidate_label_eligible"].any()
        or output["operational_pit_predictor_eligible"].any()
    ):
        raise RuntimeError("Evidence-gap matrix cannot contain promoted stations.")
    if len(output) != len(pm_sensors):
        raise RuntimeError("Evidence-gap matrix lost PM sensor inventory rows.")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    csv_path = OUTPUT / "openaq_station_label_evidence_gap_matrix.csv"
    json_path = OUTPUT / "openaq_station_label_evidence_gap_summary.json"
    output.to_csv(csv_path, index=False, encoding="utf-8")
    summary = {
        "status": "OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_BUILT",
        "pm_sensors": int(len(output)),
        "eligible_station_point_research_labels": 0,
        "eligible_governorate_area_labels": 0,
        "eligible_operational_predictors": 0,
        "priority_counts": {
            str(k): int(v) for k, v in output["priority"].value_counts().items()
        },
        "gate_decision_counts": {
            str(k): int(v)
            for k, v in output["label_gate_decision"].value_counts(dropna=False).items()
        },
        "sensors_with_live_pm_records": int(
            output["live_pm_measurement_records"].gt(0).sum()
        ),
        "sensors_with_coordinate_review_hold": int(
            output["priority"].str.contains("coordinate integrity hold").sum()
        ),
        "sensors_without_measurements": int(
            output["live_pm_measurement_records"].eq(0).sum()
        ),
        "sensor_readiness_manifest_sha256": sensor_manifest_hash,
        "station_label_gate_manifest_sha256": gate_manifest_hash,
        "source_artifact_sha256": {
            "sensor_readiness_ledger": sha256(SENSOR_LEDGER),
            "station_label_gate_ledger": sha256(GATE_LEDGER),
        },
        "source_policy": {
            "source_measurements_changed": False,
            "conflicts_resolved": 0,
            "labels_promoted": 0,
            "operational_pit_predictors_promoted": 0,
            "governorate_area_labels_promoted": 0,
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
        "artifact_type": "openaq_station_label_evidence_gap_matrix",
        "source_manifests": {
            "sensor_readiness_v2": {
                "path": SENSOR_MANIFEST.relative_to(ROOT).as_posix(),
                "sha256": sensor_manifest_hash,
            },
            "station_label_gate_v2": {
                "path": GATE_MANIFEST.relative_to(ROOT).as_posix(),
                "sha256": gate_manifest_hash,
            },
        },
        "artifacts": artifacts,
        "policy": summary["source_policy"],
    }
    manifest_path = OUTPUT / "artifact_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    checks = {
        name: sha256(OUTPUT / name) == item["sha256"]
        and (OUTPUT / name).stat().st_size == item["bytes"]
        for name, item in artifacts.items()
    }
    if not all(checks.values()):
        raise RuntimeError("Evidence-gap output artifact hashes failed verification.")

    lines = [
        "# OpenAQ Station Label Evidence Gap Matrix v4 — 2026-12-10",
        "",
        "- Derived from manifest-verified sensor readiness v2 and station label gate v2.",
        "- All entries are still blocked; the matrix organizes the evidence needed to reassess them.",
        "- It does not authorize new ingestion, QA approval, label promotion or training.",
        "",
        "## Per-sensor action matrix",
        "",
        "| Sensor | Provider / location | Latest event / age | Historical continuity | Gate decision | Priority | First required action |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in matrix:
        max_gap = row["historical_max_gap_hours"]
        max_gap_display = (
            "not available" if pd.isna(max_gap) else f"{float(max_gap):.1f}h"
        )
        historical = (
            f"{row['historical_unique_timestamps']} timestamps; "
            f"max gap {max_gap_display}; "
            f"{row['historical_gaps_over_24h']} gaps >24h; "
            f"{row['historical_conflict_groups']} conflicts"
        )
        latest_value = row["catalogue_latest_event_utc"]
        latest = (
            "No catalogue event timestamp"
            if pd.isna(latest_value)
            else str(latest_value)
        )
        latest_age = row["catalogue_latest_event_age"] or "n/a"
        lines.append(
            f"| {row['sensor_id']} | {row['provider']} / {row['location_name']} "
            f"| {latest} ({latest_age}) | {historical} "
            f"| {row['label_gate_decision']} | {row['priority']} | {row['first_required_action']} |"
        )
    lines += [
        "",
        "## Shared requirements before any station-point research label can pass",
        "",
        "- Written, independent sensor-quality assessment and review of quality flags for the actual event.",
        "- Provider-declared and independently reviewed averaging period; do not infer one from observed timestamp spacing.",
        "- Current calibration certificate with valid start/end dates covering the event, plus independent verification; where the instrument does not have a conventional calibration certificate, document the accepted equivalent metrological QA evidence explicitly.",
        "- Temporal-coverage review against the intended research window, including gaps, duplicates and conflicting station-time values.",
        "- Exact measurement, sensor-catalogue and location-catalogue response lineage, raw hashes and timezone-aware retrieval/event timestamps.",
        "- Coordinate order and unique CAPMAS point-in-polygon membership; resolve sensor 2003558 before any spatial comparison.",
        "- License/reuse review, explicit provider/data-owner approval for research reuse, and reviewer sign-off.",
        "- Separate decision on the intended comparison support. Point observations remain point references; they are not national/governorate aggregate labels.",
        "",
        "## Summary",
        "",
    ]
    for key, value in summary.items():
        if key in {
            "priority_counts",
            "gate_decision_counts",
            "source_artifact_sha256",
            "source_policy",
        }:
            continue
        lines.append(f"- {key}: {value}")
    lines += ["", "### Priorities", ""]
    for key, value in summary["priority_counts"].items():
        lines.append(f"- {key}: {value}")
    lines += [
        "",
        "## Non-actions",
        "",
        "- No source measurement or sensor metadata was modified.",
        "- No conflicts were resolved and no measurement was dropped.",
        "- No sensor or event was approved as a label.",
        "- No OpenAQ/Open-Meteo API call, Kafka publication, Databricks/Azure action, paid compute, model training/tuning, deployment or Git commit/push occurred.",
        "",
        f"Detailed CSV: {csv_path.relative_to(ROOT).as_posix()}.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["status"],
                "summary": summary,
                "artifact_hashes_verified": checks,
                "output": str(OUTPUT),
                "report": str(REPORT),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
