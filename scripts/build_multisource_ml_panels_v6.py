"""Create a versioned multi-source panel refresh without mutating v4.

Non-Bronze panels are copied byte-for-byte from the validated v4 baseline.
The three Bronze event panels are rebuilt in bounded Arrow batches using
source-response metadata captured at ingestion.
"""

from __future__ import annotations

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
SOURCE = ROOT / "data/processed/ml_multisource_v5"
OUTPUT = ROOT / "data/processed/ml_multisource_v6"
REPORT = ROOT / "docs/reports/ML_MULTI_SOURCE_PANEL_BUILD_V6_2026-12-10.md"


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
    return counts


def main() -> None:
    if not SOURCE.is_dir():
        raise RuntimeError(f"Validated v5 source panels are missing: {SOURCE}")
    if OUTPUT.exists() and any(OUTPUT.iterdir()):
        raise RuntimeError(f"Refusing to overwrite existing versioned output: {OUTPUT}")

    shutil.copytree(SOURCE, OUTPUT)
    namespace = runpy.run_path(
        str(ROOT / "scripts/build_multisource_bronze_panels_v6.py")
    )
    namespace["OUT"] = OUTPUT
    namespace["BUILD_WARNINGS"].clear()
    updated_panels, details = namespace["build_bronze_event_panels"]()

    manifest_path = OUTPUT / "panel_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["panels"].update(updated_panels)
    # Rebind copied panels to the immutable v6 copy, not the earlier v4/v5 paths.
    for panel_name, metadata in manifest["panels"].items():
        if panel_name in updated_panels:
            continue
        copied_path = OUTPUT / Path(metadata["file"]).name
        if not copied_path.is_file():
            raise RuntimeError(f"Copied panel is missing from v6: {panel_name}")
        if sha256(copied_path) != metadata["sha256"]:
            raise RuntimeError(f"Copied panel checksum mismatch in v6: {panel_name}")
        metadata["file"] = copied_path.relative_to(ROOT).as_posix()
    manifest["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    manifest["refresh_version"] = "v6_openaq_exact_response_lineage_refresh"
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
        "# EAQI Multi-Source Panel Build — v6 OpenAQ Exact-Response Lineage Refresh",
        "",
        "- Baseline: v5 panel registry and all non-Bronze panels copied unchanged.",
        "- Updated: Open-Meteo AQ, Open-Meteo Weather, and OpenAQ Bronze event panels; OpenAQ response lineage is parsed from exact HTTP metadata.",
        "- Bronze event transformation is streamed in 5,000-record Arrow batches.",
        "- Provider availability is verified only when provider run metadata is bound to the exact response and available by retrieval time.",
        "- Ingestion timestamps are retained separately and never substituted for provider availability.",
        "- Raw HTTP response SHA-256 is retained only when captured from exact response bytes.",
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
        "- No new source data was fetched.",
        "- No model training or tuning.",
        "- No Databricks/Azure job, paid compute, or deployment.",
        "- No Git commit or push.",
        "",
        f"Panel count: {len(manifest['panels'])}.",
        f"Generated at: {manifest['generated_at_utc']}.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "V6_PANEL_REFRESH_COMPLETE",
                "panel_count": len(manifest["panels"]),
                "updated_panels": updated_panels,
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
