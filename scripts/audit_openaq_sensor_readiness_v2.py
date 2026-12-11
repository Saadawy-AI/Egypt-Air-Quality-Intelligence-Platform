"""Audit OpenAQ sensor readiness using frozen v9 and December 10 local evidence.

Offline-only: this runner performs no API, Kafka, Airflow, cloud or training action.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import pandas as pd
import pyarrow.parquet as pq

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

from ml.evaluation.openaq_sensor_readiness import build_sensor_readiness_ledger  # noqa: E402

V9 = ROOT / "data/processed/ml_multisource_v9"
PANEL_MANIFEST = V9 / "panel_manifest.json"
INVENTORY = ROOT / "data/staging/research/openaq_availability_inventory_20261210"
LIVE_RUN = (
    ROOT / "data/staging/openaq_live_ingestion/openaq_live_20261210T140401Z_0c86160c"
)
REFERENCE = V9 / "openaq_station_reference_v3"
COORDINATE_AUDIT = (
    ROOT / "data/processed/ml_multisource_v8/openaq_spatial_qa/"
    "historical_station_panel_spatial_audit.csv"
)
OUTPUT = V9 / "openaq_sensor_readiness_v2"
REPORT = ROOT / "docs/reports/OPENAQ_SENSOR_READINESS_LEDGER_V2_2026-12-10.md"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_number}: record must be a JSON object")
            records.append(item)
    return records


def verify_inventory_file(name: str, expected: dict) -> Path:
    path = INVENTORY / name
    if not path.is_file():
        raise RuntimeError(f"Required OpenAQ inventory artifact is missing: {path}")
    actual_hash = sha256(path)
    if actual_hash != expected.get("sha256"):
        raise RuntimeError(f"Inventory checksum mismatch for {name}")
    if path.stat().st_size != expected.get("bytes"):
        raise RuntimeError(f"Inventory byte-size mismatch for {name}")
    return path


def verify_panel(panel_manifest: dict, name: str) -> Path:
    metadata = panel_manifest["panels"].get(name)
    if not isinstance(metadata, dict):
        raise RuntimeError(f"Panel missing from v9 manifest: {name}")
    path = ROOT / metadata["file"]
    if not path.is_file():
        raise RuntimeError(f"v9 panel file missing: {path}")
    if sha256(path) != metadata["sha256"]:
        raise RuntimeError(f"v9 panel SHA-256 mismatch: {name}")
    if path.stat().st_size != metadata["bytes"]:
        raise RuntimeError(f"v9 panel byte count mismatch: {name}")
    if pq.ParquetFile(path).metadata.num_rows != metadata["rows"]:
        raise RuntimeError(f"v9 panel row count mismatch: {name}")
    return path


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError(f"Refusing to overwrite existing versioned ledger: {OUTPUT}")
    if not PANEL_MANIFEST.is_file():
        raise RuntimeError(f"v9 panel manifest is missing: {PANEL_MANIFEST}")
    if not (INVENTORY / "manifest.json").is_file():
        raise RuntimeError("Frozen OpenAQ availability inventory manifest is missing.")
    if not (LIVE_RUN / "ingestion_summary.json").is_file():
        raise RuntimeError("Approved live OpenAQ run summary is missing.")
    if not (REFERENCE / "artifact_manifest.json").is_file():
        raise RuntimeError("OpenAQ reference-view v3 artifact manifest is missing.")
    if not COORDINATE_AUDIT.is_file():
        raise RuntimeError("Historical CAPMAS coordinate audit is missing.")

    panel_manifest = json.loads(PANEL_MANIFEST.read_text(encoding="utf-8"))
    inventory_manifest = json.loads(
        (INVENTORY / "manifest.json").read_text(encoding="utf-8")
    )
    live_summary = json.loads(
        (LIVE_RUN / "ingestion_summary.json").read_text(encoding="utf-8")
    )
    live_payload = json.loads(
        (LIVE_RUN / "normalized_records.json").read_text(encoding="utf-8")
    )
    reference_manifest = json.loads(
        (REFERENCE / "artifact_manifest.json").read_text(encoding="utf-8")
    )

    if live_summary.get("status") != "PUBLISHED_TO_LOCAL_KAFKA":
        raise RuntimeError("The referenced OpenAQ run was not fully published.")
    if live_summary.get("publishing", {}).get("sent") != live_summary.get(
        "valid_records"
    ):
        raise RuntimeError("OpenAQ live run Kafka acknowledgement count is incomplete.")
    if live_summary.get(
        "records_with_complete_exact_response_lineage"
    ) != live_summary.get("valid_records"):
        raise RuntimeError(
            "OpenAQ live run does not have complete exact-response lineage."
        )

    inventory_file_meta = {item["file"]: item for item in inventory_manifest["files"]}
    location_path = verify_inventory_file(
        "locations.jsonl", inventory_file_meta["locations.jsonl"]
    )
    sensor_path = verify_inventory_file(
        "sensors.jsonl", inventory_file_meta["sensors.jsonl"]
    )
    locations = read_jsonl(location_path)
    sensors = read_jsonl(sensor_path)
    if len(locations) != inventory_manifest.get("locations"):
        raise RuntimeError(
            "OpenAQ location inventory row count does not match its manifest."
        )
    if len(sensors) != inventory_manifest.get("sensors"):
        raise RuntimeError(
            "OpenAQ sensor inventory row count does not match its manifest."
        )

    historical_path = verify_panel(panel_manifest, "openaq_station_pm25")
    bronze_path = verify_panel(panel_manifest, "openaq_measurements_bronze")
    historical = pq.read_table(historical_path).to_pandas()
    reference_summary_path = REFERENCE / "reference_view_summary.json"
    reference_summary_meta = reference_manifest["artifacts"][
        "reference_view_summary.json"
    ]
    if sha256(reference_summary_path) != reference_summary_meta["sha256"]:
        raise RuntimeError("Reference view v3 summary hash mismatch.")
    reference_summary = json.loads(reference_summary_path.read_text(encoding="utf-8"))
    if (
        reference_summary.get("operational_pit_eligible_groups") != 0
        or reference_summary.get("candidate_labels_promoted") != 0
    ):
        raise RuntimeError(
            "Reference view v3 must remain fully blocked for PIT and labels."
        )
    reference_csv = REFERENCE / "openaq_pm25_pm10_reference_event_groups.csv"
    reference_artifact_meta = reference_manifest["artifacts"][
        "openaq_pm25_pm10_reference_event_groups.csv"
    ]
    if sha256(reference_csv) != reference_artifact_meta["sha256"]:
        raise RuntimeError("Reference view v3 CSV hash mismatch.")
    reference_view = pd.read_csv(reference_csv, keep_default_na=True)

    coordinate_evidence_meta = reference_manifest["source_evidence_artifacts"][
        "historical_station_point_in_polygon_audit"
    ]
    if sha256(COORDINATE_AUDIT) != coordinate_evidence_meta["sha256"]:
        raise RuntimeError(
            "Historical CAPMAS spatial evidence hash differs from v3 reference view."
        )

    # Check live API-run event evidence separately from the local Bronze stream.
    normalized_records = live_payload.get("records")
    if (
        not isinstance(normalized_records, list)
        or len(normalized_records) != live_summary["valid_records"]
    ):
        raise RuntimeError(
            "Live normalized-record file does not match the run summary."
        )
    for record in normalized_records:
        if record.get("source") != "openaq":
            raise RuntimeError("Unexpected source in OpenAQ-only live run artifact.")
        metadata = record.get("metadata") or {}
        if metadata.get("provider_availability_verified") not in (False, "False"):
            raise RuntimeError("OpenAQ record has unexpected availability promotion.")

    coordinate_audit = pd.read_csv(COORDINATE_AUDIT)
    inventory_observed_at = inventory_manifest.get("observed_at_utc")
    ledger, summary = build_sensor_readiness_ledger(
        inventory_locations=locations,
        inventory_sensors=sensors,
        historical_panel=historical,
        reference_view=reference_view,
        live_records=normalized_records,
        coordinate_audit=coordinate_audit,
        inventory_observed_at_utc=inventory_observed_at,
    )

    if (
        summary["candidate_labels_promoted"] != 0
        or summary["operational_pit_predictors_approved"] != 0
    ):
        raise RuntimeError("Fail-closed sensor readiness invariant was violated.")
    if (
        ledger["candidate_label_eligible"].any()
        or ledger["operational_pit_predictor_eligible"].any()
    ):
        raise RuntimeError(
            "A sensor was unexpectedly promoted to a label or PIT predictor."
        )
    if int(ledger["sensor_id"].nunique()) != len(sensors):
        raise RuntimeError(
            "Sensor ledger failed to preserve one row per inventory sensor."
        )

    OUTPUT.mkdir(parents=True, exist_ok=False)
    csv_path = OUTPUT / "sensor_readiness_ledger.csv"
    json_path = OUTPUT / "sensor_readiness_summary.json"
    ledger.to_csv(csv_path, index=False, encoding="utf-8")
    summary.update(
        {
            "inventory_observed_at_utc": inventory_observed_at,
            "inventory_manifest_sha256": sha256(INVENTORY / "manifest.json"),
            "locations_sha256": sha256(location_path),
            "sensors_sha256": sha256(sensor_path),
            "live_run_ref": live_summary["run_ref"],
            "live_run_summary_sha256": sha256(LIVE_RUN / "ingestion_summary.json"),
            "live_records_sha256": sha256(LIVE_RUN / "normalized_records.json"),
            "v9_panel_registry_sha256": sha256(PANEL_MANIFEST),
            "historical_station_panel_sha256": sha256(historical_path),
            "bronze_panel_sha256": sha256(bronze_path),
            "reference_view_v3_artifact_manifest_sha256": sha256(
                REFERENCE / "artifact_manifest.json"
            ),
            "reference_view_v3_summary_sha256": sha256(
                REFERENCE / "reference_view_summary.json"
            ),
            "capmas_spatial_audit_sha256": sha256(COORDINATE_AUDIT),
            "built_at_utc": datetime.now(timezone.utc).isoformat(),
            "decision_counts": {
                str(key): int(value)
                for key, value in ledger["decision"].value_counts().items()
            },
        }
    )
    json_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    artifact_manifest = {
        "schema_version": "1.0",
        "artifact_type": "openaq_sensor_readiness_evidence_ledger",
        "not_a_sensor_approval": True,
        "candidate_label_eligible_any": False,
        "operational_pit_predictor_eligible_any": False,
        "source_inventory_manifest_sha256": summary["inventory_manifest_sha256"],
        "v9_panel_registry_sha256": summary["v9_panel_registry_sha256"],
        "capmas_spatial_audit_sha256": summary["capmas_spatial_audit_sha256"],
        "live_run_ref": summary["live_run_ref"],
        "artifacts": {},
    }
    for file_path in (csv_path, json_path):
        artifact_manifest["artifacts"][file_path.name] = {
            "path": file_path.relative_to(ROOT).as_posix(),
            "bytes": file_path.stat().st_size,
            "sha256": sha256(file_path),
        }
    manifest_path = OUTPUT / "artifact_manifest.json"
    manifest_path.write_text(
        json.dumps(artifact_manifest, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )

    lines = [
        "# OpenAQ Sensor Readiness Evidence Ledger v2 — 2026-12-10",
        "",
        "## Scope and evidence",
        "",
        "- Offline audit using the frozen OpenAQ Egypt availability inventory, live run evidence, v9 station/Bronze panels, reference view v3, and historical CAPMAS point-in-polygon audit.",
        "- No new OpenAQ request or Kafka publication was made.",
        "- Provider metadata flags such as isMonitor are treated as source assertions, not independent certification.",
        "- Observed timestamp spacing is descriptive only; it does not prove the configured averaging interval or calibration.",
        "- The inventory contains provider-supplied coverage.percentCoverage values above 100 (including 218,500); these fields are retained as raw evidence but are not interpreted as percentages or accepted as QA pass criteria.",
        "- The 09:50 UTC inventory snapshot preceded the 14:04 UTC live measurement retrieval; catalogue latest-event time is therefore kept separate from the later live event/retrieval timestamps.",
        "- Calibration, maintenance, QA validation, and direct owner sign-off evidence are not present in the inspected artifacts.",
        "",
        "## Summary",
        "",
    ]
    for key, value in summary.items():
        if key == "decision_counts":
            continue
        lines.append(
            f"- {key}: {value:,}" if isinstance(value, int) else f"- {key}: {value}"
        )
    lines += ["", "### Decisions", ""]
    for key, value in summary["decision_counts"].items():
        lines.append(f"- {key}: {value:,}")
    lines += [
        "",
        "## PM2.5 sensor assessment",
        "",
        "| Sensor | Location | Provider / owner | Monitor flag | Historical timestamps | Catalogue latest event (UTC) | Catalogue age at snapshot (h) | Latest live PM event (UTC) | Live event age at response (h) | CAPMAS / coordinate | Decision |",
        "|---|---|---|---:|---:|---|---:|---|---:|---|---|",
    ]
    for row in ledger.loc[
        ledger["parameter_name"].astype(str).str.lower().eq("pm25")
    ].to_dict(orient="records"):
        provider_owner = f"{row['provider']} / {row['owner']}"
        coord = row["capmas_spatial_decision"]
        lines.append(
            f"| {row['sensor_id']} | {row['location_name']} | {provider_owner} "
            f"| {row['is_monitor']} | {row['historical_unique_event_timestamps']} "
            f"| {row['inventory_last_event_utc']} | {row['inventory_latest_event_age_hours']} "
            f"| {row['live_pm_event_time_max_utc']} | {row['live_pm_event_age_hours_max']} "
            f"| {coord} | {row['decision']} |"
        )
    lines += [
        "",
        "## Decision controls",
        "",
        "- None of the 12 inventory sensors is approved as a training label or PIT predictor.",
        "- Sensor 2003558 / location 352828 remains quarantined pending coordinate-order verification; the live latest response was about 28,127 hours old at retrieval and must not be treated as a current PM2.5 measurement.",
        "- Sensor 7041505 / location 1621200 is provider-marked monitor and has historical Cairo polygon membership, but its latest recorded event is from 2025-03-04 and the live latest response was about 15,506 hours old at retrieval; sensor QA/calibration approval remains absent.",
        "- Sensor 17538372 / location 6528506 is provider-marked non-monitor and is a low-cost AirGradient reference site. The live PM2.5 event at 13:00 UTC was retrieved at 14:04 UTC (about 1.07 hours after event time); it remains reference-only and is not approved ground truth.",
        "- Sensor 17769647 / location 6552064 has no first/last observation timestamp or latest value in the frozen inventory; it is not an available measured sensor for this cohort.",
        "- OpenAQ inventory contains no PM10 sensors, so there is no PM10 station validation source in this inventory.",
        "- The six ancillary sensors (PM1, RH, temperature, PM0.3 count) are not PM2.5/PM10 labels.",
        "- Point-to-governorate-area promotion is prohibited; current PM sensors remain concentrated in Cairo.",
        "",
        "## Non-actions",
        "",
        "- No calibration or sensor-quality claim was inferred.",
        "- No source data changed, no rows deleted, no labels promoted.",
        "- No model training/tuning, cloud jobs, paid compute, registry/ML Gold, deployment, Git commit or push.",
        "",
        f"Detailed ledger: {csv_path.relative_to(ROOT).as_posix()}.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Verify final artifacts immediately.
    verification = {
        file_path.name: sha256(file_path)
        == artifact_manifest["artifacts"][file_path.name]["sha256"]
        for file_path in (csv_path, json_path)
    }
    if not all(verification.values()):
        raise RuntimeError("Sensor readiness artifact SHA-256 verification failed.")
    print(
        json.dumps(
            {
                "status": "OPENAQ_SENSOR_READINESS_LEDGER_V2_COMPLETE",
                "summary": summary,
                "artifact_hashes_verified": verification,
                "output": str(OUTPUT),
                "report": str(REPORT),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
