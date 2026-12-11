# ruff: noqa: F821  # spark and dbutils are injected by Databricks notebooks.
# Databricks notebook source
# EAQI Bronze Serverless AvailableNow: Event Hubs -> ADLS Gen2 Parquet.
# Keep this source in Git and deploy it to /Shared/eaqi/notebooks/bronze_available_now.
import json

from pyspark.sql.functions import (
    col,
    count,
    current_date,
    current_timestamp,
    date_sub,
    get_json_object,
    max as spark_max,
    min as spark_min,
    to_date,
    to_timestamp,
)

spark.conf.set("spark.sql.session.timeZone", "UTC")

NAMESPACE = "eaqi-eventhubs-uaenorth-01"
BOOTSTRAP = f"{NAMESPACE}.servicebus.windows.net:9093"
CREDENTIAL = "eaqi-eventhubs"
BRONZE_ROOT = "abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi"
CHECKPOINT_ROOT = "abfss://checkpoints@egypthairqualitylake.dfs.core.windows.net/eaqi"
MAX_OFFSETS = "500"
TOPICS = {
    "air-quality": "air_quality",
    "openaq-measurements": "openaq_measurements",
    "weather": "weather",
}

queries = {}

# Start all topic readers before awaiting any one topic.
for topic, dataset in TOPICS.items():
    kafka_stream = (
        spark.readStream.format("kafka")
        .option("databricks.serviceCredential", CREDENTIAL)
        .option("kafka.bootstrap.servers", BOOTSTRAP)
        .option("subscribe", topic)
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "true")
        .option("maxOffsetsPerTrigger", MAX_OFFSETS)
        .option("kafka.request.timeout.ms", "60000")
        .option("kafka.metadata.max.age.ms", "180000")
        .load()
    )
    records = (
        kafka_stream.select(
            col("key").cast("string").alias("kafka_key"),
            col("value").cast("string").alias("raw_value"),
            col("topic"),
            col("partition"),
            col("offset"),
            col("timestamp").alias("kafka_timestamp"),
        )
        .withColumn("ingestion_timestamp", current_timestamp())
        .withColumn("ingestion_date", to_date(col("ingestion_timestamp")))
    )

    output_path = f"{BRONZE_ROOT}/{dataset}"
    checkpoint_path = f"{CHECKPOINT_ROOT}/{dataset}"
    query = (
        records.writeStream.format("parquet")
        .outputMode("append")
        .option("path", output_path)
        .option("checkpointLocation", checkpoint_path)
        .partitionBy("ingestion_date")
        .trigger(availableNow=True)
        .start()
    )
    queries[dataset] = (query, output_path)

# Capture evidence per dataset. The counts are limited to the recent ingestion
# window so the diagnostic does not scan the entire historical Bronze lake.
results = {}
for dataset, (query, output_path) in queries.items():
    query.awaitTermination()

    try:
        progress = query.lastProgress or {}
    except Exception as exc:
        progress = {"progress_read_error": f"{type(exc).__name__}: {exc}"}

    try:
        recent = (
            spark.read.parquet(output_path)
            .filter(col("ingestion_date") >= date_sub(current_date(), 3))
        )
        recent_rows = recent.count()
        by_source = (
            recent.select(
                get_json_object(col("raw_value"), "$.source").alias("source"),
                to_timestamp(
                    get_json_object(
                        col("raw_value"), "$.metadata.retrieved_at_utc"
                    )
                ).alias("retrieved_at_utc"),
                get_json_object(
                    col("raw_value"), "$.metadata.extraction_run_ref"
                ).alias("extraction_run_ref"),
            )
            .groupBy("source")
            .agg(
                count("*").alias("rows"),
                spark_min("retrieved_at_utc").alias("earliest_retrieval_utc"),
                spark_max("retrieved_at_utc").alias("latest_retrieval_utc"),
            )
            .orderBy("source")
            .collect()
        )
        source_summaries = [row.asDict(recursive=True) for row in by_source]
    except Exception as exc:
        recent_rows = None
        source_summaries = []
        results_error = f"{type(exc).__name__}: {exc}"
    else:
        results_error = None

    results[dataset] = {
        "recent_bronze_rows_last_3_days": recent_rows,
        "last_progress": progress,
        "sources": source_summaries,
        "inspection_error": results_error,
        "output_path": output_path,
        "checkpoint_path": f"{CHECKPOINT_ROOT}/{dataset}",
    }
    print(
        "BRONZE_AVAILABLE_NOW_RESULT "
        + json.dumps(results[dataset], ensure_ascii=False, default=str)
    )

summary = {"status": "success", "datasets": results}
print("BRONZE_AVAILABLE_NOW_SUMMARY " + json.dumps(summary, ensure_ascii=False, default=str))
dbutils.notebook.exit(json.dumps(summary, ensure_ascii=False, default=str))
