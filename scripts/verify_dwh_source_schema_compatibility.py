"""Verify read-time schema compatibility for OpenAQ streaming and historical Silver Parquet."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.dataset as ds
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
DEFAULT_SOURCE_DIR = ROOT / "data/silver/openaq_measurements"
SUPPORTED_EVENT_TIME_TYPES = {pa.timestamp("us"), pa.timestamp("ns")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir",
        default=os.getenv("EAQI_OPENAQ_SILVER_PATH", str(DEFAULT_SOURCE_DIR)),
        help="Authoritative OpenAQ Silver Parquet directory (or set EAQI_OPENAQ_SILVER_PATH).",
    )
    args = parser.parse_args()
    source_dir = Path(args.source_dir).expanduser()
    if not source_dir.exists():
        print(f"OpenAQ Silver source directory does not exist: {source_dir}")
        print("SOURCE_SCHEMA_COMPATIBILITY=NOT_RUN_SOURCE_PATH_MISSING")
        return 2
    files = sorted(source_dir.rglob("*.parquet"))
    if not files:
        print(f"No OpenAQ Silver Parquet files found under {source_dir}")
        print("SOURCE_SCHEMA_COMPATIBILITY=NOT_RUN_NO_ACTIVE_DATA")
        return 2

    schemas_by_text = {}
    expected_rows = 0
    for file_path in files:
        parquet_file = pq.ParquetFile(file_path)
        schemas_by_text.setdefault(
            str(parquet_file.schema_arrow), parquet_file.schema_arrow
        )
        expected_rows += parquet_file.metadata.num_rows

    schemas = list(schemas_by_text.values())
    if len(schemas) < 2:
        print(f"INFO only {len(schemas)} physical schema variant(s) currently present")
    else:
        print(
            f"PASS discovered {len(schemas)} physical schema variants across {len(files)} files"
        )

    try:
        unified_schema = pa.unify_schemas(schemas, promote_options="permissive")
    except Exception as exc:
        raise RuntimeError(
            f"Parquet schemas cannot be permissively unified: {exc}"
        ) from exc

    required = {"record_id", "timestamp", "event_time", "data", "metadata"}
    missing = sorted(required - set(unified_schema.names))
    if missing:
        raise ValueError(f"Unified schema misses required fields: {missing}")

    event_time_type = unified_schema.field("event_time").type
    if event_time_type not in SUPPORTED_EVENT_TIME_TYPES:
        raise ValueError(
            "Unexpected unified event_time type: "
            f"{event_time_type}; supported={sorted(map(str, SUPPORTED_EVENT_TIME_TYPES))}"
        )
    if unified_schema.field("timestamp").type != pa.string():
        raise ValueError(
            f"Unexpected source timestamp type: {unified_schema.field('timestamp').type}"
        )

    dataset = ds.dataset(files, format="parquet", schema=unified_schema)
    projection_columns = ["record_id", "event_time"]
    projection_columns.extend(
        name for name in ("ingestion_date", "batch_id") if name in unified_schema.names
    )
    table = dataset.to_table(columns=projection_columns)
    if table.num_rows != expected_rows:
        raise ValueError(
            f"Row count mismatch after schema union: {table.num_rows} != {expected_rows}"
        )

    record_ids = table.column("record_id").to_pylist()
    if any(value is None for value in record_ids):
        raise ValueError("Null record_id found after schema union")
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Duplicate record_id found after schema union")

    print(
        f"PASS permissive schema union read {table.num_rows} rows from {len(files)} files under {source_dir}"
    )
    print("PASS all record_id values are non-null and unique")
    print(f"Unified event_time type: {event_time_type}")
    print(
        f"Unified record_id nullable declaration: {unified_schema.field('record_id').nullable}"
    )
    print(
        f"Optional historical fields: ingestion_date={'ingestion_date' in unified_schema.names}, batch_id={'batch_id' in unified_schema.names}"
    )
    print("SOURCE_SCHEMA_COMPATIBILITY=PASS")
    print("No source Parquet files were rewritten.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
