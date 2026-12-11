import hashlib
import json
import logging
import math
import os
import sys
import unicodedata
from datetime import datetime, timezone

from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    coalesce,
    col,
    count,
    countDistinct,
    concat_ws,
    expr,
    from_json,
    lit,
    sha2,
    to_timestamp,
    to_utc_timestamp,
    to_json,
    struct,
    when,
)
from pyspark.sql.functions import udf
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
# In Databricks Workspace this file is stored at
# /Workspace/Shared/eaqi/spark/silver/ingestion.py. Importing spark.* requires
# the parent of the spark namespace package (/Workspace/Shared/eaqi) on sys.path;
# /Workspace/Shared/eaqi/spark alone only exposes top-level silver/storage.
_module_dir = os.path.dirname(os.path.abspath(__file__))
_package_root = os.path.dirname(_module_dir)
if os.path.basename(_package_root).lower() == "spark":
    _shared_root = os.path.dirname(_package_root)
    if _shared_root not in sys.path:
        sys.path.insert(0, _shared_root)
if _package_root not in sys.path:
    sys.path.insert(0, _package_root)
from spark.kafka_security import default_bootstrap_servers, with_kafka_security_options  # noqa: E402
from spark.lake_paths import checkpoint_path, lake_path  # noqa: E402
from spark.storage import ensure_directory, join_path  # noqa: E402

logger = logging.getLogger("SilverIngestion")
BATCH_SUMMARIES = []


@udf(StringType())
def canonical_measurement_identity(source, sensor_id, metric, event_time):
    if source != "openaq" or sensor_id is None or metric is None or event_time is None:
        return None
    text = str(event_time).strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    utc_instant = parsed.astimezone(timezone.utc).isoformat()
    payload = {
        "source": "openaq",
        "sensor_id": str(sensor_id).strip(),
        "metric": str(metric).strip().lower(),
        "event_time": utc_instant,
    }
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return "m1-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@udf(StringType())
def canonical_content_fingerprint(
    value,
    unit,
    location_id,
    latitude,
    longitude,
    parameter_id,
    interval,
    period_end,
    coverage_percent,
    has_flags,
):
    try:
        number = float(value)
        lat = None if latitude is None else float(latitude)
        lon = None if longitude is None else float(longitude)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or not all(
        math.isfinite(item) for item in (lat, lon) if item is not None
    ):
        return None
    if coverage_percent is None:
        coverage = None
    else:
        try:
            parsed_coverage = float(coverage_percent)
            coverage = (
                parsed_coverage
                if math.isfinite(parsed_coverage)
                else str(coverage_percent).strip()
            )
        except (TypeError, ValueError):
            coverage = str(coverage_percent).strip()
    normalized_period_end = None
    if period_end is not None and str(period_end).strip():
        try:
            parsed_end = datetime.fromisoformat(
                str(period_end).strip().replace("Z", "+00:00")
            )
            if parsed_end.tzinfo is None:
                parsed_end = parsed_end.replace(tzinfo=timezone.utc)
            normalized_period_end = parsed_end.astimezone(timezone.utc).isoformat()
        except ValueError:
            # Preserve malformed provider metadata as raw text; validation and
            # quarantine remain responsible for the event-time contract.
            normalized_period_end = str(period_end).strip()
    payload = {
        "value": number + 0.0,
        "unit": unicodedata.normalize("NFC", str(unit).strip())
        if unit is not None
        else None,
        "location_id": None if location_id is None else str(location_id),
        "latitude": lat,
        "longitude": lon,
        "parameter_id": None if parameter_id is None else str(parameter_id),
        "interval": None if interval is None else str(interval).strip().lower(),
        "period_end_utc": normalized_period_end,
        "coverage_percent": coverage,
        "has_flags": None if has_flags is None else str(has_flags).strip().lower(),
    }
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return "c2-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# Spark orders NaN above every number and treats +Infinity as >= 0, so a bare
# ``value >= 0`` accepts both. Measurements must be finite doubles.
FINITE_DOUBLE_MAX = sys.float_info.max

BRONZE_BASE_PATH = lake_path("bronze")
SILVER_BASE_PATH = lake_path("silver")
QUARANTINE_BASE_PATH = lake_path("quarantine")
CHECKPOINT_BASE_PATH = checkpoint_path("silver")

DATASETS = {
    "air-quality": "air_quality",
    "openaq-measurements": "openaq_measurements",
    "weather": "weather",
}

KAFKA_BOOTSTRAP_SERVERS = default_bootstrap_servers()
SILVER_NOTIFICATION_TOPIC = "silver-batch-notifications"
SILVER_TRIGGER_MODE = (
    os.getenv("SILVER_TRIGGER_MODE", "processing_time").strip().lower()
)
SILVER_PUBLISH_NOTIFICATIONS = os.getenv(
    "SILVER_PUBLISH_NOTIFICATIONS", "true"
).strip().lower() in {"1", "true", "yes", "on"}
WATERMARK_DELAY = os.getenv("SILVER_WATERMARK_DELAY", "48 hours")

BRONZE_SCHEMA = StructType(
    [
        StructField("kafka_key", StringType()),
        StructField("raw_value", StringType()),
        StructField("topic", StringType()),
        StructField("partition", IntegerType()),
        StructField("offset", LongType()),
        StructField("kafka_timestamp", TimestampType()),
        StructField("ingestion_timestamp", TimestampType()),
        StructField("ingestion_date", DateType()),
    ]
)

RECORD_SCHEMA = StructType(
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

SOURCE_ENVELOPE_SCHEMA = StructType(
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


def create_spark_session():
    return (
        SparkSession.builder.appName("EgyptAirQuality-Silver-Ingestion")
        .config("spark.sql.session.timeZone", "UTC")
        # Stateful deduplication uses the existing checkpoint's 200 partitions.
        # AQE is not supported by streaming queries, so disable it explicitly.
        .config("spark.sql.adaptive.enabled", "false")
        .getOrCreate()
    )


def parse_bronze_records(bronze_stream):
    parsed = bronze_stream.withColumn(
        "_record", from_json(col("raw_value"), RECORD_SCHEMA)
    ).select("*", "_record.*")

    parsed_timestamp = to_timestamp(col("timestamp"))
    has_timezone = col("timestamp").rlike(r"(Z|[+-]\d{2}:\d{2})$")
    event_time = when(
        has_timezone,
        parsed_timestamp,
    ).otherwise(to_utc_timestamp(parsed_timestamp, "Africa/Cairo"))

    parsed = parsed.withColumn("event_time", event_time)

    envelope_json = col("metadata").getItem("source_envelope_json")
    envelope_json_present = envelope_json.isNotNull() & (envelope_json != "")
    envelope_metadata_present = (
        col("metadata").getItem("source_batch_ref").isNotNull()
        | col("metadata").getItem("source_envelope_version").isNotNull()
        | col("metadata").getItem("extraction_run_ref").isNotNull()
    )
    envelope_present = envelope_json_present | coalesce(
        envelope_metadata_present, lit(False)
    )
    parsed = parsed.withColumn(
        "_source_envelope",
        from_json(envelope_json, SOURCE_ENVELOPE_SCHEMA),
    )
    envelope = col("_source_envelope")
    expected_dataset = (
        when(col("source") == "openaq", lit("openaq_measurements"))
        .when(col("source") == "open_meteo_air_quality", lit("air_quality"))
        .when(col("source") == "open_meteo_weather", lit("weather"))
    )
    expected_source_type = when(
        col("source") == "openaq", lit("ground_observation")
    ).otherwise(lit("model_output"))
    envelope_retrieved_at = to_timestamp(envelope.getField("retrieved_at_utc"))
    envelope_valid = (
        envelope.isNotNull()
        & (envelope.getField("envelope_version") == "1.0")
        & (envelope.getField("source_code") == col("source"))
        & (envelope.getField("dataset") == expected_dataset)
        & envelope.getField("source_batch_ref").rlike(r"^sbr1-[0-9a-f]{32}$")
        & envelope.getField("extraction_run_ref").isNotNull()
        & (envelope.getField("extraction_run_ref") != "")
        & envelope_retrieved_at.isNotNull()
        & envelope.getField("retrieved_at_utc").rlike(r"(Z|[+-]\d{2}:\d{2})$")
        & envelope.getField("retrieval_mode").isin(
            "latest", "historical", "realtime", "backfill", "forecast"
        )
        & envelope.getField("endpoint").isNotNull()
        & (envelope.getField("endpoint") != "")
        & envelope.getField("response_content_sha256").rlike(r"^[0-9a-f]{64}$")
        & (envelope.getField("source_type") == expected_source_type)
        & (
            col("metadata").getItem("source_batch_ref")
            == envelope.getField("source_batch_ref")
        )
        & (
            col("metadata").getItem("extraction_run_ref")
            == envelope.getField("extraction_run_ref")
        )
        & (
            col("metadata").getItem("source_envelope_version")
            == envelope.getField("envelope_version")
        )
        & (
            col("metadata").getItem("retrieved_at_utc")
            == envelope.getField("retrieved_at_utc")
        )
        & (
            col("metadata").getItem("response_content_sha256")
            == envelope.getField("response_content_sha256")
        )
        & (
            col("metadata").getItem("retrieval_mode")
            == envelope.getField("retrieval_mode")
        )
    )
    parsed = (
        parsed.withColumn("_source_envelope_present", envelope_present)
        .withColumn(
            "_source_envelope_valid",
            when(envelope_present, envelope_valid).otherwise(lit(True)),
        )
        .withColumn("source_batch_ref", envelope.getField("source_batch_ref"))
        .withColumn("extraction_run_ref", envelope.getField("extraction_run_ref"))
        .withColumn("source_envelope_version", envelope.getField("envelope_version"))
        .withColumn("source_dataset", envelope.getField("dataset"))
        .withColumn("source_type", envelope.getField("source_type"))
        .withColumn("source_endpoint", envelope.getField("endpoint"))
        .withColumn("retrieved_at_utc", envelope_retrieved_at)
        .withColumn(
            "response_content_sha256", envelope.getField("response_content_sha256")
        )
        .withColumn("retrieval_mode", envelope.getField("retrieval_mode"))
        .withColumn("source_envelope_json", envelope_json)
    )

    openaq_numeric_value = expr("try_cast(data['value'] AS DOUBLE)")
    openaq_valid = (
        (col("source") == "openaq")
        & col("metadata").getItem("sensor_id").isNotNull()
        & col("data").getItem("pollutant").isNotNull()
        & (col("data").getItem("pollutant") != "")
        & col("data").getItem("unit").isNotNull()
        & (col("data").getItem("unit") != "")
        & openaq_numeric_value.isNotNull()
        & openaq_numeric_value.between(0.0, FINITE_DOUBLE_MAX)
    )

    meteo_values_valid = expr(
        """
        forall(
            map_values(data),
            value -> try_cast(value AS DOUBLE) IS NOT NULL
                AND NOT isnan(try_cast(value AS DOUBLE))
                AND try_cast(value AS DOUBLE)
                    BETWEEN -1.7976931348623157E308 AND 1.7976931348623157E308
        )
        """
    )
    meteo_pollutants_nonnegative = expr(
        """
        forall(
            map_entries(data),
            entry -> entry.key NOT IN (
                'pm2_5', 'pm10', 'ozone', 'nitrogen_dioxide',
                'sulphur_dioxide', 'carbon_monoxide', 'dust'
            )
            OR try_cast(entry.value AS DOUBLE) >= 0
        )
        """
    )
    meteo_valid = (
        col("source").isin("open_meteo_air_quality", "open_meteo_weather")
        & meteo_values_valid
        & meteo_pollutants_nonnegative
    )

    source_matches_topic = (
        ((col("topic") == "air-quality") & (col("source") == "open_meteo_air_quality"))
        | ((col("topic") == "weather") & (col("source") == "open_meteo_weather"))
        | ((col("topic") == "openaq-measurements") & (col("source") == "openaq"))
    )

    record_valid = (
        (col("schema_version") == "1.0")
        & (col("country_code") == "EG")
        & source_matches_topic
        & col("latitude").between(21.5, 32.2)
        & col("longitude").between(24.5, 37.0)
        & col("event_time").isNotNull()
        & (col("data").isNotNull())
        & (expr("size(data)") > 0)
        & (openaq_valid | meteo_valid)
        & col("_source_envelope_valid")
    )

    parsed = parsed.withColumn("_is_valid", coalesce(record_valid, lit(False)))

    openaq_record_id = canonical_measurement_identity(
        col("source"),
        col("metadata").getItem("sensor_id"),
        col("data").getItem("pollutant"),
        col("event_time"),
    )
    openaq_content_fingerprint = canonical_content_fingerprint(
        col("data").getItem("value"),
        col("data").getItem("unit"),
        col("metadata").getItem("location_id"),
        col("latitude"),
        col("longitude"),
        col("metadata").getItem("sensor_parameter_id"),
        col("metadata").getItem("interval"),
        col("metadata").getItem("datetime_to"),
        col("metadata").getItem("coverage_percent"),
        col("metadata").getItem("has_flags"),
    )
    # Provisional payload-variant fingerprint for conflict detection only.
    # It is intentionally not approved as a cross-batch source fingerprint:
    # the provider's complete model/vintage semantics are not yet available.
    meteo_payload_fingerprint = sha2(
        to_json(
            struct(
                expr("array_sort(map_entries(data))").alias("values"),
                col("metadata").getItem("hourly_units_json").alias("units"),
                col("metadata").getItem("requested_domain").alias("requested_domain"),
                col("metadata").getItem("provider_model").alias("provider_model"),
                col("metadata")
                .getItem("provider_model_metadata_status")
                .alias("provider_model_metadata_status"),
                col("metadata")
                .getItem("provider_model_metadata_binding_status")
                .alias("provider_model_metadata_binding_status"),
                col("metadata")
                .getItem("provider_run_initialisation_utc")
                .alias("provider_run_initialisation_utc"),
                col("metadata")
                .getItem("provider_run_available_at_utc")
                .alias("provider_run_available_at_utc"),
                col("metadata")
                .getItem("native_model_interval_seconds")
                .alias("native_model_interval_seconds"),
                col("metadata")
                .getItem("provider_update_interval_seconds")
                .alias("provider_update_interval_seconds"),
                col("metadata")
                .getItem("provider_data_end_time_utc")
                .alias("provider_data_end_time_utc"),
                col("metadata")
                .getItem("requested_latitude")
                .alias("requested_latitude"),
                col("metadata")
                .getItem("requested_longitude")
                .alias("requested_longitude"),
                col("metadata")
                .getItem("returned_grid_latitude")
                .alias("returned_grid_latitude"),
                col("metadata")
                .getItem("returned_grid_longitude")
                .alias("returned_grid_longitude"),
                col("metadata")
                .getItem("returned_grid_elevation_m")
                .alias("returned_grid_elevation_m"),
                col("metadata")
                .getItem("returned_time_step_seconds")
                .alias("returned_time_step_seconds"),
                col("metadata")
                .getItem("returned_time_step_intervals_seconds_json")
                .alias("returned_time_step_intervals_seconds_json"),
                col("metadata")
                .getItem("returned_hourly_fields_json")
                .alias("returned_hourly_fields_json"),
                col("metadata")
                .getItem("requested_forecast_days")
                .alias("requested_forecast_days"),
                col("metadata")
                .getItem("provider_utc_offset_seconds")
                .alias("provider_utc_offset_seconds"),
                col("metadata").getItem("provider_timezone").alias("provider_timezone"),
                col("metadata")
                .getItem("provider_timezone_abbreviation")
                .alias("provider_timezone_abbreviation"),
                col("metadata")
                .getItem("interpolation_semantics")
                .alias("interpolation_semantics"),
            )
        ),
        256,
    )
    meteo_record_id = when(
        col("metadata").getItem("aqi_payload_version") == "1",
        concat_ws(
            ":",
            col("source"),
            col("governorate"),
            col("timestamp"),
            lit("aqi_v1"),
        ),
    ).otherwise(
        concat_ws(
            ":",
            col("source"),
            col("governorate"),
            col("timestamp"),
        )
    )
    # Direct (non-Kafka) rows have no offset. Hash the raw payload so distinct
    # rejects are not collapsed into one ID and dropped by deduplication.
    offset_record_id = when(
        col("offset").isNull(),
        concat_ws(":", lit("invalid"), col("topic"), sha2(col("raw_value"), 256)),
    ).otherwise(
        concat_ws(
            ":",
            lit("invalid"),
            col("topic"),
            col("partition").cast("string"),
            col("offset").cast("string"),
        )
    )

    parsed = parsed.withColumn(
        "content_fingerprint",
        when(col("source") == "openaq", openaq_content_fingerprint).otherwise(
            when(
                col("source").isin("open_meteo_air_quality", "open_meteo_weather"),
                concat_ws("-", lit("p2"), meteo_payload_fingerprint),
            ).otherwise(lit(None).cast("string"))
        ),
    )
    parsed = quarantine_missing_content_fingerprints(parsed)

    return parsed.withColumn(
        "record_id",
        when(~col("_is_valid"), offset_record_id)
        .when(col("source") == "openaq", openaq_record_id)
        .otherwise(meteo_record_id),
    ).withColumn(
        "dedupe_time",
        # Forecast event_time can be several days ahead of ingestion time.
        # Use arrival time for the streaming watermark so future forecasts do
        # not advance it and cause current/history observations to be dropped.
        coalesce(
            col("ingestion_timestamp"),
            col("kafka_timestamp"),
            col("event_time"),
        ),
    )


def prepare_payload_aware_dedupe(records):
    """Use the existing single-string state key while preserving logical IDs.

    Keeping the state key column name/type stable minimizes checkpoint schema
    incompatibility. The logical record ID is restored immediately after the
    watermark dedupe operator and before foreachBatch.
    """
    return records.withColumn("_logical_record_id", col("record_id")).withColumn(
        "record_id",
        concat_ws(
            ":",
            col("record_id"),
            col("content_fingerprint"),
            coalesce(col("source_batch_ref"), lit("legacy")),
        ),
    )


def restore_logical_record_id(records):
    """Restore the business identity after stateful payload-aware dedupe."""
    return records.withColumn("record_id", col("_logical_record_id")).drop(
        "_logical_record_id"
    )


def quarantine_missing_content_fingerprints(records):
    """Prevent valid source rows without a fingerprint from entering stateful dedupe.

    Spark's concat_ws skips null values. Without this guard, a null fingerprint
    collapses the payload-aware state key back to the logical record ID, which
    can silently discard a later variant before conflict handling sees it.
    """
    missing = col("_is_valid") & col("content_fingerprint").isNull()
    return records.withColumn(
        "_content_fingerprint_missing", coalesce(missing, lit(False))
    ).withColumn("_is_valid", col("_is_valid") & ~col("_content_fingerprint_missing"))


def validation_errors():
    return expr(
        """
        concat_ws(
            '; ',
            CASE WHEN _record IS NULL THEN 'invalid JSON record' END,
            CASE WHEN schema_version IS NULL OR schema_version <> '1.0'
                THEN 'unsupported schema version' END,
            CASE WHEN country_code IS NULL OR country_code <> 'EG'
                THEN 'country must be EG' END,
            CASE WHEN source IS NULL OR topic IS NULL OR NOT (
                (topic = 'air-quality' AND source = 'open_meteo_air_quality')
                OR (topic = 'weather' AND source = 'open_meteo_weather')
                OR (topic = 'openaq-measurements' AND source = 'openaq')
            ) THEN 'source does not match Kafka topic' END,
            CASE WHEN latitude IS NULL OR latitude < 21.5 OR latitude > 32.2
                THEN 'latitude outside Egypt bounds' END,
            CASE WHEN longitude IS NULL OR longitude < 24.5 OR longitude > 37.0
                THEN 'longitude outside Egypt bounds' END,
            CASE WHEN event_time IS NULL THEN 'invalid timestamp' END,
            CASE WHEN _source_envelope_present AND NOT _source_envelope_valid
                THEN 'invalid or inconsistent source envelope' END,
            CASE WHEN _content_fingerprint_missing
                THEN 'missing canonical payload fingerprint' END,
            CASE WHEN data IS NULL OR size(data) = 0 THEN 'empty measurement data' END,
            CASE WHEN source = 'openaq' AND (
                metadata['sensor_id'] IS NULL
                OR data['pollutant'] IS NULL OR trim(data['pollutant']) = ''
                OR data['unit'] IS NULL OR trim(data['unit']) = ''
                OR try_cast(data['value'] AS DOUBLE) IS NULL
                OR NOT (try_cast(data['value'] AS DOUBLE)
                    BETWEEN 0 AND 1.7976931348623157E308)
            ) THEN 'invalid OpenAQ measurement' END,
            CASE WHEN source <> 'openaq' AND NOT forall(
                map_values(data),
                value -> try_cast(value AS DOUBLE) IS NOT NULL
                    AND NOT isnan(try_cast(value AS DOUBLE))
                    AND try_cast(value AS DOUBLE)
                        BETWEEN -1.7976931348623157E308 AND 1.7976931348623157E308
            ) THEN 'non-numeric meteorological measurement' END,
            CASE WHEN source IN ('open_meteo_air_quality', 'open_meteo_weather')
                AND NOT forall(
                    map_entries(data),
                    entry -> entry.key NOT IN (
                        'pm2_5', 'pm10', 'ozone', 'nitrogen_dioxide',
                        'sulphur_dioxide', 'carbon_monoxide', 'dust'
                    )
                    OR try_cast(entry.value AS DOUBLE) >= 0
                ) THEN 'negative pollutant measurement' END
        )
        """
    )


def publish_batch_notification(
    spark, dataset_name, batch_id, row_count, silver_batch_path
):
    notification = spark.createDataFrame(
        [(dataset_name, int(batch_id), int(row_count), silver_batch_path)],
        ["dataset", "silver_batch_id", "row_count", "silver_path"],
    )
    payload = notification.select(
        concat_ws(
            ":",
            col("dataset"),
            col("silver_batch_id").cast("string"),
        ).alias("key"),
        to_json(struct("dataset", "silver_batch_id", "row_count", "silver_path")).alias(
            "value"
        ),
    )
    (
        with_kafka_security_options(payload.write.format("kafka"))
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS)
        .option("topic", SILVER_NOTIFICATION_TOPIC)
        .save()
    )
    logger.info(
        "Published Silver batch notification | dataset=%s | batch=%s | rows=%s",
        dataset_name,
        batch_id,
        row_count,
    )


def mark_same_batch_conflicts(batch):
    """Quarantine every variant of an identity changed within one micro-batch.

    Keep the conflict set distributed: collecting record IDs to the driver can
    exhaust driver memory on a large correction/replay batch.
    """
    conflict_rows = (
        batch.filter(col("_is_valid"))
        .groupBy("record_id")
        .agg(countDistinct("content_fingerprint").alias("_variant_count"))
        .filter(col("_variant_count") > 1)
        .select("record_id")
        .withColumn("_has_conflict", lit(True))
    )
    marked = (
        batch.join(conflict_rows, on="record_id", how="left")
        .withColumn(
            "_conflict_marker",
            coalesce(col("_has_conflict"), lit(False)),
        )
        .withColumn(
            "_is_valid",
            when(col("_conflict_marker"), lit(False)).otherwise(col("_is_valid")),
        )
        .drop("_has_conflict")
    )
    return marked


def write_batch(
    batch,
    batch_id,
    dataset_name,
    spark,
    silver_base_path,
    quarantine_base_path,
    publish_notifications,
):
    # Two output partitions avoid a single serialized Parquet writer while
    # keeping write concurrency bounded on the shared Spark worker.
    batch = batch.coalesce(2).cache()
    try:
        batch = mark_same_batch_conflicts(batch)

        # Materialize the cached micro-batch once and avoid writing empty
        # Silver/Quarantine datasets on every idle or fully-deduplicated trigger.
        counts = batch.agg(
            count(lit(1)).alias("total_count"),
            count(when(col("_is_valid"), lit(1))).alias("valid_count"),
            count(when(~col("_is_valid"), lit(1))).alias("rejected_count"),
        ).first()
        batch_summary = {
            "dataset": dataset_name,
            "batch_id": int(batch_id),
            "input_rows": int(counts["total_count"]),
            "valid_rows_before_dedup": int(counts["valid_count"]),
            "rejected_rows": int(counts["rejected_count"]),
            "persisted_valid_rows": 0,
            "persisted_rejected_rows": 0,
        }

        if counts["total_count"] == 0:
            BATCH_SUMMARIES.append(batch_summary)
            logger.info(
                "Skipped empty Silver batch | dataset=%s | batch=%s",
                dataset_name,
                batch_id,
            )
            return

        valid_records = (
            batch.filter(col("_is_valid"))
            .select(
                "record_id",
                "schema_version",
                "source",
                "country_code",
                "governorate",
                "governorate_ar",
                "latitude",
                "longitude",
                "timestamp",
                "event_time",
                "content_fingerprint",
                "source_batch_ref",
                "extraction_run_ref",
                "source_envelope_version",
                "source_dataset",
                "source_type",
                "source_endpoint",
                "retrieved_at_utc",
                "response_content_sha256",
                "retrieval_mode",
                "source_envelope_json",
                "data",
                "metadata",
                "topic",
                "partition",
                "offset",
                "kafka_key",
                "kafka_timestamp",
                "ingestion_timestamp",
                "ingestion_date",
            )
            .dropDuplicates(["record_id", "content_fingerprint", "source_batch_ref"])
        )
        # Verify against the rows that are actually written. Exact Kafka/source
        # replays are intentionally removed above, so the pre-dedup valid_count
        # can be larger than the durable Silver batch row count.
        unique_valid_count = valid_records.count()
        rejected_records = (
            batch.filter(~col("_is_valid"))
            .withColumn(
                "validation_errors",
                when(
                    col("_conflict_marker").cast("boolean"),
                    lit("conflicting measurement content"),
                ).otherwise(validation_errors()),
            )
            .select(
                "raw_value",
                "topic",
                "partition",
                "offset",
                "kafka_timestamp",
                "ingestion_timestamp",
                "ingestion_date",
                "validation_errors",
            )
        )

        # Use a deterministic directory per Structured Streaming batch.
        # If Spark retries a batch after a partial write, overwrite that batch's
        # output instead of appending duplicate Parquet rows.
        batch_partition = f"batch_id={batch_id:020d}"
        silver_batch_path = join_path(silver_base_path, dataset_name, batch_partition)
        quarantine_batch_path = join_path(
            quarantine_base_path, dataset_name, batch_partition
        )

        if unique_valid_count:
            (
                valid_records.write.mode("overwrite")
                .partitionBy("ingestion_date")
                .parquet(silver_batch_path)
            )
        else:
            logger.info(
                "No valid records to write | dataset=%s | batch=%s",
                dataset_name,
                batch_id,
            )

        if counts["rejected_count"]:
            (
                rejected_records.write.mode("overwrite")
                .partitionBy("ingestion_date")
                .parquet(quarantine_batch_path)
            )
        else:
            logger.info(
                "No rejected records to quarantine | dataset=%s | batch=%s",
                dataset_name,
                batch_id,
            )

        # Verify durable Parquet output before publishing a notification.
        # A cached micro-batch count is not proof that every row reached disk.
        persisted_valid_count = 0
        persisted_rejected_count = 0
        if unique_valid_count:
            persisted_valid_count = spark.read.parquet(silver_batch_path).count()
            if persisted_valid_count != unique_valid_count:
                raise RuntimeError(
                    "Silver persisted row-count mismatch: "
                    f"dataset={dataset_name}, batch={batch_id}, "
                    f"expected={unique_valid_count}, actual={persisted_valid_count}"
                )

        if counts["rejected_count"]:
            persisted_rejected_count = spark.read.parquet(quarantine_batch_path).count()
            if persisted_rejected_count != counts["rejected_count"]:
                raise RuntimeError(
                    "Quarantine persisted row-count mismatch: "
                    f"dataset={dataset_name}, batch={batch_id}, "
                    f"expected={counts['rejected_count']}, actual={persisted_rejected_count}"
                )

        batch_summary["valid_rows_after_dedup"] = int(unique_valid_count)
        batch_summary["persisted_valid_rows"] = int(persisted_valid_count)
        batch_summary["persisted_rejected_rows"] = int(persisted_rejected_count)
        BATCH_SUMMARIES.append(batch_summary)

        logger.info(
            "Processed and verified Silver batch | dataset=%s | batch=%s | valid=%s | quarantined=%s",
            dataset_name,
            batch_id,
            unique_valid_count,
            counts["rejected_count"],
        )
        if unique_valid_count and publish_notifications:
            publish_batch_notification(
                spark,
                dataset_name,
                batch_id,
                unique_valid_count,
                silver_batch_path,
            )
        elif unique_valid_count:
            logger.info(
                "Silver notifications disabled for this execution mode | dataset=%s | batch=%s",
                dataset_name,
                batch_id,
            )
    finally:
        batch.unpersist()


def create_stream(spark, topic, dataset_name):
    bronze_path = join_path(BRONZE_BASE_PATH, dataset_name)
    # Capture cloud destinations on the driver and serialize them in the
    # foreachBatch closure; Spark Connect workers do not inherit notebook env.
    silver_base_path = SILVER_BASE_PATH
    quarantine_base_path = QUARANTINE_BASE_PATH
    publish_notifications = SILVER_PUBLISH_NOTIFICATIONS
    ensure_directory(spark, bronze_path)
    ensure_directory(spark, join_path(SILVER_BASE_PATH, dataset_name))
    ensure_directory(spark, join_path(QUARANTINE_BASE_PATH, dataset_name))

    bronze_stream = (
        spark.readStream.schema(BRONZE_SCHEMA)
        .option("pathGlobFilter", "part-*.parquet")
        .parquet(bronze_path)
    )
    records = parse_bronze_records(bronze_stream)

    # Deduplicate exact source-batch + identity + payload replays, not identity alone.
    # A new retrieval occurrence must survive even when the provider values are unchanged.
    # Distinct payload variants for one record_id must reach foreachBatch so
    # write_batch can quarantine same-batch conflicts instead of silently
    # discarding a correction before conflict detection.
    dedupe_records = prepare_payload_aware_dedupe(records)
    writer = (
        restore_logical_record_id(
            dedupe_records.withWatermark(
                "dedupe_time", WATERMARK_DELAY
            ).dropDuplicatesWithinWatermark(["record_id"])
        )
        .writeStream.outputMode("append")
        .foreachBatch(
            lambda batch, batch_id: write_batch(
                batch,
                batch_id,
                dataset_name,
                spark,
                silver_base_path,
                quarantine_base_path,
                publish_notifications,
            )
        )
        .option(
            "checkpointLocation",
            join_path(CHECKPOINT_BASE_PATH, dataset_name),
        )
    )
    if SILVER_TRIGGER_MODE == "available_now":
        query = writer.trigger(availableNow=True).start()
    elif SILVER_TRIGGER_MODE == "processing_time":
        query = writer.trigger(
            processingTime=os.getenv("SILVER_TRIGGER_INTERVAL", "10 minutes")
        ).start()
    else:
        raise ValueError(
            "SILVER_TRIGGER_MODE must be 'processing_time' or 'available_now'"
        )

    logger.info("Started Silver stream | topic=%s | path=%s", topic, bronze_path)
    return query


def main(*, stop_spark=True):
    # Serverless uses Spark Connect; SparkContext/JVM access is unsupported.
    spark = create_spark_session()
    queries = []
    execution_summary = []
    BATCH_SUMMARIES.clear()

    try:
        for topic, dataset_name in DATASETS.items():
            queries.append(
                (dataset_name, create_stream(spark, topic, dataset_name))
            )

        if SILVER_TRIGGER_MODE == "available_now":
            # AvailableNow queries terminate normally after catching up. Wait
            # for every dataset so one fast/empty source cannot stop the others.
            for dataset_name, query in queries:
                query.awaitTermination()
                try:
                    progress = query.lastProgress
                    if progress is None:
                        progress = {}
                    else:
                        progress_json = getattr(progress, "json", None)
                        if callable(progress_json):
                            progress = json.loads(progress_json())
                        elif isinstance(progress_json, str):
                            progress = json.loads(progress_json)
                        elif isinstance(progress, str):
                            progress = json.loads(progress)
                        elif not isinstance(progress, dict):
                            progress = {"progress": str(progress)}
                except Exception as exc:
                    progress = {
                        "progress_read_error": f"{type(exc).__name__}: {exc}"
                    }
                execution_summary.append(
                    {"dataset": dataset_name, "last_progress": progress}
                )
                logger.info(
                    "Completed Silver AvailableNow query | dataset=%s | progress=%s",
                    dataset_name,
                    json.dumps(progress, ensure_ascii=False, default=str),
                )
            result = {
                "status": "success",
                "datasets": execution_summary,
                "batches": list(BATCH_SUMMARIES),
            }
            logger.info(
                "SILVER_AVAILABLE_NOW_SUMMARY %s",
                json.dumps(result, ensure_ascii=False, default=str),
            )
            return result
        elif SILVER_TRIGGER_MODE == "processing_time":
            spark.streams.awaitAnyTermination()
            return {"status": "running", "mode": "processing_time"}
        else:
            raise ValueError(
                "SILVER_TRIGGER_MODE must be 'processing_time' or 'available_now'"
            )
    except Exception:
        logger.exception("Silver ingestion failed.")
        raise
    finally:
        for _, query in queries:
            if query.isActive:
                query.stop()
        if stop_spark:
            spark.stop()


if __name__ == "__main__":
    main()
