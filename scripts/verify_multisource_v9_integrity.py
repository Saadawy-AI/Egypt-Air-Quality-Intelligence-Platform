"""Verify v8/v9 panel registries, OpenAQ exact-response lineage and coordinate QA."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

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
V8 = ROOT / "data/processed/ml_multisource_v8"
V9 = ROOT / "data/processed/ml_multisource_v9"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_registry(folder: Path) -> dict:
    manifest_path = folder / "panel_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    failures = []
    for name, metadata in manifest["panels"].items():
        panel = ROOT / metadata["file"]
        if not panel.is_file():
            failures.append(f"{name}: missing file")
            continue
        if sha256(panel) != metadata["sha256"]:
            failures.append(f"{name}: SHA-256 mismatch")
        actual_rows = pq.ParquetFile(panel).metadata.num_rows
        if actual_rows != int(metadata["rows"]):
            failures.append(f"{name}: row count {actual_rows} != {metadata['rows']}")
    return {
        "panel_count": len(manifest["panels"]),
        "generated_at_utc": manifest["generated_at_utc"],
        "manifest_sha256": sha256(manifest_path),
        "failures": failures,
        "passed": not failures,
    }


def main() -> None:
    v8_registry = verify_registry(V8)
    v9_registry = verify_registry(V9)
    if not (v8_registry["passed"] and v9_registry["passed"]):
        raise RuntimeError(
            f"Versioned panel integrity failed: v8={v8_registry['failures']}; "
            f"v9={v9_registry['failures']}"
        )

    v9_manifest = json.loads((V9 / "panel_manifest.json").read_text(encoding="utf-8"))
    openaq_path = ROOT / v9_manifest["panels"]["openaq_measurements_bronze"]["file"]
    openaq = pq.read_table(openaq_path).to_pydict()
    openaq_rows = len(openaq["source_record_id"])

    retrieved = sum(value is not None for value in openaq["retrieved_at_utc"])
    exact_hashes = sum(value not in (None, "") for value in openaq["raw_sha256"])
    http_bound = sum(
        value == "bound_to_exact_http_response"
        for value in openaq["http_response_binding_status"]
    )
    lineage_complete = sum(value is True for value in openaq["lineage_complete"])
    sensor_catalogue_hashes = sum(
        value not in (None, "", "[]")
        for value in openaq["sensor_metadata_response_sha256_json"]
    )
    location_catalogue_hashes = sum(
        value not in (None, "", "[]")
        for value in openaq["location_metadata_response_sha256_json"]
    )
    availability_verified = sum(
        value is True for value in openaq["availability_verified"]
    )

    coordinate_status_counts: dict[str, int] = {}
    for status in openaq["location_coordinate_qa_status"]:
        key = str(status) if status not in (None, "") else "MISSING"
        coordinate_status_counts[key] = coordinate_status_counts.get(key, 0) + 1
    suspect_indexes = [
        index
        for index, value in enumerate(openaq["location_coordinate_axis_swap_suspected"])
        if value is True
    ]
    suspect_rows = [
        {
            "location_id": openaq["location_id"][index],
            "station_id": openaq["station_id"][index],
            "governorate": openaq["governorate"][index],
            "latitude": openaq["latitude"][index],
            "longitude": openaq["longitude"][index],
            "status": openaq["location_coordinate_qa_status"][index],
            "label_distance_km": openaq["location_coordinate_label_distance_km"][index],
            "reversed_distance_km": openaq[
                "location_coordinate_reversed_label_distance_km"
            ][index],
        }
        for index in suspect_indexes
    ]

    expected_suspect = {
        "location_id": "352828",
        "station_id": "2003558",
        "governorate": "Cairo",
        "latitude": 31.23378,
        "longitude": 30.04102,
    }
    if not (
        openaq_rows == 1022
        and retrieved
        == exact_hashes
        == http_bound
        == lineage_complete
        == sensor_catalogue_hashes
        == location_catalogue_hashes
        == 7
        and availability_verified == 0
        and coordinate_status_counts.get("POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP") == 8
        and coordinate_status_counts.get("DECLARED_GOVERNORATE_CENTROID_COMPATIBLE")
        == 48
        and coordinate_status_counts.get("MISSING_OR_UNKNOWN_GOVERNORATE_LABEL") == 966
        and all(
            row["location_id"] == expected_suspect["location_id"]
            and row["station_id"] == expected_suspect["station_id"]
            and row["governorate"] == expected_suspect["governorate"]
            and abs(row["latitude"] - expected_suspect["latitude"]) < 1e-9
            and abs(row["longitude"] - expected_suspect["longitude"]) < 1e-9
            for row in suspect_rows
        )
    ):
        raise RuntimeError(
            "OpenAQ v9 coordinate-QA or exact-lineage expectations failed."
        )

    canonical_dir = V9 / "canonical_adapter_staging"
    canonical_manifest = json.loads(
        (canonical_dir / "canonical_adapter_artifact_manifest.json").read_text()
    )
    panel_registry_sha = v9_registry["manifest_sha256"]
    if canonical_manifest["source_panel_registry_sha256"] != panel_registry_sha:
        raise RuntimeError(
            "Canonical adapter manifest is not bound to the v9 panel registry."
        )
    for relative, metadata in canonical_manifest["artifacts"].items():
        artifact = ROOT / relative
        if not artifact.is_file() or sha256(artifact) != metadata["sha256"]:
            raise RuntimeError(f"Canonical artifact integrity failed: {relative}")

    canonical_path = canonical_dir / "canonical_source_vintage_records.parquet"
    canonical_rows = pq.ParquetFile(canonical_path).metadata.num_rows
    canonical_audit_path = canonical_dir / "canonical_adapter_audit.json"
    canonical_audit = json.loads(canonical_audit_path.read_text(encoding="utf-8"))
    status_counts = canonical_audit.get("status_counts", {})
    if not status_counts:
        # The adapter's per-panel summary is the authoritative row-level status report.
        canonical_rows_blocked = sum(
            int(item.get("blocked_rows", 0))
            for item in canonical_audit.get("panels", [])
        )
    else:
        canonical_rows_blocked = int(
            status_counts.get("BLOCKED_MISSING_REQUIRED_SOURCE_EVIDENCE", 0)
        )

    pit_summary = json.loads(
        (V9 / "pit_readiness_audit" / "pit_readiness_summary.json").read_text()
    )
    if (
        pit_summary["registered_panels_audited"] != 19
        or pit_summary["missing_registry_panels"]
        or pit_summary["pit_ready_rows"] != 0
    ):
        raise RuntimeError("v9 PIT readiness audit invariants failed.")

    print(
        json.dumps(
            {
                "status": "MULTISOURCE_V9_INTEGRITY_PASS",
                "registries": {"v8": v8_registry, "v9": v9_registry},
                "openaq_v9": {
                    "rows": openaq_rows,
                    "retrieved_timestamp_rows": retrieved,
                    "exact_measurement_response_hash_rows": exact_hashes,
                    "exact_http_bound_rows": http_bound,
                    "complete_measurement_sensor_location_lineage_rows": lineage_complete,
                    "sensor_catalogue_hash_rows": sensor_catalogue_hashes,
                    "location_catalogue_hash_rows": location_catalogue_hashes,
                    "availability_verified_rows": availability_verified,
                    "coordinate_qa_status_counts": coordinate_status_counts,
                    "coordinate_axis_swap_suspect_rows": len(suspect_rows),
                    "suspect_coordinate_records": suspect_rows,
                },
                "canonical_records": canonical_rows,
                "canonical_blocked_rows_from_panel_audit": canonical_rows_blocked,
                "canonical_artifact_hashes_verified": True,
                "pit_panels_audited": pit_summary["registered_panels_audited"],
                "pit_ready_rows": pit_summary["pit_ready_rows"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
