# Databricks notebook source
# Read-only Azure Bronze inventory for historical ML source feasibility.
# This notebook does not write to Bronze, Silver, Gold, or checkpoints.
import json
from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType, DoubleType, MapType

BRONZE_ROOT = "abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi"
DATASETS = ["air_quality", "weather", "openaq_measurements"]

record_schema = StructType(
    [
        StructField("schema_version", StringType()),
        StructField("source", StringType()),
        StructField("country_code", StringType()),
        StructField("governorate", StringType()),
        StructField("governorate_ar", StringType()),
        StructField("latitude", DoubleType()),
        StructField("longitude", DoubleType()),
        StructField("timestamp", StringType()),
        StructField("ingested_at", StringType()),
        StructField("data", MapType(StringType(), StringType())),
        StructField("metadata", MapType(StringType(), StringType())),
    ]
)
envelope_schema = StructType(
    [
        StructField("envelope_version", StringType()),
        StructField("source_code", StringType()),
        StructField("dataset", StringType()),
        StructField("source_batch_ref", StringType()),
        StructField("extraction_run_ref", StringType()),
        StructField("retrieved_at_utc", StringType()),
        StructField("retrieval_mode", StringType()),
        StructField("endpoint", StringType()),
        StructField("response_content_sha256", StringType()),
        StructField("source_type", StringType()),
    ]
)

report = {
    "audit": "azure_bronze_historical_source_inventory",
    "read_only": True,
    "bronze_root": BRONZE_ROOT,
    "datasets": {},
}
for name in DATASETS:
    raw = spark.read.parquet(f"{BRONZE_ROOT}/{name}")
    parsed = (
        raw.withColumn("_record", F.from_json("raw_value", record_schema))
        .withColumn(
            "_envelope",
            F.from_json(
                F.col("_record.metadata").getItem("source_envelope_json"),
                envelope_schema,
            ),
        )
        .withColumn("event_time", F.to_timestamp(F.col("_record.timestamp")))
        .withColumn("retrieved_at", F.to_timestamp(F.col("_envelope.retrieved_at_utc")))
        .withColumn("event_month", F.date_format("event_time", "yyyy-MM"))
    )
    base = {
        "rows": raw.count(),
        "ingestion_date_bounds": [
            r.asDict(recursive=True)
            for r in raw.agg(
                F.min("ingestion_date").alias("min_ingestion_date"),
                F.max("ingestion_date").alias("max_ingestion_date"),
            ).collect()
        ],
        "event_and_retrieval_bounds": [
            r.asDict(recursive=True)
            for r in parsed.agg(
                F.min("event_time").alias("min_event_time_utc"),
                F.max("event_time").alias("max_event_time_utc"),
                F.min("retrieved_at").alias("min_retrieved_at_utc"),
                F.max("retrieved_at").alias("max_retrieved_at_utc"),
            ).collect()
        ],
        "null_or_unparsed_payloads": raw.filter(
            F.col("raw_value").isNull() | (F.col("raw_value") == "")
        ).count()
        + parsed.filter(F.col("_record").isNull()).count(),
        "distinct_raw_payload_hashes": raw.select(F.sha2("raw_value", 256).alias("h"))
        .distinct()
        .count(),
        "governorates": [
            r.asDict(recursive=True)
            for r in parsed.groupBy(F.col("_record.governorate").alias("governorate"))
            .count()
            .orderBy(F.desc("count"), "governorate")
            .collect()
        ],
        "retrieval_profile": [
            r.asDict(recursive=True)
            for r in parsed.groupBy(
                F.col("_record.source").alias("source"),
                F.col("_envelope.retrieval_mode").alias("retrieval_mode"),
                F.col("_envelope.source_type").alias("source_type"),
                F.col("_record.metadata")
                .getItem("provider_model")
                .alias("provider_model"),
                F.col("_record.metadata")
                .getItem("requested_forecast_days")
                .alias("requested_forecast_days"),
                F.col("_record.metadata")
                .getItem("provider_model_metadata_binding_status")
                .alias("metadata_binding_status"),
            )
            .count()
            .orderBy("source", "retrieval_mode")
            .collect()
        ],
        "lineage_cardinality": [
            r.asDict(recursive=True)
            for r in parsed.agg(
                F.countDistinct(F.col("_envelope.source_batch_ref")).alias(
                    "distinct_source_batches"
                ),
                F.countDistinct(F.col("_envelope.extraction_run_ref")).alias(
                    "distinct_extraction_runs"
                ),
                F.countDistinct(F.col("_envelope.response_content_sha256")).alias(
                    "distinct_response_hashes"
                ),
                F.sum(
                    F.when(F.col("_envelope.source_batch_ref").isNull(), 1).otherwise(0)
                ).alias("missing_source_batch_ref"),
                F.sum(
                    F.when(F.col("_envelope.extraction_run_ref").isNull(), 1).otherwise(
                        0
                    )
                ).alias("missing_extraction_run_ref"),
            ).collect()
        ],
        "monthly_event_counts": [
            r.asDict(recursive=True)
            for r in parsed.groupBy("event_month")
            .count()
            .orderBy("event_month")
            .collect()
        ],
    }
    if name == "air_quality":
        base["aqi_and_pm25_bounds"] = [
            r.asDict(recursive=True)
            for r in parsed.agg(
                F.min(F.expr("try_cast(_record.data['us_aqi'] as double)")).alias(
                    "min_us_aqi"
                ),
                F.max(F.expr("try_cast(_record.data['us_aqi'] as double)")).alias(
                    "max_us_aqi"
                ),
                F.sum(
                    F.when(
                        F.expr(
                            "try_cast(_record.data['us_aqi'] as double)"
                        ).isNotNull(),
                        1,
                    ).otherwise(0)
                ).alias("non_null_us_aqi"),
                F.min(F.expr("try_cast(_record.data['pm2_5'] as double)")).alias(
                    "min_pm25"
                ),
                F.max(F.expr("try_cast(_record.data['pm2_5'] as double)")).alias(
                    "max_pm25"
                ),
                F.sum(
                    F.when(
                        F.expr("try_cast(_record.data['pm2_5'] as double)").isNotNull(),
                        1,
                    ).otherwise(0)
                ).alias("non_null_pm25"),
            ).collect()
        ]
        base["governorate_month_counts"] = [
            r.asDict(recursive=True)
            for r in parsed.groupBy(
                F.col("_record.governorate").alias("governorate"), "event_month"
            )
            .count()
            .orderBy("governorate", "event_month")
            .collect()
        ]
    report["datasets"][name] = base

payload = json.dumps(report, default=str, ensure_ascii=False)
print("AZURE_BRONZE_ML_SOURCE_AUDIT=" + payload)
dbutils.notebook.exit(payload)
