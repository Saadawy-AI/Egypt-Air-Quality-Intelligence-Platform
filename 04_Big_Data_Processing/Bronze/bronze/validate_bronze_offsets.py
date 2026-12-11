"""Validate Bronze row counts and Kafka-position uniqueness."""

import json
from pyspark.sql.functions import col

BRONZE_ROOT = "abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi"
DATASETS = ("air_quality", "openaq_measurements", "weather")
metrics = {}
for dataset in DATASETS:
    frame = spark.read.parquet(f"{BRONZE_ROOT}/{dataset}")
    row_count = frame.count()
    duplicate_positions = (
        frame.groupBy("topic", "partition", "offset")
        .count()
        .filter(col("count") > 1)
        .count()
    )
    metrics[dataset] = {
        "rows": row_count,
        "duplicate_kafka_positions": duplicate_positions,
    }
metrics["total_rows"] = sum(metrics[name]["rows"] for name in DATASETS)
metrics["total_duplicate_kafka_positions"] = sum(
    metrics[name]["duplicate_kafka_positions"] for name in DATASETS
)
print("BRONZE_OFFSET_VALIDATION=" + json.dumps(metrics, sort_keys=True))
dbutils.notebook.exit(json.dumps(metrics, sort_keys=True))
