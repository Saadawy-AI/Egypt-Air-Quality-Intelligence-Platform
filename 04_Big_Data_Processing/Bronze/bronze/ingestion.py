import logging
import os
import sys

from pyspark.sql import SparkSession
from pyspark.sql.functions import col, current_timestamp, to_date


logging.basicConfig(level=logging.INFO)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from spark.kafka_security import default_bootstrap_servers, with_kafka_security_options  # noqa: E402
from spark.lake_paths import checkpoint_path, lake_path, validate_bronze_stream_targets  # noqa: E402
from spark.storage import join_path  # noqa: E402

logger = logging.getLogger("BronzeIngestion")


KAFKA_BOOTSTRAP_SERVERS = default_bootstrap_servers()

BRONZE_BASE_PATH = lake_path("bronze")

CHECKPOINT_BASE_PATH = checkpoint_path("bronze")

MAX_OFFSETS_PER_TRIGGER = int(os.getenv("MAX_OFFSETS_PER_TRIGGER", "500"))

if MAX_OFFSETS_PER_TRIGGER <= 0:
    raise ValueError("MAX_OFFSETS_PER_TRIGGER must be greater than zero")


TOPICS = {
    "air-quality": "air_quality",
    "openaq-measurements": "openaq_measurements",
    "weather": "weather",
}


def create_spark_session():
    builder = (
        SparkSession.builder.appName("EgyptAirQuality-Bronze-Ingestion")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.adaptive.enabled", "false")
    )

    if os.getenv("BRONZE_STORAGE_MODE", "local").strip().lower() == "azure":
        account = os.getenv("ADLS_ACCOUNT_NAME", "").strip()
        if not account:
            raise ValueError(
                "ADLS_ACCOUNT_NAME is required when BRONZE_STORAGE_MODE=azure"
            )
        auth_mode = os.getenv("ADLS_AUTH_MODE", "unity_catalog").strip().lower()
        if auth_mode != "unity_catalog":
            raise ValueError(
                "Azure Bronze must use Unity Catalog external locations; "
                "direct Hadoop MSI configuration is not supported by this job."
            )
        # The UC-enabled job cluster resolves ABFSS access through the registered
        # external locations and their Access Connector-backed storage credential.
        logger.info(
            "Azure ADLS authentication delegated to Unity Catalog external locations"
        )

    return builder.getOrCreate()


def create_stream(spark, topic, dataset_name):

    logger.info("Starting Bronze stream | topic=%s | dataset=%s", topic, dataset_name)

    kafka_stream = (
        with_kafka_security_options(spark.readStream.format("kafka"))
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS)
        .option("subscribe", topic)
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "true")
        .option("maxOffsetsPerTrigger", MAX_OFFSETS_PER_TRIGGER)
        .load()
    )

    bronze_records = (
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

    # Bronze has one executor core. Coalesce each micro-batch to one writer
    # partition to reduce small Parquet files without changing Kafka offsets.
    bronze_records = bronze_records.coalesce(1)

    output_path = join_path(BRONZE_BASE_PATH, dataset_name)

    stream_checkpoint_path = join_path(CHECKPOINT_BASE_PATH, dataset_name)

    query = (
        bronze_records.writeStream.format("parquet")
        .outputMode("append")
        .option("path", output_path)
        .option("checkpointLocation", stream_checkpoint_path)
        .partitionBy("ingestion_date")
        .trigger(processingTime="30 seconds")
        .start()
    )

    logger.info("Bronze stream started | topic=%s | output=%s", topic, output_path)

    return query


def main():

    storage_mode = os.getenv("BRONZE_STORAGE_MODE", "local")
    validate_bronze_stream_targets(
        BRONZE_BASE_PATH,
        CHECKPOINT_BASE_PATH,
        storage_mode=storage_mode,
        expected_storage_account=os.getenv("ADLS_ACCOUNT_NAME")
        if str(storage_mode).lower() == "azure"
        else None,
    )
    logger.info(
        "Bronze destination validated | mode=%s | data=%s | checkpoints=%s",
        storage_mode,
        BRONZE_BASE_PATH,
        CHECKPOINT_BASE_PATH,
    )

    spark = create_spark_session()

    spark.sparkContext.setLogLevel("WARN")

    queries = []

    try:
        logger.info("=" * 60)
        logger.info("EGYPT AIR QUALITY - BRONZE INGESTION")
        logger.info("=" * 60)

        for topic, dataset_name in TOPICS.items():
            query = create_stream(spark, topic, dataset_name)

            queries.append(query)

        logger.info("All %s Bronze streams started successfully.", len(queries))

        spark.streams.awaitAnyTermination()

    except KeyboardInterrupt:
        logger.info("Bronze ingestion interrupted.")

    except Exception:
        logger.exception("Bronze ingestion failed.")
        raise

    finally:
        logger.info("Stopping Bronze streams...")

        for query in queries:
            if query.isActive:
                query.stop()

        spark.stop()


if __name__ == "__main__":
    main()
