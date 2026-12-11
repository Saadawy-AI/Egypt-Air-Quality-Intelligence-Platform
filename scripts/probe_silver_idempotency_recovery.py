"""Isolated Silver idempotency and checkpoint-recovery acceptance probe."""

from __future__ import annotations
import os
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


def main() -> int:
    bronze_source = os.environ["S6_SOURCE_BRONZE"]
    bronze_root = "/opt/project-data/staging/bronze_probe_s6_20261208"
    silver_root = "/opt/project-data/silver_probe_s6_20261208"
    quarantine_root = "/opt/project-data/quarantine_probe_s6_20261208"
    checkpoint_root = "/opt/project-data/checkpoints_probe_s6_20261208"
    os.environ.update(
        {
            "BRONZE_BASE_URI": bronze_root,
            "SILVER_BASE_URI": silver_root,
            "QUARANTINE_BASE_URI": quarantine_root,
            "CHECKPOINT_BASE_URI": checkpoint_root,
            "SILVER_WATERMARK_DELAY": "0 seconds",
            "SILVER_TRIGGER_INTERVAL": "2 seconds",
        }
    )
    sys.path.insert(0, str(ROOT / "04_Big_Data_Processing" / "Shared_Components"))
    import silver.ingestion as silver  # noqa: E402
    from pyspark.sql import functions as F  # noqa: E402

    silver.publish_batch_notification = lambda *unused: None
    spark = silver.create_spark_session()
    spark.sparkContext.setLogLevel("WARN")
    try:
        source = spark.read.schema(silver.BRONZE_SCHEMA).parquet(bronze_source)
        source_count = source.count()
        if source_count < 3:
            raise RuntimeError(f"Insufficient probe input rows: {source_count}")
        parsed = silver.parse_bronze_records(source)
        valid_count = parsed.filter(F.col("_is_valid")).count()
        rejected_count = parsed.filter(~F.col("_is_valid")).count()
        if valid_count == 0:
            raise RuntimeError("Probe input contains no valid Silver records.")

        # Replay the same foreachBatch batch ID and compare business rows,
        # not Spark-generated part-file names (which are intentionally random).
        silver.write_batch(parsed, 777, "openaq_measurements", spark)
        output = f"{silver_root}/openaq_measurements/batch_id=00000000000000000777"
        first = (
            spark.read.parquet(output)
            .select("record_id", "content_fingerprint")
            .orderBy("record_id", "content_fingerprint")
            .collect()
        )
        silver.write_batch(parsed, 777, "openaq_measurements", spark)
        second = (
            spark.read.parquet(output)
            .select("record_id", "content_fingerprint")
            .orderBy("record_id", "content_fingerprint")
            .collect()
        )
        if len(first) != valid_count or second != first:
            raise RuntimeError(
                f"Batch replay changed logical rows: valid={valid_count}, "
                f"first={len(first)}, replay={len(second)}"
            )
        print(
            "S6_BATCH_REPLAY=PASS "
            f"source={source_count} valid={valid_count} rejected={rejected_count} "
            f"first_rows={len(first)} replay_rows={len(second)}"
        )

        # Start, stop, and restart with the same isolated checkpoint.
        stream_bronze = f"{bronze_root}/openaq_measurements"
        source.coalesce(2).write.mode("overwrite").parquet(stream_bronze)
        query = silver.create_stream(
            spark,
            topic="openaq-measurements",
            dataset_name="openaq_measurements",
        )
        query.processAllAvailable()
        if query.exception() is not None:
            raise query.exception()
        query.stop()
        stream_output = f"{silver_root}/openaq_measurements"
        first_count = spark.read.parquet(stream_output).count()

        query2 = silver.create_stream(
            spark,
            topic="openaq-measurements",
            dataset_name="openaq_measurements",
        )
        query2.processAllAvailable()
        if query2.exception() is not None:
            raise query2.exception()
        query2.stop()
        second_count = spark.read.parquet(stream_output).count()
        if first_count == 0 or second_count != first_count:
            raise RuntimeError(
                f"Checkpoint restart changed row count: {first_count} -> {second_count}"
            )
        print(
            "S6_CHECKPOINT_RESTART=PASS "
            f"first_run_rows={first_count} after_restart_rows={second_count} "
            f"checkpoint={checkpoint_root}"
        )
        print("S6_IDEMPOTENCY_AND_RECOVERY=PASS")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
