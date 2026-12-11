"""Run the real Silver foreachBatch writer against an isolated Bronze probe.

This utility is deliberately restricted to dedicated staging/probe roots. It
never starts the long-lived Silver stream, uses no production checkpoint, and
suppresses Kafka batch notifications.
"""

from __future__ import annotations

import argparse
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


def _probe_path(value: str, prefix: str) -> str:
    normalized = value.rstrip("/")
    if not normalized.startswith(prefix):
        raise ValueError(f"Probe path must start with {prefix!r}: {normalized}")
    return normalized


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bronze-root", required=True)
    parser.add_argument("--silver-root", required=True)
    parser.add_argument("--quarantine-root", required=True)
    parser.add_argument("--batch-id", type=int, default=1)
    args = parser.parse_args()

    bronze_root = _probe_path(
        args.bronze_root, "/opt/project-data/staging/bronze_probe_"
    )
    silver_root = _probe_path(args.silver_root, "/opt/project-data/silver_probe_")
    quarantine_root = _probe_path(
        args.quarantine_root, "/opt/project-data/quarantine_probe_"
    )

    os.environ["BRONZE_BASE_URI"] = bronze_root
    os.environ["SILVER_BASE_URI"] = silver_root
    os.environ["QUARANTINE_BASE_URI"] = quarantine_root
    os.environ["CHECKPOINT_BASE_URI"] = "/opt/project-data/checkpoints_probe_unused"

    sys.path.insert(0, str(ROOT / "04_Big_Data_Processing" / "Shared_Components"))
    import silver.ingestion as silver  # noqa: E402
    from pyspark.sql import functions as F  # noqa: E402

    # The isolated probe verifies the exact Silver foreachBatch writer without
    # publishing a batch notification to the running Kafka broker.
    silver.publish_batch_notification = lambda *unused: None

    spark = silver.create_spark_session()
    spark.sparkContext.setLogLevel("WARN")
    try:
        source_path = f"{bronze_root}/openaq_measurements"
        bronze = spark.read.schema(silver.BRONZE_SCHEMA).parquet(source_path)
        parsed = silver.parse_bronze_records(bronze)
        counts = parsed.agg(
            F.count(F.lit(1)).alias("input_rows"),
            F.count(F.when(F.col("_is_valid"), F.lit(1))).alias("valid_rows"),
            F.count(F.when(~F.col("_is_valid"), F.lit(1))).alias("invalid_rows"),
        ).first()
        print(
            "ISOLATED_SILVER_PROBE_INPUT "
            f"input={counts['input_rows']} valid={counts['valid_rows']} "
            f"invalid={counts['invalid_rows']}"
        )
        if counts["input_rows"] == 0 or counts["valid_rows"] == 0:
            raise RuntimeError("Isolated Bronze probe has no valid OpenAQ rows.")

        silver.write_batch(
            parsed,
            args.batch_id,
            "openaq_measurements",
            spark,
        )
        output_path = f"{silver_root}/openaq_measurements/batch_id={args.batch_id:020d}"
        persisted_rows = spark.read.parquet(output_path).count()
        if persisted_rows != counts["valid_rows"]:
            raise RuntimeError(
                f"Persisted row mismatch: {persisted_rows} != {counts['valid_rows']}"
            )
        print(f"ISOLATED_SILVER_PROBE=PASS rows={persisted_rows} output={output_path}")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
