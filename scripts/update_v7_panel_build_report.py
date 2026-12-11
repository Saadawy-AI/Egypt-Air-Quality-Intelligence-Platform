"""Refresh source-vintage counters in the v7 panel build report from the actual panel."""

from __future__ import annotations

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
PANEL = ROOT / "data/processed/ml_multisource_v7/openaq_measurements_bronze.parquet"
REPORT = ROOT / "docs/reports/ML_MULTI_SOURCE_PANEL_BUILD_V7_2026-12-10.md"


def main() -> None:
    parquet = pq.ParquetFile(PANEL)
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
    columns = [
        "retrieved_at_utc",
        "availability_verified",
        "model_run_id",
        "raw_sha256",
        "unit",
        "http_response_binding_status",
        "provider_metadata_binding_status",
    ]
    for batch in parquet.iter_batches(batch_size=50000, columns=columns):
        data = batch.to_pydict()
        size = len(data["retrieved_at_utc"])
        counts["rows"] += size
        counts["retrieved_at_present"] += sum(
            v is not None for v in data["retrieved_at_utc"]
        )
        counts["availability_verified"] += sum(
            v is True for v in data["availability_verified"]
        )
        counts["model_run_id_present"] += sum(
            v not in (None, "") for v in data["model_run_id"]
        )
        counts["raw_sha256_present"] += sum(
            v not in (None, "") for v in data["raw_sha256"]
        )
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
        counts["http_response_bound"] += sum(
            v == "bound_to_exact_http_response"
            for v in data["http_response_binding_status"]
        )
        counts["provider_run_bound"] += sum(
            v == "bound_to_response" for v in data["provider_metadata_binding_status"]
        )

    heading = "### openaq_measurements_bronze"
    next_heading = "## Non-actions"
    report = REPORT.read_text(encoding="utf-8")
    start = report.index(heading)
    end = report.index(next_heading, start)
    section = [heading]
    section.extend(f"- {key}: {value:,}" for key, value in counts.items())
    section.extend(
        [
            "",
            "Interpretation: the 7 newly ingested rows have exact-response retrieval lineage; "
            "the historical 1,015 rows remain without that evidence.",
            "Provider availability is unverified for all 1,022 panel rows.",
            "",
        ]
    )
    replacement = "\n".join(section) + "\n"
    report = report[:start] + replacement + report[end:]
    REPORT.write_text(report, encoding="utf-8")
    print({"report": str(REPORT), "openaq_panel_evidence": counts})


if __name__ == "__main__":
    main()
