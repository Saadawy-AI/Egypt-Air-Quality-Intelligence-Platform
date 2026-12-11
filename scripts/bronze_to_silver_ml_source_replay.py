# Databricks notebook source
# Controlled, versioned Bronze -> Silver replay staging.
# This does not touch canonical Silver datasets, streaming checkpoints, Gold, or ML models.
import json
from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType, DoubleType, MapType

spark.conf.set("spark.sql.session.timeZone", "UTC")

BRONZE_ROOT = "abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi"
SILVER_ROOT = "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi"
REPLAY_RUN_ID = "bronze_replay_20261209_v1"
REPLAY_ROOT = f"{SILVER_ROOT}/ml_source_replay_v1/run_id={REPLAY_RUN_ID}"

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
expected = {
    "air_quality": ("open_meteo_air_quality", "air_quality", "model_output"),
    "weather": ("open_meteo_weather", "weather", "model_output"),
    "openaq_measurements": ("openaq", "openaq_measurements", "ground_observation"),
}

# Fail closed: never overwrite an existing replay namespace.
try:
    dbutils.fs.ls(REPLAY_ROOT)
    raise RuntimeError(
        f"Replay target already exists; refusing overwrite: {REPLAY_ROOT}"
    )
except Exception as exc:
    if "Replay target already exists" in str(exc):
        raise
    if (
        "FileNotFoundException" not in str(exc)
        and "Path does not exist" not in str(exc)
        and "not found" not in str(exc).lower()
    ):
        raise

manifest = {
    "manifest_version": "1.0",
    "replay_run_id": REPLAY_RUN_ID,
    "purpose": "lineage_preserving_bronze_to_silver_ml_source_replay",
    "source_layer": BRONZE_ROOT,
    "target_layer": REPLAY_ROOT,
    "write_mode": "new_versioned_namespace_only",
    "provider_vintage_binding": "unknown_unless_response_bound",
    "datasets": {},
}

for dataset, (
    expected_source,
    expected_envelope_dataset,
    expected_source_type,
) in expected.items():
    raw = spark.read.parquet(f"{BRONZE_ROOT}/{dataset}")
    parsed = (
        raw.withColumn("_record", F.from_json("raw_value", record_schema))
        .withColumn(
            "_envelope",
            F.from_json(
                F.col("_record.metadata").getItem("source_envelope_json"),
                envelope_schema,
            ),
        )
        .withColumn("source", F.col("_record.source"))
        .withColumn("country_code", F.col("_record.country_code"))
        .withColumn("governorate", F.col("_record.governorate"))
        .withColumn("governorate_ar", F.col("_record.governorate_ar"))
        .withColumn("latitude", F.col("_record.latitude"))
        .withColumn("longitude", F.col("_record.longitude"))
        .withColumn("event_time_utc", F.to_timestamp(F.col("_record.timestamp")))
        .withColumn(
            "retrieved_at_utc", F.to_timestamp(F.col("_envelope.retrieved_at_utc"))
        )
        .withColumn("source_batch_ref", F.col("_envelope.source_batch_ref"))
        .withColumn("extraction_run_ref", F.col("_envelope.extraction_run_ref"))
        .withColumn("source_envelope_version", F.col("_envelope.envelope_version"))
        .withColumn("source_dataset", F.col("_envelope.dataset"))
        .withColumn("source_type", F.col("_envelope.source_type"))
        .withColumn("source_endpoint", F.col("_envelope.endpoint"))
        .withColumn(
            "response_content_sha256", F.col("_envelope.response_content_sha256")
        )
        .withColumn("retrieval_mode", F.col("_envelope.retrieval_mode"))
        .withColumn("data", F.col("_record.data"))
        .withColumn("metadata", F.col("_record.metadata"))
        .withColumn("payload_sha256", F.sha2("raw_value", 256))
    )
    envelope_valid = (
        F.col("source_envelope_version").eqNullSafe("1.0")
        & F.col("_envelope.source_code").eqNullSafe(F.col("source"))
        & F.col("source_dataset").eqNullSafe(F.lit(expected_envelope_dataset))
        & F.col("source_batch_ref").rlike(r"^sbr1-[0-9a-f]{32}$")
        & F.col("extraction_run_ref").isNotNull()
        & (F.length(F.trim("extraction_run_ref")) > 0)
        & F.col("retrieved_at_utc").isNotNull()
        & F.col("response_content_sha256").rlike(r"^[0-9a-f]{64}$")
        & F.col("source_type").eqNullSafe(F.lit(expected_source_type))
        & F.col("retrieval_mode").isin(
            "latest", "historical", "realtime", "backfill", "forecast"
        )
    )
    base_valid = (
        F.col("_record").isNotNull()
        & F.col("source").eqNullSafe(F.lit(expected_source))
        & F.col("country_code").eqNullSafe(F.lit("EG"))
        & F.col("governorate").isNotNull()
        & (F.length(F.trim("governorate")) > 0)
        & F.col("latitude").between(21.5, 32.2)
        & F.col("longitude").between(24.5, 37.0)
        & F.col("event_time_utc").isNotNull()
        & F.col("data").isNotNull()
        & (F.size("data") > 0)
        & envelope_valid
    )
    if dataset == "openaq_measurements":
        source_valid = (
            F.col("metadata").getItem("sensor_id").isNotNull()
            & F.col("data").getItem("pollutant").isNotNull()
            & F.col("data").getItem("unit").isNotNull()
            & F.expr("try_cast(data['value'] as double)").isNotNull()
        )
    else:
        numeric_values = F.expr(
            "forall(map_values(data), v -> try_cast(v as double) is not null "
            "and not isnan(try_cast(v as double)))"
        )
        source_valid = numeric_values
        if dataset == "air_quality":
            source_valid = (
                source_valid
                & F.expr("try_cast(data['us_aqi'] as double) is not null")
                & F.expr("try_cast(data['pm2_5'] as double) is not null")
            )
        if dataset == "weather":
            source_valid = (
                source_valid
                & F.expr("try_cast(data['temperature_2m'] as double) is not null")
                & F.expr("try_cast(data['relative_humidity_2m'] as double) is not null")
                & F.expr("try_cast(data['wind_speed_10m'] as double) is not null")
            )
    staged = (
        parsed.withColumn(
            "is_valid", F.coalesce(base_valid & source_valid, F.lit(False))
        )
        .withColumn(
            "event_local_ts", F.from_utc_timestamp("event_time_utc", "Africa/Cairo")
        )
        .withColumn("event_local_date", F.to_date("event_local_ts"))
        .withColumn("event_local_hour", F.hour("event_local_ts"))
        .withColumn(
            "period_code",
            F.when(F.col("event_local_hour") < 8, "00_08")
            .when(F.col("event_local_hour") < 16, "08_16")
            .otherwise("16_24"),
        )
        .withColumn("provider_model", F.col("metadata").getItem("provider_model"))
        .withColumn(
            "provider_vintage_binding_status",
            F.coalesce(
                F.col("metadata").getItem("provider_model_metadata_binding_status"),
                F.lit("not_applicable_or_not_recorded"),
            ),
        )
        .withColumn(
            "requested_forecast_days",
            F.col("metadata").getItem("requested_forecast_days"),
        )
        .withColumn(
            "native_model_interval_seconds",
            F.col("metadata").getItem("native_model_interval_seconds"),
        )
        .withColumn(
            "source_snapshot_id",
            F.sha2(
                F.concat_ws(
                    "||",
                    F.coalesce("source", F.lit("")),
                    F.coalesce("governorate", F.lit("")),
                    F.coalesce(
                        F.date_format("event_time_utc", "yyyy-MM-dd'T'HH:mm:ss'Z'"),
                        F.lit(""),
                    ),
                    F.coalesce("extraction_run_ref", F.lit("")),
                    F.coalesce("response_content_sha256", F.lit("")),
                    F.coalesce("payload_sha256", F.lit("")),
                ),
                256,
            ),
        )
        .cache()
    )
    total = staged.count()
    accepted = staged.filter(F.col("is_valid")).select(
        "source_snapshot_id",
        "source",
        "country_code",
        "governorate",
        "governorate_ar",
        "latitude",
        "longitude",
        "event_time_utc",
        "event_local_ts",
        "event_local_date",
        "event_local_hour",
        "period_code",
        "retrieved_at_utc",
        "retrieval_mode",
        "source_type",
        "source_dataset",
        "source_endpoint",
        "source_batch_ref",
        "extraction_run_ref",
        "source_envelope_version",
        "response_content_sha256",
        "payload_sha256",
        "provider_model",
        "provider_vintage_binding_status",
        "requested_forecast_days",
        "native_model_interval_seconds",
        "data",
        "metadata",
        "topic",
        "partition",
        "offset",
        "kafka_timestamp",
        "ingestion_timestamp",
        "ingestion_date",
    )
    rejected = staged.filter(~F.col("is_valid")).select(
        "topic",
        "partition",
        "offset",
        "ingestion_timestamp",
        "ingestion_date",
        "raw_value",
        "payload_sha256",
        "source",
        "governorate",
        "event_time_utc",
        "source_batch_ref",
        "extraction_run_ref",
        "response_content_sha256",
    )
    accepted_count = accepted.count()
    rejected_count = rejected.count()
    if total != accepted_count + rejected_count:
        raise RuntimeError(
            f"Row accounting failed for {dataset}: {total} != {accepted_count}+{rejected_count}"
        )
    if accepted.select("source_snapshot_id").distinct().count() != accepted_count:
        raise RuntimeError(f"Non-unique source_snapshot_id detected in {dataset}")
    if rejected_count:
        rejected_path = f"{REPLAY_ROOT}/{dataset}/quarantine"
        rejected.write.mode("overwrite").partitionBy("ingestion_date").parquet(
            rejected_path
        )
    accepted_path = f"{REPLAY_ROOT}/{dataset}/accepted"
    accepted.write.mode("overwrite").partitionBy("ingestion_date").parquet(
        accepted_path
    )
    persisted_count = spark.read.parquet(accepted_path).count()
    if persisted_count != accepted_count:
        raise RuntimeError(
            f"Silver read-back count mismatch for {dataset}: expected={accepted_count}, actual={persisted_count}"
        )
    manifest["datasets"][dataset] = {
        "bronze_rows": total,
        "accepted_rows": accepted_count,
        "quarantined_rows": rejected_count,
        "accepted_path": accepted_path,
        "quarantine_path": f"{REPLAY_ROOT}/{dataset}/quarantine"
        if rejected_count
        else None,
        "distinct_source_snapshot_ids": accepted.select("source_snapshot_id")
        .distinct()
        .count(),
        "distinct_governorates": accepted.select("governorate").distinct().count(),
        "distinct_extraction_runs": accepted.select("extraction_run_ref")
        .distinct()
        .count(),
        "event_time_min_utc": str(accepted.agg(F.min("event_time_utc")).first()[0]),
        "event_time_max_utc": str(accepted.agg(F.max("event_time_utc")).first()[0]),
    }
    staged.unpersist()

manifest["status"] = "validated_and_persisted"
manifest["total_bronze_rows"] = sum(
    v["bronze_rows"] for v in manifest["datasets"].values()
)
manifest["total_accepted_rows"] = sum(
    v["accepted_rows"] for v in manifest["datasets"].values()
)
manifest["total_quarantined_rows"] = sum(
    v["quarantined_rows"] for v in manifest["datasets"].values()
)
manifest_uri = f"{REPLAY_ROOT}/_MANIFEST.json"
dbutils.fs.put(
    manifest_uri, json.dumps(manifest, default=str, ensure_ascii=False, indent=2), True
)
print(
    "BRONZE_TO_SILVER_REPLAY=" + json.dumps(manifest, default=str, ensure_ascii=False)
)
dbutils.notebook.exit(json.dumps(manifest, default=str, ensure_ascii=False))
