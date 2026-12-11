"""Verify v8 multi-source panel registry, OpenAQ lineage and audit artifacts."""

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
V7 = ROOT / "data/processed/ml_multisource_v7"
V6 = ROOT / "data/processed/ml_multisource_v6"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_registry(folder: Path) -> dict:
    manifest = json.loads((folder / "panel_manifest.json").read_text(encoding="utf-8"))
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
        "failures": failures,
        "passed": not failures,
    }


def main() -> None:
    v6_registry = verify_registry(V6)
    v7_registry = verify_registry(V7)
    v8_registry = verify_registry(V8)
    if not (v6_registry["passed"] and v7_registry["passed"] and v8_registry["passed"]):
        raise RuntimeError(
            f"Versioned panel integrity failed: v6={v6_registry['failures']}; "
            f"v7={v7_registry['failures']}; v8={v8_registry['failures']}"
        )

    v8_manifest = json.loads((V8 / "panel_manifest.json").read_text(encoding="utf-8"))
    openaq_path = ROOT / v8_manifest["panels"]["openaq_measurements_bronze"]["file"]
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
    ):
        raise RuntimeError("OpenAQ v8 response-lineage expectations failed.")

    canonical_dir = V8 / "canonical_adapter_staging"
    canonical_manifest = json.loads(
        (canonical_dir / "canonical_adapter_artifact_manifest.json").read_text()
    )
    panel_registry_sha = sha256(V8 / "panel_manifest.json")
    if canonical_manifest["source_panel_registry_sha256"] != panel_registry_sha:
        raise RuntimeError(
            "Canonical adapter manifest is not bound to the v8 panel registry."
        )
    for relative, metadata in canonical_manifest["artifacts"].items():
        artifact = ROOT / relative
        if not artifact.is_file() or sha256(artifact) != metadata["sha256"]:
            raise RuntimeError(f"Canonical artifact integrity failed: {relative}")

    pit_summary = json.loads(
        (V8 / "pit_readiness_audit" / "pit_readiness_summary.json").read_text()
    )
    if (
        pit_summary["registered_panels_audited"] != 19
        or pit_summary["missing_registry_panels"]
        or pit_summary["pit_ready_rows"] != 0
    ):
        raise RuntimeError("v8 PIT readiness audit invariants failed.")

    print(
        json.dumps(
            {
                "status": "MULTISOURCE_V8_INTEGRITY_PASS",
                "registries": {
                    "v6": v6_registry,
                    "v7": v7_registry,
                    "v8": v8_registry,
                },
                "openaq_v8": {
                    "rows": openaq_rows,
                    "retrieved_timestamp_rows": retrieved,
                    "exact_measurement_response_hash_rows": exact_hashes,
                    "exact_http_bound_rows": http_bound,
                    "complete_measurement_sensor_location_lineage_rows": lineage_complete,
                    "sensor_catalogue_hash_rows": sensor_catalogue_hashes,
                    "location_catalogue_hash_rows": location_catalogue_hashes,
                    "availability_verified_rows": availability_verified,
                },
                "canonical_records": pq.ParquetFile(
                    canonical_dir / "canonical_source_vintage_records.parquet"
                ).metadata.num_rows,
                "canonical_artifact_hashes_verified": True,
                "pit_panels_audited": pit_summary["registered_panels_audited"],
                "pit_ready_rows": pit_summary["pit_ready_rows"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
