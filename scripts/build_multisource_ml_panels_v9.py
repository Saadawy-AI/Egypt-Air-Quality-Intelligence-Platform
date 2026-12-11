"""Build the v9 multi-source panel refresh using the successful live OpenAQ event batch.

Non-Bronze panels are copied byte-for-byte from v8. The Bronze event panels are
rebuilt from the host Bronze mirror, which includes the new 2026-12-10 OpenAQ
Spark Bronze Parquet file copied with SHA-256 verification.
"""

from __future__ import annotations

import hashlib
import json
import runpy
import shutil
from datetime import datetime, timezone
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
SOURCE = ROOT / "data/processed/ml_multisource_v8"
OUTPUT = ROOT / "data/processed/ml_multisource_v9"
REPORT = ROOT / "docs/reports/ML_MULTI_SOURCE_PANEL_BUILD_V9_2026-12-10.md"
LIVE_RUN_REF = "openaq_live_20261210T140401Z_0c86160c"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_panel_evidence(path: Path) -> dict:
    counts = {
        "rows": 0,
        "retrieved_at_present": 0,
        "availability_verified": 0,
        "model_run_id_present": 0,
        "raw_sha256_present": 0,
        "usable_unit_present": 0,
        "http_response_bound": 0,
        "provider_run_bound": 0,
        "lineage_complete": 0,
        "sensor_catalogue_response_hashes_present": 0,
        "location_catalogue_response_hashes_present": 0,
        "coordinate_qa_rows": 0,
        "potential_axis_swap_rows": 0,
        "coordinate_qa_centroid_compatible_rows": 0,
    }
    parquet = pq.ParquetFile(path)
    wanted = [
        "retrieved_at_utc",
        "availability_verified",
        "model_run_id",
        "raw_sha256",
        "unit",
        "http_response_binding_status",
        "provider_metadata_binding_status",
        "lineage_complete",
        "sensor_metadata_response_sha256_json",
        "location_metadata_response_sha256_json",
        "location_coordinate_qa_status",
    ]
    columns = [name for name in wanted if name in parquet.schema.names]
    for batch in parquet.iter_batches(batch_size=50000, columns=columns):
        data = batch.to_pydict()
        batch_rows = len(next(iter(data.values()))) if data else 0
        counts["rows"] += batch_rows
        if "retrieved_at_utc" in data:
            counts["retrieved_at_present"] += sum(
                v is not None for v in data["retrieved_at_utc"]
            )
        if "availability_verified" in data:
            counts["availability_verified"] += sum(
                v is True for v in data["availability_verified"]
            )
        if "model_run_id" in data:
            counts["model_run_id_present"] += sum(
                v not in (None, "") for v in data["model_run_id"]
            )
        if "raw_sha256" in data:
            counts["raw_sha256_present"] += sum(
                v not in (None, "") for v in data["raw_sha256"]
            )
        if "unit" in data:
            placeholders = {
                "",
                "unit_unverified",
                "not_recorded_in_bronze_payload",
                "unknown",
                "none",
            }
            counts["usable_unit_present"] += sum(
                v is not None and str(v).strip().lower() not in placeholders
                for v in data["unit"]
            )
        if "http_response_binding_status" in data:
            counts["http_response_bound"] += sum(
                v == "bound_to_exact_http_response"
                for v in data["http_response_binding_status"]
            )
        if "provider_metadata_binding_status" in data:
            counts["provider_run_bound"] += sum(
                v == "bound_to_response"
                for v in data["provider_metadata_binding_status"]
            )
        if "lineage_complete" in data:
            counts["lineage_complete"] += sum(
                v is True for v in data["lineage_complete"]
            )
        if "sensor_metadata_response_sha256_json" in data:
            counts["sensor_catalogue_response_hashes_present"] += sum(
                v not in (None, "", "[]")
                for v in data["sensor_metadata_response_sha256_json"]
            )
        if "location_metadata_response_sha256_json" in data:
            counts["location_catalogue_response_hashes_present"] += sum(
                v not in (None, "", "[]")
                for v in data["location_metadata_response_sha256_json"]
            )
        if "location_coordinate_qa_status" in data:
            counts["coordinate_qa_rows"] += sum(
                v not in (None, "") for v in data["location_coordinate_qa_status"]
            )
            counts["potential_axis_swap_rows"] += sum(
                v == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
                for v in data["location_coordinate_qa_status"]
            )
            counts["coordinate_qa_centroid_compatible_rows"] += sum(
                v == "DECLARED_GOVERNORATE_CENTROID_COMPATIBLE"
                for v in data["location_coordinate_qa_status"]
            )
    return counts


def main() -> None:
    if not SOURCE.is_dir():
        raise RuntimeError(f"Validated v8 source panels are missing: {SOURCE}")
    if OUTPUT.exists() and any(OUTPUT.iterdir()):
        raise RuntimeError(f"Refusing to overwrite existing versioned output: {OUTPUT}")

    bronze_root = ROOT / "data/bronze"
    live_partition = bronze_root / "openaq_measurements" / "ingestion_date=2026-12-10"
    live_files = sorted(live_partition.glob("*.parquet"))
    if not live_files:
        raise RuntimeError("The Spark Bronze live OpenAQ partition is missing.")
    if len(live_files) != 1:
        raise RuntimeError(
            f"Expected one isolated live OpenAQ parquet batch, found {len(live_files)}."
        )

    # Prove the mirrored Spark output is the exact run artifact, not an older local file.
    expected_live_sha = (
        "5abd44786b3abe42aaeffc402abadd7ea7d0dd98233e0b8642ebf649533a6175"
    )
    if sha256(live_files[0]) != expected_live_sha:
        raise RuntimeError(
            "Live OpenAQ Bronze Parquet SHA-256 does not match the Spark volume."
        )
    live_parquet = pq.ParquetFile(live_files[0])
    live_rows = live_parquet.metadata.num_rows
    if live_rows != 7:
        raise RuntimeError(
            f"Expected 7 rows in live OpenAQ Bronze batch, found {live_rows}."
        )

    shutil.copytree(SOURCE, OUTPUT)
    namespace = runpy.run_path(
        str(ROOT / "scripts/build_multisource_bronze_panels_v9.py")
    )
    builder = namespace["build_bronze_event_panels"]
    builder.__globals__["OUT"] = OUTPUT
    builder.__globals__["BUILD_WARNINGS"].clear()
    updated_panels, details = builder()

    manifest_path = OUTPUT / "panel_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["panels"].update(updated_panels)
    for panel_name, metadata in manifest["panels"].items():
        copied_path = OUTPUT / Path(metadata["file"]).name
        if not copied_path.is_file():
            raise RuntimeError(f"Copied panel is missing from v9: {panel_name}")
        if panel_name in updated_panels:
            # Ensure updated output points to v9, and binds actual Parquet bytes.
            metadata["file"] = copied_path.relative_to(ROOT).as_posix()
            metadata["sha256"] = sha256(copied_path)
            metadata["bytes"] = copied_path.stat().st_size
            continue
        if sha256(copied_path) != metadata["sha256"]:
            raise RuntimeError(f"Copied panel checksum mismatch in v9: {panel_name}")
        metadata["file"] = copied_path.relative_to(ROOT).as_posix()

    manifest["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    manifest["refresh_version"] = "v9_openaq_coordinate_qa"
    manifest["live_openaq_ingestion"] = {
        "run_ref": LIVE_RUN_REF,
        "topic": "openaq-measurements",
        "kafka_acknowledged_records": 7,
        "bronze_parquet_rows": live_rows,
        "bronze_parquet_sha256": expected_live_sha,
        "provider_availability_verified_records": 0,
        "note": "HTTP response retrieval lineage is captured; provider publication/availability remains unverified.",
    }
    manifest["source_read_warnings"] = (
        manifest.get("source_read_warnings", []) + namespace["BUILD_WARNINGS"]
    )
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    evidence = {}
    for name in (
        "open_meteo_air_quality_bronze",
        "open_meteo_weather_bronze",
        "openaq_measurements_bronze",
    ):
        meta = manifest["panels"].get(name)
        if meta:
            evidence[name] = count_panel_evidence(ROOT / meta["file"])

    lines = [
        "# EAQI Multi-Source Panel Build — v9 OpenAQ Coordinate QA Refresh",
        "",
        "- Baseline: v8; all non-Bronze panels copied and checksum-verified.",
        "- Live source: OpenAQ API v3; 4 Egypt locations inspected, 7 normalized measurements validated, 0 rejected.",
        "- Kafka: 7/7 events acknowledged on local topic `openaq-measurements`.",
        "- Local Spark Bronze: 7 Parquet rows in the 2026-12-10 partition; file SHA-256 verified against the copied host mirror.",
        "- OpenAQ records include exact measurement, sensor-catalogue, and location-catalogue HTTP response descriptors.",
        "- OpenAQ Bronze panels carry a derived, non-correcting governorate-centroid coordinate anomaly screen; this is not a point-in-polygon assignment or label-quality approval.",
        "- Retrieval timestamps and raw response SHA-256 values are observed; provider availability is still unverified.",
        "- Potential latitude/longitude axis conflicts are explicitly flagged; no source coordinates are swapped or repaired.",
        "- OpenAQ station rows remain reference-only pending sensor QA, units, averaging-period, temporal and spatial support checks.",
        "",
        "## Updated panel details",
        "",
    ]
    lines.extend(f"- {item}" for item in details)
    lines += ["", "## Source-vintage evidence", ""]
    for name, counts in evidence.items():
        lines.append(f"### {name}")
        for field, value in counts.items():
            lines.append(f"- {field}: {value:,}")
        lines.append("")
    lines += [
        "## Non-actions",
        "",
        "- No Open-Meteo API request.",
        "- No Airflow DAG or scheduler execution.",
        "- No Azure Event Hubs, Databricks jobs, paid compute, or cloud deployment.",
        "- No ML model training/tuning, model registry, or ML Gold publication.",
        "- No Git commit or push.",
        "",
        f"Panel count: {len(manifest['panels'])}.",
        f"Generated at: {manifest['generated_at_utc']}.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "V9_PANEL_REFRESH_COMPLETE",
                "panel_count": len(manifest["panels"]),
                "updated_panels": updated_panels,
                "live_openaq_rows": live_rows,
                "evidence": evidence,
                "warnings": len(namespace["BUILD_WARNINGS"]),
                "output": str(OUTPUT),
                "report": str(REPORT),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
