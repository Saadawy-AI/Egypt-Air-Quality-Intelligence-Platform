"""Run a bounded Spark Structured Streaming probe with isolated paths/checkpoint.

The input records are real normalized OpenAQ measurements wrapped in staged
Bronze envelopes. This utility never targets the active lake or checkpoint.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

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


def _probe_path(value: str, prefix: str) -> str:
    normalized = value.rstrip("/")
    if not normalized.startswith(prefix):
        raise ValueError(f"Probe path must start with {prefix!r}: {normalized}")
    return normalized


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", required=True)
    parser.add_argument("--bronze-root", required=True)
    parser.add_argument("--silver-root", required=True)
    parser.add_argument("--quarantine-root", required=True)
    parser.add_argument("--checkpoint-root", required=True)
    parser.add_argument("--watermark-delay", default="0 seconds")
    parser.add_argument("--trigger-interval", default="2 seconds")
    args = parser.parse_args()

    input_root = _probe_path(
        args.input_root, "/opt/project-data/staging/bronze_probe_stream_inputs_"
    )
    bronze_root = _probe_path(
        args.bronze_root, "/opt/project-data/staging/bronze_probe_stream_"
    )
    silver_root = _probe_path(
        args.silver_root, "/opt/project-data/silver_probe_stream_"
    )
    quarantine_root = _probe_path(
        args.quarantine_root, "/opt/project-data/quarantine_probe_stream_"
    )
    checkpoint_root = _probe_path(
        args.checkpoint_root, "/opt/project-data/checkpoints_probe_stream_"
    )

    os.environ["BRONZE_BASE_URI"] = bronze_root
    os.environ["SILVER_BASE_URI"] = silver_root
    os.environ["QUARANTINE_BASE_URI"] = quarantine_root
    os.environ["CHECKPOINT_BASE_URI"] = checkpoint_root
    os.environ["SILVER_WATERMARK_DELAY"] = args.watermark_delay
    os.environ["SILVER_TRIGGER_INTERVAL"] = args.trigger_interval

    sys.path.insert(0, str(ROOT / "04_Big_Data_Processing" / "Shared_Components"))
    import silver.ingestion as silver  # noqa: E402

    # Isolated stream only: never publish notifications to the live Kafka topic.
    silver.publish_batch_notification = lambda *unused: None

    spark = silver.create_spark_session()
    spark.sparkContext.setLogLevel("WARN")
    query = None
    try:
        source_dir = Path(input_root) / "openaq_measurements"
        staged_files = sorted(source_dir.glob("input-*.parquet"))
        if len(staged_files) < 3:
            raise ValueError("At least three staged Bronze probe files are required.")

        query = silver.create_stream(
            spark,
            topic="openaq-measurements",
            dataset_name="openaq_measurements",
        )
        target_dir = Path(bronze_root) / "openaq_measurements"
        target_dir.mkdir(parents=True, exist_ok=True)
        seen_progress = 0
        for source_file in staged_files:
            temporary = target_dir / (source_file.name + ".copying")
            final_path = target_dir / ("part-" + source_file.name)
            shutil.copy2(source_file, temporary)
            os.replace(temporary, final_path)
            query.processAllAvailable()
            progress = query.recentProgress
            seen_progress = len(progress)
            cumulative_input_rows = sum(
                int(item.get("numInputRows", 0)) for item in progress
            )
            last = progress[-1] if progress else {}
            print(
                "STREAM_PROBE_MICROBATCH "
                f"file={source_file.name} progress_batches={seen_progress} "
                f"cumulative_input_rows={cumulative_input_rows} "
                f"last_batch_input_rows={last.get('numInputRows', 0)}"
            )

        query.processAllAvailable()
        output_dir = Path(silver_root) / "openaq_measurements"
        parquet_files = list(output_dir.rglob("*.parquet"))
        if not parquet_files:
            raise RuntimeError(
                "Isolated Structured Streaming query produced no Silver Parquet files."
            )
        total_rows = spark.read.parquet(str(output_dir)).count()
        if total_rows != len(staged_files):
            raise RuntimeError(
                f"Structured Streaming row mismatch: {total_rows} != {len(staged_files)}"
            )
        progress = query.recentProgress
        total_input_rows = sum(int(item.get("numInputRows", 0)) for item in progress)
        if total_input_rows != len(staged_files):
            raise RuntimeError(
                f"Structured Streaming input mismatch: {total_input_rows} != {len(staged_files)}"
            )
        print(
            "ISOLATED_STRUCTURED_STREAMING_PROBE=PASS "
            f"input_rows={total_input_rows} output_rows={total_rows} "
            f"parquet_files={len(parquet_files)} microbatches={seen_progress} "
            f"output={output_dir} checkpoint={checkpoint_root}"
        )
        return 0
    finally:
        if query is not None and query.isActive:
            query.stop()
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
