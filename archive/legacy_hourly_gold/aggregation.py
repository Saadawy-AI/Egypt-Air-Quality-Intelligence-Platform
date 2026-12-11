import logging
import os
import sys
import time
from datetime import datetime, timezone

from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    avg,
    coalesce,
    col,
    count,
    countDistinct,
    explode,
    from_json,
    lit,
    map_entries,
    when,
    max as spark_max,
    min as spark_min,
    struct,
    to_date,
    window,
)
from pyspark.sql.types import (
    DateType,
    DoubleType,
    IntegerType,
    LongType,
    MapType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)


logging.basicConfig(level=logging.INFO)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kafka_security import default_bootstrap_servers, with_kafka_security_options  # noqa: E402
from lake_paths import checkpoint_path, lake_path  # noqa: E402
from storage import ensure_directory, exists, join_path, write_json_atomic  # noqa: E402

logger = logging.getLogger("GoldAggregation")


class PermanentNotificationError(ValueError):
    """A deterministic notification/data-contract failure suitable for DLQ."""

FINITE_DOUBLE_MAX = sys.float_info.max

SILVER_BASE_PATH = lake_path("silver")
GOLD_PATH = lake_path("gold", "hourly_measurements_v4")
GOLD_DLQ_PATH = os.getenv("GOLD_DLQ_PATH", lake_path("gold", "dead_letter"))
CHECKPOINT_PATH = checkpoint_path("gold_notifications_v5")
KAFKA_BOOTSTRAP_SERVERS = default_bootstrap_servers()
SILVER_NOTIFICATION_TOPIC = "silver-batch-notifications"
# Bind-mounted volumes (Docker Desktop on Windows) can show a committed Silver
# batch a few seconds after its Kafka notification; wait briefly before treating
# the notification as failed and sending it to the DLQ.
SILVER_COMMIT_WAIT_SECONDS = float(os.getenv("SILVER_COMMIT_WAIT_SECONDS", "30"))

DATASET_GOLD_BATCH_BASE = {
    "air_quality": 1_000_000_000,
    "openaq_measurements": 2_000_000_000,
    "weather": 3_000_000_000,
}

SILVER_SCHEMA = StructType(
    [
        StructField("record_id", StringType()),
        StructField("schema_version", StringType()),
        StructField("source", StringType()),
        StructField("country_code", StringType()),
        StructField("governorate", StringType()),
        StructField("governorate_ar", StringType()),
        StructField("latitude", DoubleType()),
        StructField("longitude", DoubleType()),
        StructField("timestamp", StringType()),
        StructField("event_time", TimestampType()),
        StructField("data", MapType(StringType(), StringType())),
        StructField("metadata", MapType(StringType(), StringType())),
        StructField("topic", StringType()),
        StructField("partition", IntegerType()),
        StructField("offset", LongType()),
        StructField("kafka_key", StringType()),
        StructField("kafka_timestamp", TimestampType()),
        StructField("ingestion_timestamp", TimestampType()),
        StructField("ingestion_date", DateType()),
        # New Silver batches are stored under batch_id=... Hive partitions.
        # Historical Silver files without this partition are read with null.
        StructField("batch_id", StringType()),
        # Additive nullable lineage fields. Historical Silver files and older
        # Parquet batches remain readable with null provenance.
        StructField("source_batch_ref", StringType()),
        StructField("extraction_run_ref", StringType()),
        StructField("source_envelope_version", StringType()),
        StructField("source_dataset", StringType()),
        StructField("source_type", StringType()),
        StructField("source_endpoint", StringType()),
        StructField("retrieved_at_utc", TimestampType()),
        StructField("response_content_sha256", StringType()),
        StructField("retrieval_mode", StringType()),
        StructField("source_envelope_json", StringType()),
    ]
)

NOTIFICATION_SCHEMA = StructType(
    [
        StructField("dataset", StringType(), nullable=False),
        StructField("silver_batch_id", LongType(), nullable=False),
        StructField("row_count", LongType(), nullable=False),
        StructField("silver_path", StringType(), nullable=False),
    ]
)


def create_spark_session():
    return (
        SparkSession.builder.appName("EgyptAirQuality-Gold-Aggregation")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.adaptive.enabled", "false")
        .getOrCreate()
    )


def aggregate_silver(silver):
    openaq = silver.filter(col("source") == "openaq").select(
        "source",
        "governorate",
        "latitude",
        "longitude",
        "event_time",
        col("data").getItem("pollutant").alias("metric"),
        col("data").getItem("value").cast("double").alias("value"),
        col("data").getItem("unit").alias("unit"),
    )

    meteo = (
        silver.filter(
            col("source").isin("open_meteo_air_quality", "open_meteo_weather")
        )
        .withColumn("_entry", explode(map_entries(col("data"))))
        # AQI-enriched backfill records carry a version marker. Their original
        # pollutant values already exist in prior Silver batches, so only emit
        # the seven AQI indices from these records to avoid double-counting
        # existing concentration metrics in Gold.
        .filter(
            (col("source") != "open_meteo_air_quality")
            | (
                coalesce(
                    col("metadata").getItem("aqi_payload_version"),
                    lit(""),
                )
                != "1"
            )
            | col("_entry.key").startswith("us_aqi")
        )
        .select(
            "source",
            "governorate",
            "latitude",
            "longitude",
            "event_time",
            when(col("_entry.key") == "us_aqi", lit("AQI"))
            .when(col("_entry.key") == "us_aqi_pm2_5", lit("AQI_PM25"))
            .when(col("_entry.key") == "us_aqi_pm10", lit("AQI_PM10"))
            .when(col("_entry.key") == "us_aqi_nitrogen_dioxide", lit("AQI_NO2"))
            .when(col("_entry.key") == "us_aqi_carbon_monoxide", lit("AQI_CO"))
            .when(col("_entry.key") == "us_aqi_ozone", lit("AQI_O3"))
            .when(col("_entry.key") == "us_aqi_sulphur_dioxide", lit("AQI_SO2"))
            .otherwise(col("_entry.key"))
            .alias("metric"),
            col("_entry.value").cast("double").alias("value"),
            when(col("_entry.key").startswith("us_aqi"), lit("AQI"))
            .otherwise(lit(None).cast("string"))
            .alias("unit"),
        )
    )

    measurements = openaq.unionByName(meteo).filter(
        col("metric").isNotNull()
        & col("value").between(-FINITE_DOUBLE_MAX, FINITE_DOUBLE_MAX)
        & col("event_time").isNotNull()
    )

    hourly = (
        measurements.groupBy(
            window(col("event_time"), "1 hour").alias("_window"),
            "source",
            "governorate",
            "metric",
            "unit",
        )
        .agg(
            avg("value").alias("average_value"),
            spark_min("value").alias("minimum_value"),
            spark_max("value").alias("maximum_value"),
            count("*").alias("measurement_count"),
            avg("latitude").alias("latitude"),
            avg("longitude").alias("longitude"),
            # Coordinate averages ignore nulls; persist their own denominators
            # so PostgreSQL can merge partial batches without biased weights.
            count(col("latitude")).alias("latitude_count"),
            count(col("longitude")).alias("longitude_count"),
            countDistinct(
                when(
                    col("latitude").isNotNull() & col("longitude").isNotNull(),
                    struct(col("latitude"), col("longitude")),
                )
            ).alias("location_count"),
        )
        .select(
            col("_window.start").alias("window_start"),
            col("_window.end").alias("window_end"),
            to_date(col("_window.start")).alias("window_date"),
            "source",
            "governorate",
            "metric",
            "unit",
            "average_value",
            "minimum_value",
            "maximum_value",
            "measurement_count",
            "latitude",
            "longitude",
            "latitude_count",
            "longitude_count",
            "location_count",
        )
    )
    return hourly


def wait_for_success_marker(batch_path, timeout=None, interval=2.0, spark=None):
    """Return True once the _SUCCESS marker is visible on the configured filesystem."""
    if timeout is None:
        timeout = SILVER_COMMIT_WAIT_SECONDS
    marker = join_path(batch_path, "_SUCCESS")
    deadline = time.monotonic() + timeout
    while True:
        if exists(spark, marker):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)


def build_source_lineage_manifest(
    silver_batch,
    *,
    dataset,
    silver_batch_id,
    gold_batch_id,
    total_rows,
):
    """Summarize Silver source provenance without changing Gold fact grain."""
    required = [
        "source",
        "source_batch_ref",
        "extraction_run_ref",
        "source_envelope_version",
        "source_dataset",
        "source_type",
        "source_endpoint",
        "retrieved_at_utc",
        "response_content_sha256",
        "retrieval_mode",
    ]
    complete_condition = (
        col("source_batch_ref").isNotNull()
        & col("extraction_run_ref").isNotNull()
        & col("source_envelope_version").isNotNull()
        & col("source_dataset").isNotNull()
        & col("source_type").isNotNull()
        & col("source_endpoint").isNotNull()
        & col("retrieved_at_utc").isNotNull()
        & col("response_content_sha256").isNotNull()
        & col("retrieval_mode").isNotNull()
    )
    complete_rows = silver_batch.filter(complete_condition).count()
    distinct_rows = (
        silver_batch.filter(complete_condition)
        .select(*required)
        .distinct()
        .collect()
    )
    entries = []
    for row in distinct_rows:
        item = row.asDict(recursive=True)
        retrieved_at = item.get("retrieved_at_utc")
        if retrieved_at is not None:
            item["retrieved_at_utc"] = (
                retrieved_at.astimezone(timezone.utc).isoformat()
                if retrieved_at.tzinfo is not None
                else retrieved_at.replace(tzinfo=timezone.utc).isoformat()
            )
        entries.append(item)
    entries.sort(
        key=lambda item: (
            item.get("source") or "",
            item.get("source_batch_ref") or "",
            item.get("response_content_sha256") or "",
            item.get("source_endpoint") or "",
        )
    )
    return {
        "manifest_version": "1.0",
        "manifest_type": "silver_to_gold_source_lineage",
        "dataset": dataset,
        "silver_batch_id": int(silver_batch_id),
        "gold_batch_id": int(gold_batch_id),
        "total_silver_rows": int(total_rows),
        "rows_with_complete_source_lineage": int(complete_rows),
        "rows_missing_source_lineage": int(total_rows - complete_rows),
        "distinct_source_lineage_entries": len(entries),
        "source_lineage": entries,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def process_notification(event, stream_batch_id, spark):
    try:
        dataset = event["dataset"]
        silver_batch_id = int(event["silver_batch_id"])
        row_count = int(event["row_count"])
        notified_path = event["silver_path"]
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise PermanentNotificationError(
            f"Malformed Silver notification: {exc}"
        ) from exc

    if dataset not in DATASET_GOLD_BATCH_BASE:
        raise PermanentNotificationError(
            f"Unknown Silver notification dataset: {dataset!r}"
        )
    if silver_batch_id < 0 or silver_batch_id >= 1_000_000_000:
        raise PermanentNotificationError(f"Invalid Silver batch id: {silver_batch_id}")
    if row_count <= 0:
        raise PermanentNotificationError(
            "Silver notification must describe a non-empty batch"
        )

    silver_batch_path = join_path(
        SILVER_BASE_PATH, dataset, f"batch_id={silver_batch_id:020d}"
    )
    if notified_path != silver_batch_path:
        raise PermanentNotificationError(
            "Silver notification path does not match its dataset/batch identity"
        )
    if not wait_for_success_marker(silver_batch_path, spark=spark):
        raise RuntimeError(
            "Silver notification arrived before its committed Parquet batch "
            f"was visible: {silver_batch_path}"
        )

    silver_batch = spark.read.schema(SILVER_SCHEMA).parquet(silver_batch_path)
    actual_silver_rows = silver_batch.count()
    if actual_silver_rows != row_count:
        raise PermanentNotificationError(
            "Silver notification row-count mismatch: "
            f"dataset={dataset}, batch={silver_batch_id}, "
            f"notified={row_count}, actual={actual_silver_rows}"
        )
    batch_aggregates = aggregate_silver(silver_batch.dropDuplicates(["record_id"]))
    if batch_aggregates.isEmpty():
        logger.info(
            "Skipped Silver batch without aggregatable measurements | dataset=%s | batch=%s",
            dataset,
            silver_batch_id,
        )
        return

    # Stable IDs encode the Silver dataset and batch. Duplicate Kafka
    # notifications therefore overwrite the same Gold contribution.
    gold_batch_id = DATASET_GOLD_BATCH_BASE[dataset] + silver_batch_id
    gold_batch_path = join_path(GOLD_PATH, f"batch_id={gold_batch_id:020d}")

    # Publish provenance before the Gold _SUCCESS marker becomes visible.
    # Keep it in a hidden sibling directory so Spark/PyArrow fact discovery
    # cannot mistake the JSON sidecar for a Parquet dataset member.
    lineage_manifest = build_source_lineage_manifest(
        silver_batch,
        dataset=dataset,
        silver_batch_id=silver_batch_id,
        gold_batch_id=gold_batch_id,
        total_rows=actual_silver_rows,
    )
    lineage_manifest_path = join_path(
        GOLD_PATH,
        "_source_lineage",
        f"{dataset}_batch_id={gold_batch_id:020d}.json",
    )
    write_json_atomic(spark, lineage_manifest_path, lineage_manifest)
    logger.info(
        "Published Gold source-lineage manifest | dataset=%s | silver_batch=%s "
        "| complete_rows=%s | missing_rows=%s | distinct_sources=%s | path=%s",
        dataset,
        silver_batch_id,
        lineage_manifest["rows_with_complete_source_lineage"],
        lineage_manifest["rows_missing_source_lineage"],
        lineage_manifest["distinct_source_lineage_entries"],
        lineage_manifest_path,
    )

    # The fact batch is written only after its lineage manifest is durable.
    (batch_aggregates.write.mode("overwrite").parquet(gold_batch_path))

    logger.info(
        "Wrote notification-driven Gold batch | dataset=%s | silver_batch=%s "
        "| gold_batch=%s | source_rows=%s | path=%s",
        dataset,
        silver_batch_id,
        gold_batch_id,
        row_count,
        gold_batch_path,
    )


def write_gold_dead_letter(event, stream_batch_id, error, spark=None):
    event_data = (
        event.asDict(recursive=True) if hasattr(event, "asDict") else dict(event)
    )
    dataset = str(event_data.get("dataset") or "unknown")
    silver_batch_id = str(event_data.get("silver_batch_id") or "unknown")
    safe_dataset = (
        "".join(char for char in dataset if char.isalnum() or char in "_-")[:80]
        or "unknown"
    )
    safe_batch_id = (
        "".join(char for char in silver_batch_id if char.isalnum() or char in "_-")[:80]
        or "unknown"
    )
    ensure_directory(spark, GOLD_DLQ_PATH)
    filename = f"{int(stream_batch_id):020d}_{safe_dataset}_{safe_batch_id}.json"
    destination = join_path(GOLD_DLQ_PATH, filename)
    payload = {
        "stream_batch_id": int(stream_batch_id),
        "notification": event_data,
        "error_type": type(error).__name__,
        "error_message": str(error)[:2000],
        "failed_at_utc": datetime.now(timezone.utc).isoformat(),
        "replay_hint": "Fix the underlying Silver batch, then republish the notification to silver-batch-notifications.",
    }
    write_json_atomic(spark, destination, payload)
    logger.error(
        "Moved invalid Silver notification to durable Gold DLQ | dataset=%s | batch=%s | path=%s | error=%s",
        dataset,
        silver_batch_id,
        destination,
        error,
    )


def process_notifications(batch, stream_batch_id, spark):
    if batch.isEmpty():
        return

    events = (
        batch.select("dataset", "silver_batch_id", "row_count", "silver_path")
        .dropDuplicates(["dataset", "silver_batch_id"])
        .collect()
    )
    for event in events:
        try:
            process_notification(event, stream_batch_id, spark)
        except PermanentNotificationError as error:
            # Only deterministic payload/contract failures are dead-lettered.
            # Storage, Spark, and other operational errors must fail foreachBatch
            # so Kafka offsets are not committed before the Gold write succeeds.
            write_gold_dead_letter(event, stream_batch_id, error, spark)
        except Exception:
            logger.exception(
                "Transient or unexpected Gold notification failure; "
                "propagating to preserve Kafka retry semantics | dataset=%s | batch=%s",
                event["dataset"],
                event["silver_batch_id"],
            )
            raise


def main():
    spark = create_spark_session()
    spark.sparkContext.setLogLevel("WARN")
    ensure_directory(spark, GOLD_PATH)

    try:
        # Kafka carries compact Silver batch notifications. Gold reads only
        # newly committed batch paths instead of recursively listing every
        # historical Parquet file on each trigger.
        kafka_stream = (
            with_kafka_security_options(spark.readStream.format("kafka"))
            .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS)
            .option("subscribe", SILVER_NOTIFICATION_TOPIC)
            .option("startingOffsets", "earliest")
            .option("failOnDataLoss", "true")
            .load()
        )
        notifications = kafka_stream.select(
            from_json(
                col("value").cast("string"),
                NOTIFICATION_SCHEMA,
            ).alias("notification")
        ).select("notification.*")

        query = (
            notifications.writeStream.outputMode("append")
            .foreachBatch(
                lambda batch, batch_id: process_notifications(
                    batch,
                    batch_id,
                    spark,
                )
            )
            .option("checkpointLocation", CHECKPOINT_PATH)
            .trigger(processingTime="1 minute")
            .start()
        )
        query.awaitTermination()
    except Exception:
        logger.exception("Gold aggregation failed.")
        raise
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
