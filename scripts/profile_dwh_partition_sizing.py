"""Read-only monthly DWH partition sizing profile for current Silver Parquet snapshots."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import statistics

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
DATASETS = (
    "openaq_measurements",
    "air_quality",
    "weather",
)


def main() -> int:
    any_files = False
    for dataset_name in DATASETS:
        dataset_root = ROOT / "data" / "silver" / dataset_name
        files = sorted(dataset_root.rglob("*.parquet"))
        if not files:
            print(f"{dataset_name}|NO_PARQUET_FILES")
            continue

        any_files = True
        monthly_rows: dict[str, int] = defaultdict(int)
        sizes = []
        total_rows = 0
        for path in files:
            parquet = pq.ParquetFile(path)
            rows = parquet.metadata.num_rows
            total_rows += rows
            sizes.append(path.stat().st_size)
            if "event_time" not in parquet.schema_arrow.names:
                raise ValueError(f"{path} has no event_time column")
            values = (
                parquet.read(columns=["event_time"]).column("event_time").to_pylist()
            )
            for value in values:
                if value is None:
                    raise ValueError(f"{path} contains null event_time")
                month = (
                    value.astimezone(__import__("datetime").timezone.utc).strftime(
                        "%Y-%m"
                    )
                    if value.tzinfo
                    else value.strftime("%Y-%m")
                )
                monthly_rows[month] += 1

        total_bytes = sum(sizes)
        print(
            f"{dataset_name}|files={len(files)}|rows={total_rows}|"
            f"compressed_mb={total_bytes / 1024 / 1024:.3f}|"
            f"median_file_kb={statistics.median(sizes) / 1024:.2f}|"
            f"max_file_mb={max(sizes) / 1024 / 1024:.3f}"
        )
        for month, rows in sorted(monthly_rows.items()):
            print(f"{dataset_name}|month={month}|rows={rows}")
    print("DWH_PARTITION_SIZING_PROFILE=" + ("PASS" if any_files else "NO_DATA"))
    return 0 if any_files else 1


if __name__ == "__main__":
    raise SystemExit(main())
