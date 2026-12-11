# Databricks notebook source
# EAQI AQI Monitoring Gold: hourly governorate AQI and forecast product.
# Azure Databricks Serverless + PySpark DataFrame API + Delta Lake + Unity Catalog.
# This is a separate monitoring product; it does not alter the approved monthly PM2.5 Star Schema.
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from pyspark.sql import functions as F
from pyspark.sql.window import Window

REPORTING_TIMEZONE = "Africa/Cairo"
spark.conf.set("spark.sql.session.timeZone", "UTC")
spark.conf.set("spark.sql.shuffle.partitions", "8")

SILVER_AIR_QUALITY_PATH = (
    "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi/air_quality"
)
MONTHLY_GOLD_ROOT = (
    "abfss://gold@egypthairqualitylake.dfs.core.windows.net/"
    "eaqi/analytics/governorate_pollution_monthly/v1"
)
GOLD_ROOT = (
    "abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/monitoring/aqi/v1"
)
GOVERNORATE_DIM_PATH = f"{MONTHLY_GOLD_ROOT}/dimensions/dim_governorate"
SOURCE_DIM_PATH = f"{MONTHLY_GOLD_ROOT}/dimensions/dim_data_source"
TIME_DIM_PATH = f"{GOLD_ROOT}/dimensions/dim_aqi_time"
STANDARD_DIM_PATH = f"{GOLD_ROOT}/dimensions/dim_aqi_standard"
CATEGORY_DIM_PATH = f"{GOLD_ROOT}/dimensions/dim_aqi_category"
FACT_PATH = f"{GOLD_ROOT}/facts/fact_governorate_aqi_hourly"
CURRENT_PATH = f"{GOLD_ROOT}/views/vw_governorate_aqi_current"
FORECAST_PATH = f"{GOLD_ROOT}/views/vw_governorate_aqi_forecast_48h"
MANIFEST_PATH = f"{GOLD_ROOT}/_metadata/manifest.json"

MAX_SOURCE_AGE_MINUTES = 180
SOURCE_WINDOW_HEADROOM_HOURS = MAX_SOURCE_AGE_MINUTES // 60
AQI_HISTORY_HOURS = 24
AQI_FORECAST_HOURS = 48


def _aqi_event_window_bounds(latest_common):
    """Return exclusive history start and inclusive forecast end for the AQI product."""
    return (
        latest_common - timedelta(hours=AQI_HISTORY_HOURS),
        latest_common + timedelta(hours=AQI_FORECAST_HOURS),
    )


def _assert_hourly_coverage(frame, expected_hours: int, product_name: str) -> None:
    """Fail closed unless all 27 governorates have a contiguous hourly product window."""
    profiles = frame.groupBy("governorate_key").agg(
        F.countDistinct("event_time_utc").alias("hour_count")
    )
    governorate_count = profiles.count()
    incomplete = profiles.filter(F.col("hour_count") != expected_hours).collect()
    if governorate_count != 27 or incomplete:
        details = [row.asDict() for row in incomplete]
        raise RuntimeError(
            f"{product_name} requires {expected_hours} hourly instants for each of "
            f"27 governorates; found {governorate_count} governorates with "
            f"mismatches={details}."
        )

    ordered = (
        frame.select("governorate_key", "event_time_utc")
        .distinct()
        .withColumn(
            "_previous_event_time",
            F.lag("event_time_utc").over(
                Window.partitionBy("governorate_key").orderBy("event_time_utc")
            ),
        )
    )
    gaps = ordered.filter(
        F.col("_previous_event_time").isNotNull()
        & (
            F.col("event_time_utc").cast("long")
            - F.col("_previous_event_time").cast("long")
            != 3600
        )
    ).count()
    if gaps:
        raise RuntimeError(
            f"{product_name} contains {gaps} non-hourly gaps across governorates."
        )


# Invalidate the previous publication before touching Gold paths. If this run
# fails at any later stage, the snapshot exporter must not treat an older
# manifest as proof that the newly written tables are validated.
dbutils.fs.mkdirs(f"{GOLD_ROOT}/_metadata")
dbutils.fs.put(
    MANIFEST_PATH,
    json.dumps(
        {
            "dataset": "eaqi_governorate_us_aqi_hourly_v1",
            "domain": "aqi_monitoring",
            "status": "publishing",
            "validation_status": "publishing",
            "reporting_timezone": REPORTING_TIMEZONE,
            "started_at_utc": datetime.now(timezone.utc).isoformat(),
        }
    ),
    True,
)

# Provider-supplied US AQI and pollutant sub-indices. Never recompute AQI from
# instantaneous pollutant concentrations; the provider applies pollutant-specific
# averaging windows and breakpoint methodology.
POLLUTANT_COLUMNS = {
    "aqi_pm25": "us_aqi_pm2_5",
    "aqi_pm10": "us_aqi_pm10",
    "aqi_no2": "us_aqi_nitrogen_dioxide",
    "aqi_co": "us_aqi_carbon_monoxide",
    "aqi_o3": "us_aqi_ozone",
    "aqi_so2": "us_aqi_sulphur_dioxide",
}
EXPECTED_METRICS = ["us_aqi", *POLLUTANT_COLUMNS.values()]

# The official six US EPA category bands. The project display labels are kept
# separate from the official category names.
category_rows = [
    (
        1,
        "GOOD",
        "Good",
        "جيدة",
        0,
        50,
        "Air quality is satisfactory.",
        "جودة الهواء مُرضية.",
    ),
    (
        2,
        "MODERATE",
        "Moderate",
        "متوسطة",
        51,
        100,
        "Acceptable; unusually sensitive people may be affected.",
        "مقبولة؛ قد تتأثر الفئات شديدة الحساسية.",
    ),
    (
        3,
        "USG",
        "Unhealthy for Sensitive Groups",
        "غير صحية للفئات الحساسة",
        101,
        150,
        "Sensitive groups may experience health effects.",
        "قد تتأثر الفئات الحساسة صحيًا.",
    ),
    (
        4,
        "UNHEALTHY",
        "Unhealthy",
        "غير صحية",
        151,
        200,
        "Some members of the general public may experience health effects.",
        "قد تظهر آثار صحية على بعض أفراد عامة الناس.",
    ),
    (
        5,
        "VERY_UNHEALTHY",
        "Very Unhealthy",
        "غير صحية جدًا",
        201,
        300,
        "Health alert: increased risk for everyone.",
        "تحذير صحي: تزداد المخاطر على الجميع.",
    ),
    (
        6,
        "HAZARDOUS",
        "Hazardous",
        "خطرة",
        301,
        None,
        "Health warning of emergency conditions.",
        "تحذير صحي من ظروف طارئة.",
    ),
]
dim_category = spark.createDataFrame(
    category_rows,
    [
        "category_key",
        "category_code",
        "category_name_en",
        "category_name_ar",
        "min_index",
        "max_index",
        "health_message_en",
        "health_message_ar",
    ],
).withColumn("standard_code", F.lit("US_EPA_AQI"))

dim_standard = spark.createDataFrame(
    [
        (
            1,
            "US_EPA_AQI",
            "United States AQI",
            "US EPA AQI category bands",
            "Open-Meteo Air Quality API",
            "CAMS Global",
            "AQI points",
            "Provider-supplied model-derived US AQI; not a ground-station observation or regulatory certification.",
            "https://open-meteo.com/en/docs/air-quality-api",
        )
    ],
    [
        "standard_key",
        "standard_code",
        "standard_name",
        "category_reference",
        "provider",
        "underlying_model",
        "index_unit",
        "methodology_note",
        "reference_uri",
    ],
)

# Read validated Silver records. The source Silver table is append-only by batch,
# so keep the newest provider retrieval for each event-time/governorate grain.
silver = spark.read.parquet(SILVER_AIR_QUALITY_PATH)
required = {
    "record_id",
    "source",
    "governorate",
    "governorate_ar",
    "event_time",
    "retrieved_at_utc",
    "ingestion_date",
    "data",
    "metadata",
    "source_batch_ref",
    "extraction_run_ref",
    "source_envelope_version",
    "response_content_sha256",
    "content_fingerprint",
}
missing = sorted(required - set(silver.columns))
if missing:
    raise ValueError(f"Silver AQI source is missing required columns: {missing}")

cairo_today = F.to_date(F.from_utc_timestamp(F.current_timestamp(), REPORTING_TIMEZONE))
source_rows = silver.filter(
    (F.col("source") == "open_meteo_air_quality")
    & (F.to_date("ingestion_date") >= F.date_sub(cairo_today, 3))
)
if source_rows.limit(1).count() == 0:
    raise RuntimeError(
        "No recent Open-Meteo AQI rows are available in Silver for the last three Cairo ingestion dates."
    )
lineage_valid_expr = (
    F.col("source_batch_ref").isNotNull()
    & F.col("source_batch_ref").rlike(r"^sbr1-[0-9a-f]{32}$")
    & F.col("extraction_run_ref").isNotNull()
    & (F.col("extraction_run_ref") != "")
    & (F.col("source_envelope_version") == "1.0")
    & F.col("response_content_sha256").rlike(r"^[0-9a-f]{64}$")
    & F.col("content_fingerprint").rlike(r"^p2-[0-9a-f]{64}$")
)
source_rows_before_lineage_filter = source_rows.count()
lineage_legacy_rows_excluded = source_rows.filter(~lineage_valid_expr).count()
source_rows = source_rows.filter(lineage_valid_expr)
lineage_valid_rows = source_rows.count()
if lineage_valid_rows == 0:
    raise RuntimeError(
        "No recent AQI Silver rows have valid source-batch and content lineage; refusing to publish Gold."
    )

governorate_latest_retrievals = source_rows.groupBy("governorate").agg(
    F.max(F.to_timestamp("retrieved_at_utc")).alias("latest_retrieval")
)
governorate_retrieval_count = governorate_latest_retrievals.count()
if governorate_retrieval_count != 27:
    raise RuntimeError(
        "Freshness validation requires a recent retrieval for all 27 governorates; "
        f"found {governorate_retrieval_count}."
    )
retrieval_bounds = governorate_latest_retrievals.agg(
    F.min("latest_retrieval").alias("earliest_retrieval"),
    F.max("latest_retrieval").alias("latest_retrieval"),
).first()
earliest_source_retrieval = retrieval_bounds["earliest_retrieval"]
latest_source_retrieval = retrieval_bounds["latest_retrieval"]
if earliest_source_retrieval is None or latest_source_retrieval is None:
    raise RuntimeError(
        "Recent AQI Silver records have no valid per-governorate retrieval timestamps."
    )


def as_utc_aware(value):
    return (
        value.replace(tzinfo=timezone.utc)
        if value.tzinfo is None
        else value.astimezone(timezone.utc)
    )


earliest_source_retrieval_aware = as_utc_aware(earliest_source_retrieval)
latest_source_retrieval_aware = as_utc_aware(latest_source_retrieval)
retrieval_age_minutes = max(
    0.0,
    (datetime.now(timezone.utc) - earliest_source_retrieval_aware).total_seconds()
    / 60.0,
)
retrieval_spread_minutes = max(
    0.0,
    (latest_source_retrieval_aware - earliest_source_retrieval_aware).total_seconds()
    / 60.0,
)
if retrieval_age_minutes > MAX_SOURCE_AGE_MINUTES:
    raise RuntimeError(
        f"AQI Silver source is stale: the oldest governorate retrieval is "
        f"{retrieval_age_minutes:.1f} minutes old (maximum allowed: 180 minutes)."
    )

# Keep only the bounded AQI product window plus headroom for the 180-minute
# source-freshness allowance. The final 24h/48h bounds are anchored to the
# latest common model hour below, not to a retrieval timestamp that may precede it.
source_rows = source_rows.filter(
    (
        F.to_timestamp("event_time")
        > F.lit(latest_source_retrieval)
        - F.expr(f"INTERVAL {AQI_HISTORY_HOURS + SOURCE_WINDOW_HEADROOM_HOURS} HOURS")
    )
    & (
        F.to_timestamp("event_time")
        <= F.lit(latest_source_retrieval)
        + F.expr(f"INTERVAL {AQI_FORECAST_HOURS + SOURCE_WINDOW_HEADROOM_HOURS} HOURS")
    )
)
if source_rows.limit(1).count() == 0:
    raise RuntimeError("No AQI event times remain inside the bounded source window.")


def map_number(field_name):
    return F.expr(f"try_cast(data['{field_name}'] AS DOUBLE)")


base = source_rows.select(
    "record_id",
    "source_batch_ref",
    "extraction_run_ref",
    "source_envelope_version",
    "response_content_sha256",
    "content_fingerprint",
    F.trim(F.col("governorate")).alias("governorate_name_en"),
    F.col("event_time").alias("event_time_utc"),
    F.col("retrieved_at_utc"),
    F.col("metadata").getItem("provider_model").alias("provider_model"),
    F.col("metadata")
    .getItem("provider_model_metadata_status")
    .alias("provider_model_metadata_status"),
    F.col("metadata")
    .getItem("provider_model_metadata_binding_status")
    .alias("provider_model_metadata_binding_status"),
    F.col("metadata")
    .getItem("provider_run_initialisation_utc")
    .alias("provider_run_initialisation_utc"),
    F.col("metadata")
    .getItem("provider_run_available_at_utc")
    .alias("provider_run_available_at_utc"),
    F.col("metadata")
    .getItem("provider_data_end_time_utc")
    .alias("provider_data_end_time_utc"),
    F.col("metadata").getItem("requested_domain").alias("requested_domain"),
    F.col("metadata").getItem("aqi_payload_version").alias("aqi_payload_version"),
    map_number("us_aqi").alias("overall_aqi"),
    *[
        map_number(source_name).alias(target_name)
        for target_name, source_name in POLLUTANT_COLUMNS.items()
    ],
).filter(
    F.col("event_time_utc").isNotNull()
    & F.col("retrieved_at_utc").isNotNull()
    & (F.col("aqi_payload_version") == "1")
)

# The AQI product contract keeps governorate_key as STRING (Unity Catalog and
# snapshot consumers), while the monthly dimension stores it as INT. Cast
# explicitly so a dimension type change cannot alter this fact (audit EAQI-012).
governorates = (
    spark.read.format("delta")
    .load(GOVERNORATE_DIM_PATH)
    .select(
        F.col("governorate_key").cast("string").alias("governorate_key"),
        "governorate_code",
        "name_en",
        "name_ar",
    )
    .dropDuplicates(["governorate_key"])
)
sources = (
    spark.read.format("delta")
    .load(SOURCE_DIM_PATH)
    .filter(F.col("source_code") == "open_meteo_cams_global")
    .select(F.col("source_key").cast("int").alias("source_key"))
)
if sources.count() != 1:
    raise RuntimeError(
        "Expected exactly one registered Open-Meteo CAMS Global source dimension row."
    )

# Open-Meteo uses "Sharkia"; the approved CAPMAS dimension uses "Sharqia".
# Resolve this documented spelling alias explicitly rather than silently losing
# a governorate in an inner join.
base = base.withColumn(
    "_governorate_join_name",
    F.when(
        F.lower(F.trim(F.col("governorate_name_en"))) == "sharkia",
        F.lit("sharqia"),
    ).otherwise(F.lower(F.trim(F.col("governorate_name_en")))),
)
unmapped_governorates = (
    base.select("_governorate_join_name")
    .distinct()
    .join(
        governorates.select(
            F.lower(F.trim(F.col("name_en"))).alias("_dimension_join_name")
        ).distinct(),
        F.col("_governorate_join_name") == F.col("_dimension_join_name"),
        "left_anti",
    )
    .select("_governorate_join_name")
    .limit(20)
    .collect()
)
if unmapped_governorates:
    raise RuntimeError(
        "AQI source contains governorates absent from the approved geography dimension: "
        + ", ".join(row["_governorate_join_name"] for row in unmapped_governorates)
    )

base = (
    base.join(
        governorates,
        F.col("_governorate_join_name") == F.lower(F.trim(F.col("name_en"))),
        "inner",
    )
    .drop("_governorate_join_name")
    .crossJoin(sources)
    .withColumn("standard_key", F.lit(1).cast("int"))
)

# Validate numeric fields without turning missing AQI into zero.
aqi_fields = ["overall_aqi", *POLLUTANT_COLUMNS.keys()]
for field in aqi_fields:
    base = base.withColumn(
        field,
        F.when(
            F.col(field).isNotNull() & (~F.isnan(F.col(field))) & (F.col(field) >= 0),
            F.col(field),
        ).otherwise(F.lit(None).cast("double")),
    )

valid_subindices = F.array(
    *[
        F.when(F.col(name).isNotNull(), F.lit(1)).otherwise(F.lit(0))
        for name in POLLUTANT_COLUMNS
    ]
)
base = (
    base.withColumn(
        "valid_subindex_count",
        F.aggregate(valid_subindices, F.lit(0), lambda acc, x: acc + x),
    )
    .withColumn("is_complete", F.col("valid_subindex_count") == F.lit(6))
    .withColumn(
        "dominant_pollutant_subindex",
        F.greatest(*[F.col(c) for c in POLLUTANT_COLUMNS]),
    )
)
dominant = None
for field_name in POLLUTANT_COLUMNS:
    condition = F.col(field_name).isNotNull() & (
        F.col(field_name) == F.col("dominant_pollutant_subindex")
    )
    dominant = (
        F.when(condition, F.lit(field_name.replace("aqi_", "").upper()))
        if dominant is None
        else dominant.when(condition, F.lit(field_name.replace("aqi_", "").upper()))
    )
base = base.withColumn(
    "dominant_pollutant_code", dominant.otherwise(F.lit(None).cast("string"))
)

# Detect ambiguous same-retrieval conflicts before latest-retrieval-wins.
# Provider model initialization metadata is not bound to each response and is
# never used as a vintage identifier or tie-breaker.
retrieval_conflicts = (
    base.groupBy(
        "event_time_utc",
        "governorate_key",
        "source_key",
        "standard_key",
        "retrieved_at_utc",
    )
    .agg(F.countDistinct("content_fingerprint").alias("fingerprint_count"))
    .filter(F.col("fingerprint_count") > 1)
    .count()
)
if retrieval_conflicts:
    raise RuntimeError(
        f"AQI source contains {retrieval_conflicts} conflicting payloads at an identical retrieval/grain."
    )

# Keep the latest retrieved payload for the declared operational grain.
dedupe_window = Window.partitionBy(
    "event_time_utc", "governorate_key", "source_key", "standard_key"
).orderBy(
    F.col("retrieved_at_utc").desc(),
    F.col("record_id").desc(),
)
base = (
    base.withColumn("_dedupe_rank", F.row_number().over(dedupe_window))
    .filter(F.col("_dedupe_rank") == 1)
    .drop("_dedupe_rank")
)

# Reporting-time projections use the IANA Cairo zone (including DST rules).
# Canonical event instants remain UTC in storage and lineage.
base = (
    base.withColumn("time_key", F.unix_timestamp("event_time_utc").cast("long"))
    .withColumn(
        "event_time_utc_iso",
        F.date_format("event_time_utc", "yyyy-MM-dd'T'HH:mm:ss'Z'"),
    )
    .withColumn(
        "event_time_cairo",
        F.date_format(
            F.from_utc_timestamp("event_time_utc", REPORTING_TIMEZONE),
            "yyyy-MM-dd'T'HH:mm:ss",
        ),
    )
    .withColumn(
        "event_date_cairo",
        F.to_date(F.from_utc_timestamp("event_time_utc", REPORTING_TIMEZONE)),
    )
    .withColumn(
        "retrieved_at_cairo",
        F.date_format(
            F.from_utc_timestamp("retrieved_at_utc", REPORTING_TIMEZONE),
            "yyyy-MM-dd'T'HH:mm:ss",
        ),
    )
    .withColumn("reporting_timezone", F.lit(REPORTING_TIMEZONE))
    .withColumn(
        "category_code",
        F.when(F.col("overall_aqi").isNull(), F.lit(None).cast("string"))
        .when(F.col("overall_aqi") <= 50, "GOOD")
        .when(F.col("overall_aqi") <= 100, "MODERATE")
        .when(F.col("overall_aqi") <= 150, "USG")
        .when(F.col("overall_aqi") <= 200, "UNHEALTHY")
        .when(F.col("overall_aqi") <= 300, "VERY_UNHEALTHY")
        .otherwise("HAZARDOUS"),
    )
    .withColumn(
        "quality_status",
        F.when(F.col("overall_aqi").isNull(), "INVALID_OVERALL_AQI")
        .when(F.col("is_complete"), "COMPLETE")
        .otherwise("PARTIAL_SUBINDICES"),
    )
    .withColumn(
        "quality_flags",
        F.array_remove(
            F.array(
                F.when(
                    F.col("overall_aqi").isNull(),
                    F.lit("MISSING_OR_INVALID_OVERALL_AQI"),
                ),
                F.when(~F.col("is_complete"), F.lit("ONE_OR_MORE_SUBINDICES_MISSING")),
            ),
            F.lit(None).cast("string"),
        ),
    )
    .withColumn("is_forecast", F.col("event_time_utc") > F.col("retrieved_at_utc"))
    .withColumn("calculation_method_version", F.lit("provider_us_aqi_v1"))
)

valid = base.filter(F.col("overall_aqi").isNotNull())
invalid_overall_rows = base.filter(F.col("overall_aqi").isNull()).count()
if valid.limit(1).count() == 0:
    raise RuntimeError(
        "No valid provider-supplied US AQI values remain after validation."
    )

fact = valid.join(
    dim_category.select("category_key", "category_code"),
    "category_code",
    "left",
).select(
    "time_key",
    "event_time_utc",
    "event_time_utc_iso",
    "event_time_cairo",
    "event_date_cairo",
    "reporting_timezone",
    "governorate_key",
    "governorate_code",
    "name_en",
    "name_ar",
    "source_key",
    "standard_key",
    "category_key",
    "category_code",
    "overall_aqi",
    *list(POLLUTANT_COLUMNS.keys()),
    "dominant_pollutant_code",
    "dominant_pollutant_subindex",
    "valid_subindex_count",
    "is_complete",
    "quality_status",
    "quality_flags",
    "is_forecast",
    "retrieved_at_utc",
    "retrieved_at_cairo",
    "source_batch_ref",
    "extraction_run_ref",
    "source_envelope_version",
    "response_content_sha256",
    "content_fingerprint",
    "provider_model",
    "provider_model_metadata_status",
    "provider_model_metadata_binding_status",
    "provider_run_initialisation_utc",
    "provider_run_available_at_utc",
    "provider_data_end_time_utc",
    "requested_domain",
    "calculation_method_version",
    "record_id",
)

# Declared grain: UTC event instant x governorate x source x AQI standard.
duplicates = (
    fact.groupBy("event_time_utc", "governorate_key", "source_key", "standard_key")
    .count()
    .filter(F.col("count") != 1)
    .count()
)
if duplicates:
    raise RuntimeError(f"AQI fact contains {duplicates} duplicate grains.")

governorate_count = fact.select("governorate_key").distinct().count()
if governorate_count != 27:
    raise RuntimeError(
        f"Expected all 27 governorates in AQI Gold; found {governorate_count}."
    )

# Select the latest complete common model hour not later than now, so the
# current comparison never mixes different timestamps across governorates.
latest_common = (
    fact.filter(
        (F.col("event_time_utc") <= F.current_timestamp()) & F.col("is_complete")
    )
    .groupBy("event_time_utc")
    .agg(F.countDistinct("governorate_key").alias("governorate_count"))
    .filter(F.col("governorate_count") == 27)
    .agg(F.max("event_time_utc").alias("latest_event_time"))
    .first()["latest_event_time"]
)
if latest_common is None:
    raise RuntimeError(
        "No common complete AQI hour is available for all 27 governorates."
    )

# Trim the fact to exactly 24 historical/current hourly instants and 48 future
# forecast instants relative to latest_common. The upstream retrieval-based
# filter above includes enough headroom so this final boundary does not lose
# the last forecast hour (EAQI 47h/48h audit finding).
history_start, forecast_end = _aqi_event_window_bounds(latest_common)
fact = fact.filter(
    (F.col("event_time_utc") > F.lit(history_start))
    & (F.col("event_time_utc") <= F.lit(forecast_end))
)
history = fact.filter(F.col("event_time_utc") <= F.lit(latest_common))
_assert_hourly_coverage(history, AQI_HISTORY_HOURS, "24-hour AQI history")

current = (
    fact.filter(F.col("event_time_utc") == F.lit(latest_common))
    .withColumn(
        "current_rank",
        F.rank().over(Window.orderBy(F.col("overall_aqi").desc())),
    )
    .withColumn("snapshot_type", F.lit("LATEST_COMMON_MODEL_HOUR"))
)
if current.count() != 27:
    raise RuntimeError(
        "Current AQI snapshot must contain exactly one row per governorate."
    )

forecast = fact.filter(
    (F.col("event_time_utc") > F.lit(latest_common))
    & (F.col("event_time_utc") <= F.lit(forecast_end))
).withColumn(
    "forecast_horizon_hours",
    F.round(
        (F.col("event_time_utc").cast("long") - F.lit(int(latest_common.timestamp())))
        / 3600.0,
        0,
    ).cast("int"),
)
_assert_hourly_coverage(forecast, AQI_FORECAST_HOURS, "48-hour AQI forecast")

dim_time = (
    fact.select(
        "time_key",
        "event_time_utc",
        "event_time_utc_iso",
        "event_time_cairo",
        "event_date_cairo",
        "reporting_timezone",
    )
    .distinct()
    .withColumn("year_cairo", F.year("event_date_cairo").cast("smallint"))
    .withColumn("quarter_cairo", F.quarter("event_date_cairo").cast("smallint"))
    .withColumn("month_cairo", F.month("event_date_cairo").cast("smallint"))
    .withColumn("day_cairo", F.dayofmonth("event_date_cairo").cast("smallint"))
    .withColumn(
        "hour_cairo",
        F.hour(F.from_utc_timestamp("event_time_utc", REPORTING_TIMEZONE)).cast(
            "smallint"
        ),
    )
    .withColumn(
        "day_of_week_cairo",
        F.date_format("event_date_cairo", "EEEE"),
    )
)


# Write each product to its own isolated Delta path. The existing monthly
# PM2.5 Star Schema is not modified.
def write_delta_snapshot(frame, path):
    (
        frame.write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .save(path)
    )


write_delta_snapshot(dim_time, TIME_DIM_PATH)
write_delta_snapshot(dim_standard, STANDARD_DIM_PATH)
write_delta_snapshot(dim_category, CATEGORY_DIM_PATH)
write_delta_snapshot(fact, FACT_PATH)
write_delta_snapshot(current, CURRENT_PATH)
write_delta_snapshot(forecast, FORECAST_PATH)

UC_CATALOG = "eaqi_databricks_workspace"
UC_SCHEMA = "default"
table_locations = {
    "eaqi_dim_aqi_time": TIME_DIM_PATH,
    "eaqi_dim_aqi_standard": STANDARD_DIM_PATH,
    "eaqi_dim_aqi_category": CATEGORY_DIM_PATH,
    "eaqi_fact_governorate_aqi_hourly": FACT_PATH,
    "eaqi_vw_governorate_aqi_current": CURRENT_PATH,
    "eaqi_vw_governorate_aqi_forecast_48h": FORECAST_PATH,
}
for table_name, location in table_locations.items():
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS {UC_CATALOG}.{UC_SCHEMA}.{table_name} "
        f"USING DELTA LOCATION '{location}'"
    )

# Path-based overwrites with overwriteSchema do not refresh Unity Catalog
# metadata for existing external tables, so the catalog drifted from the Delta
# log (audit EAQI-011: 39 catalog columns vs 44 Delta columns). Re-sync after
# every publication and record the outcome in the manifest.
uc_metadata_sync = {}
for table_name in table_locations:
    try:
        spark.sql(
            f"MSCK REPAIR TABLE {UC_CATALOG}.{UC_SCHEMA}.{table_name} SYNC METADATA"
        )
        uc_metadata_sync[table_name] = "synced"
    except Exception as exc:
        uc_metadata_sync[table_name] = f"failed: {type(exc).__name__}"
        raise RuntimeError(
            f"Unity Catalog metadata sync failed for {table_name}; "
            "refusing to publish a validated manifest."
        ) from exc

# Read-after-write and referential checks from the persisted Delta outputs.
persisted_fact = spark.read.format("delta").load(FACT_PATH)
persisted_current = spark.read.format("delta").load(CURRENT_PATH)
persisted_forecast = spark.read.format("delta").load(FORECAST_PATH)
counts = {
    "fact_rows": persisted_fact.count(),
    "time_dimension_rows": spark.read.format("delta").load(TIME_DIM_PATH).count(),
    "standard_dimension_rows": spark.read.format("delta")
    .load(STANDARD_DIM_PATH)
    .count(),
    "category_dimension_rows": spark.read.format("delta")
    .load(CATEGORY_DIM_PATH)
    .count(),
    "current_snapshot_rows": persisted_current.count(),
    "forecast_rows": persisted_forecast.count(),
}
if counts["current_snapshot_rows"] != 27:
    raise RuntimeError(f"AQI current snapshot validation failed: {counts}")
if counts["category_dimension_rows"] != 6 or counts["standard_dimension_rows"] != 1:
    raise RuntimeError(f"AQI reference dimensions have unexpected row counts: {counts}")

persisted_duplicates = (
    persisted_fact.groupBy(
        "event_time_utc", "governorate_key", "source_key", "standard_key"
    )
    .count()
    .filter(F.col("count") != 1)
    .count()
)
if persisted_duplicates:
    raise RuntimeError(
        f"Persisted AQI fact contains duplicate grains: {persisted_duplicates}"
    )

persisted_governorate_latest_retrievals = persisted_fact.groupBy(
    "governorate_code"
).agg(F.max("retrieved_at_utc").alias("latest_retrieval"))
persisted_governorate_count = persisted_governorate_latest_retrievals.count()
if persisted_governorate_count != 27:
    raise RuntimeError(
        "Persisted AQI fact freshness check requires all 27 governorates; "
        f"found {persisted_governorate_count}."
    )
persisted_retrieval_bounds = persisted_governorate_latest_retrievals.agg(
    F.min("latest_retrieval").alias("earliest"),
    F.max("latest_retrieval").alias("latest"),
).first()
earliest_retrieval = persisted_retrieval_bounds["earliest"]
latest_retrieval = persisted_retrieval_bounds["latest"]
if earliest_retrieval is None or latest_retrieval is None:
    raise RuntimeError(
        "Persisted AQI fact has missing per-governorate retrieval timestamps."
    )
earliest_retrieval_aware = as_utc_aware(earliest_retrieval)
latest_retrieval_aware = as_utc_aware(latest_retrieval)
# Re-check freshness immediately before committing the validated manifest.
retrieval_age_minutes = max(
    0.0,
    (datetime.now(timezone.utc) - earliest_retrieval_aware).total_seconds() / 60.0,
)
retrieval_spread_minutes = max(
    0.0,
    (latest_retrieval_aware - earliest_retrieval_aware).total_seconds() / 60.0,
)
if retrieval_age_minutes > MAX_SOURCE_AGE_MINUTES:
    raise RuntimeError(
        f"AQI source aged beyond the freshness limit during publication "
        f"({retrieval_age_minutes:.1f} minutes). Manifest will remain unvalidated."
    )
earliest_retrieval_cairo = earliest_retrieval_aware.astimezone(
    ZoneInfo(REPORTING_TIMEZONE)
).isoformat()
latest_retrieval_cairo = latest_retrieval_aware.astimezone(
    ZoneInfo(REPORTING_TIMEZONE)
).isoformat()
latest_common_cairo = (
    spark.createDataFrame([(latest_common,)], ["event_time_utc"])
    .select(
        F.date_format(
            F.from_utc_timestamp("event_time_utc", REPORTING_TIMEZONE),
            "yyyy-MM-dd'T'HH:mm:ss",
        ).alias("local_time")
    )
    .first()["local_time"]
)
generated_utc = datetime.now(timezone.utc)
generated_cairo = generated_utc.astimezone(ZoneInfo(REPORTING_TIMEZONE))
fact_times = persisted_fact.agg(
    F.min("event_time_utc").alias("min_time"),
    F.max("event_time_utc").alias("max_time"),
    F.countDistinct("event_time_utc").alias("distinct_hours"),
).first()

manifest = {
    "dataset": "eaqi_governorate_us_aqi_hourly_v1",
    "layer": "gold",
    "domain": "aqi_monitoring",
    "status": "published",
    "reporting_timezone": REPORTING_TIMEZONE,
    "canonical_storage_timezone": "UTC",
    "grain": "event_time_utc x governorate x source x aqi_standard",
    "gold_root": GOLD_ROOT,
    "fact_path": FACT_PATH,
    "dimensions": {
        "dim_aqi_time": TIME_DIM_PATH,
        "dim_aqi_standard": STANDARD_DIM_PATH,
        "dim_aqi_category": CATEGORY_DIM_PATH,
        "dim_governorate": GOVERNORATE_DIM_PATH,
        "dim_data_source": SOURCE_DIM_PATH,
    },
    "current_snapshot_path": CURRENT_PATH,
    "forecast_path": FORECAST_PATH,
    "unity_catalog": {
        "catalog": UC_CATALOG,
        "schema": UC_SCHEMA,
        "tables": sorted(table_locations),
        "metadata_sync": uc_metadata_sync,
    },
    "counts": counts,
    "distinct_event_hours": fact_times["distinct_hours"],
    "event_time_min_utc": str(fact_times["min_time"]),
    "event_time_max_utc": str(fact_times["max_time"]),
    "latest_common_model_hour_utc": latest_common.isoformat(),
    "latest_common_model_hour_cairo": latest_common_cairo,
    "earliest_retrieval_utc": str(earliest_retrieval),
    "earliest_retrieval_cairo": earliest_retrieval_cairo,
    "latest_retrieval_utc": str(latest_retrieval),
    "latest_retrieval_cairo": latest_retrieval_cairo,
    "source_retrieval_age_minutes": round(retrieval_age_minutes, 2),
    "source_retrieval_spread_minutes": round(retrieval_spread_minutes, 2),
    "source_freshness_age_basis": "oldest_of_27_governorate_latest_retrievals",
    "source_freshness_threshold_minutes": 180,
    "silver_ingestion_date_lookback_cairo_days": 3,
    "silver_rows_before_lineage_filter": source_rows_before_lineage_filter,
    "lineage_valid_rows_published": lineage_valid_rows,
    "legacy_rows_excluded_for_missing_or_invalid_lineage": lineage_legacy_rows_excluded,
    "event_time_window_hours": {
        "history": AQI_HISTORY_HOURS,
        "forecast": AQI_FORECAST_HOURS,
    },
    "invalid_overall_aqi_rows_excluded": invalid_overall_rows,
    "quality": {
        "expected_governorates": 27,
        "current_snapshot_governorates": counts["current_snapshot_rows"],
        "current_snapshot_requires_all_six_subindices": True,
        "subindices": list(POLLUTANT_COLUMNS.keys()),
        "missing_values_are_not_replaced_with_zero": True,
        "duplicate_grains": persisted_duplicates,
        "source_retrieval_age_minutes": round(retrieval_age_minutes, 2),
        "source_retrieval_spread_minutes": round(retrieval_spread_minutes, 2),
        "source_freshness_threshold_minutes": 180,
    },
    "standard": {
        "code": "US_EPA_AQI",
        "name": "United States AQI",
        "provider_index": "Open-Meteo CAMS Global",
        "categories": [
            {"code": r[1], "name_en": r[2], "name_ar": r[3], "min": r[4], "max": r[5]}
            for r in category_rows
        ],
    },
    "source": {
        "provider": "Open-Meteo",
        "model": "CAMS Global",
        "domain": "cams_global",
        "source_type": "model_output",
        "caveat": "Model-derived estimates, not ground monitoring station observations or regulatory-certified measurements.",
        "metadata_binding_caveat": "The provider's latest global model metadata is not bound to each individual hourly response.",
        "reference_uri": "https://open-meteo.com/en/docs/air-quality-api",
    },
    "generated_at_utc": generated_utc.isoformat(),
    "generated_at_cairo": generated_cairo.isoformat(),
    "validation_status": "passed",
}
dbutils.fs.mkdirs(f"{GOLD_ROOT}/_metadata")
dbutils.fs.put(
    MANIFEST_PATH, json.dumps(manifest, ensure_ascii=False, default=str, indent=2), True
)
dbutils.notebook.exit(
    json.dumps(
        {
            "status": "published",
            "manifest": MANIFEST_PATH,
            "counts": counts,
            "uc_metadata_sync": uc_metadata_sync,
            "latest_common_model_hour_cairo": latest_common_cairo,
            "top_5_governorates": [
                {
                    "rank": r["current_rank"],
                    "governorate": r["name_en"],
                    "aqi": r["overall_aqi"],
                    "category": r["category_code"],
                }
                for r in persisted_current.orderBy("current_rank").limit(5).collect()
            ],
        },
        ensure_ascii=False,
        default=str,
    )
)
