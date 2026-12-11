# Databricks notebook source
# EAQI: CAMS hourly raw batches -> daily cell means -> spatial governorate means -> monthly Silver Delta.
# All dynamic parsing, validation, temporal/spatial aggregation and reconciliation run in PySpark.
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import json
from pyspark.sql import functions as F

STAGE_DIR = "/Workspace/Shared/eaqi/data/cams_raw_hourly_2025_12_2026_11"
RAW_GLOB = f"{STAGE_DIR}/batch_*.json.gz"
MAPPING_PATH = f"{STAGE_DIR}/grid_cell_governorate_mapping.csv"
BASELINE_PATH = f"{STAGE_DIR}/baseline_monthly.csv"
SILVER_ROOT = "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi/analytics/cams_global_pm25_monthly/v1"
SILVER_PATH = f"{SILVER_ROOT}/monthly_governorate_pm25"
BRONZE_RAW_ROOT = "abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi/raw/cams_global_pm25/2025-12_2026-11"

REPORTING_TIMEZONE = "Africa/Cairo"
REPORTING_START_DATE = date(2025, 12, 1)
REPORTING_END_DATE = date(2026, 11, 30)

# UTC is the canonical instant representation. All daily/monthly business
# boundaries are derived after projecting those instants into Africa/Cairo.
spark.conf.set("spark.sql.session.timeZone", "UTC")
spark.conf.set("spark.sql.shuffle.partitions", "16")

# 1) Read the twelve preserved gzip JSON response batches and their static spatial reference.
mapping = (
    spark.read.option("header", True)
    .option("inferSchema", False)
    .csv(MAPPING_PATH)
    .select(
        F.col("batch_no").cast("int"),
        F.col("point_index").cast("int"),
        F.col("governorate_code").cast("string"),
        F.col("response_latitude").cast("double"),
        F.col("response_longitude").cast("double"),
        F.col("cell_area_weight").cast("double"),
    )
)
expected_cells = mapping.groupBy("governorate_code").agg(
    F.countDistinct(F.struct("response_latitude", "response_longitude")).alias(
        "expected_grid_cell_count"
    )
)
if mapping.count() != 565 or expected_cells.count() != 27:
    raise RuntimeError(
        "Static CAPMAS/CAMS mapping must contain 565 unique cells across 27 governorates."
    )

batches = (
    spark.read.option("multiLine", True)
    .json(RAW_GLOB)
    .withColumn("_file", F.col("_metadata.file_path"))
    .withColumn("batch_no", F.regexp_extract("_file", r"batch_(\d+)", 1).cast("int"))
)
if batches.select("batch_no").distinct().count() != 12:
    raise RuntimeError("Expected all twelve original raw gzip batches.")

# 2) Expand each batch response, retain request ordering, and validate returned cell coordinates.
points = (
    batches.select(
        "batch_no",
        F.col("request.latitude").alias("request_latitudes"),
        F.col("request.longitude").alias("request_longitudes"),
        F.posexplode("response").alias("point_index", "item"),
    )
    .withColumn(
        "request_latitude",
        F.element_at(F.split("request_latitudes", ","), F.col("point_index") + 1).cast(
            "double"
        ),
    )
    .withColumn(
        "request_longitude",
        F.element_at(F.split("request_longitudes", ","), F.col("point_index") + 1).cast(
            "double"
        ),
    )
    .join(mapping, ["batch_no", "point_index"], "inner")
)
point_count = points.count()
if point_count != 565:
    raise RuntimeError(f"Expected 565 mapped CAMS points; got {point_count}.")
bad_points = points.filter(
    (F.abs(F.col("item.latitude") - F.col("response_latitude")) > 0.00001)
    | (F.abs(F.col("item.longitude") - F.col("response_longitude")) > 0.00001)
    | (F.col("item.hourly_units.pm2_5").isin("μg/m³", "µg/m³") == F.lit(False))
    | (F.size("item.hourly.time") != 8760)
    | (F.size(F.array_distinct("item.hourly.time")) != 8760)
    | (F.array_min("item.hourly.time") != F.lit("2025-12-01T00:00"))
    | (F.array_max("item.hourly.time") != F.lit("2026-11-30T23:00"))
    | (F.size("item.hourly.pm2_5") != 8760)
).count()
if bad_points:
    raise RuntimeError(
        f"CAMS response coordinate/unit/hour-array validation failed: {bad_points} points."
    )
if points.select("governorate_code").distinct().count() != 27:
    raise RuntimeError("CAMS response mapping does not cover all 27 governorates.")

# 3) Preserve the original compressed raw payloads in the dedicated Bronze namespace.
# Workspace staging is only a transport surface; Bronze is the durable raw layer.
dbutils.fs.mkdirs(BRONZE_RAW_ROOT)
for batch_no in range(1, 13):
    source = f"file:/Workspace/Shared/eaqi/data/cams_raw_hourly_2025_12_2026_11/batch_{batch_no:03d}.json.gz"
    target = f"{BRONZE_RAW_ROOT}/batch_{batch_no:03d}.json.gz"
    if not dbutils.fs.ls(BRONZE_RAW_ROOT) or not any(
        x.name == f"batch_{batch_no:03d}.json.gz"
        for x in dbutils.fs.ls(BRONZE_RAW_ROOT)
    ):
        dbutils.fs.cp(source, target)
bronze_files = dbutils.fs.ls(BRONZE_RAW_ROOT)
if sum(1 for x in bronze_files if x.name.endswith(".json.gz")) != 12:
    raise RuntimeError("Bronze raw batch preservation check failed.")

# 4) Expand paired hourly arrays and validate PM2.5 values.
hourly = points.select(
    "governorate_code",
    "response_latitude",
    "response_longitude",
    "cell_area_weight",
    F.posexplode(
        F.arrays_zip(F.col("item.hourly.time"), F.col("item.hourly.pm2_5"))
    ).alias("hour_index", "hour"),
).select(
    "governorate_code",
    "response_latitude",
    "response_longitude",
    "cell_area_weight",
    F.to_timestamp(F.substring(F.col("hour.time"), 1, 16), "yyyy-MM-dd'T'HH:mm").alias(
        "observed_at_utc"
    ),
    F.col("hour.pm2_5").cast("double").alias("pm25_ugm3"),
)
if hourly.count() != 565 * 8760:
    raise RuntimeError("Hourly expansion did not yield 4,949,400 expected records.")
negative_values = hourly.filter(F.col("pm25_ugm3") < 0).count()
if negative_values:
    raise RuntimeError(f"Found {negative_values} negative PM2.5 source values.")
valid_hourly = hourly.filter(F.col("pm25_ugm3").isNotNull())

# 5) Build expected hourly coverage for each Cairo calendar day. Local days
# can contain 23, 24 or 25 absolute hourly instants around DST transitions.
cairo_zone = ZoneInfo(REPORTING_TIMEZONE)
calendar_rows = []
day = REPORTING_START_DATE
while day <= REPORTING_END_DATE:
    local_start = datetime.combine(day, time.min, tzinfo=cairo_zone)
    local_end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=cairo_zone)
    expected_hours = int(
        (
            local_end.astimezone(timezone.utc) - local_start.astimezone(timezone.utc)
        ).total_seconds()
        // 3600
    )
    calendar_rows.append((day, expected_hours))
    day += timedelta(days=1)
expected_local_hours = spark.createDataFrame(
    calendar_rows, ["observation_date", "expected_hour_count"]
)

# Project every canonical UTC instant into Cairo before deriving the business date.
# A grid-cell daily mean is eligible only when at least 95% of that Cairo day's
# expected hourly instants are present.
daily_cell = (
    valid_hourly.withColumn(
        "observation_date",
        F.to_date(F.from_utc_timestamp("observed_at_utc", REPORTING_TIMEZONE)),
    )
    .groupBy(
        "governorate_code",
        "response_latitude",
        "response_longitude",
        "cell_area_weight",
        "observation_date",
    )
    .agg(
        F.avg("pm25_ugm3").alias("daily_cell_mean"),
        F.count("pm25_ugm3").alias("valid_hour_count"),
    )
    .join(expected_local_hours, "observation_date", "inner")
    .filter(
        F.col("valid_hour_count") >= F.ceil(F.col("expected_hour_count") * F.lit(0.95))
    )
)

# 6) PySpark spatial aggregation: area-weighted daily governorate means.
daily_gov = daily_cell.groupBy("governorate_code", "observation_date").agg(
    (
        F.sum(F.col("daily_cell_mean") * F.col("cell_area_weight"))
        / F.sum("cell_area_weight")
    ).alias("daily_governorate_mean"),
    F.countDistinct(F.struct("response_latitude", "response_longitude")).alias(
        "contributing_cells"
    ),
)
daily_gov = daily_gov.join(expected_cells, "governorate_code", "inner").withColumn(
    "spatial_coverage_pct",
    100.0 * F.col("contributing_cells") / F.col("expected_grid_cell_count"),
)

# 7) PySpark monthly aggregation: average of valid daily governorate means (day-weighted).
eligible_days = daily_gov.filter(F.col("spatial_coverage_pct") >= 95.0)
monthly = (
    eligible_days.withColumn("month_start_date", F.trunc("observation_date", "month"))
    .groupBy("governorate_code", "month_start_date")
    .agg(
        F.sum("daily_governorate_mean").alias("sum_daily_average_value"),
        F.avg("daily_governorate_mean").alias("average_value"),
        F.min("daily_governorate_mean").alias("min_value"),
        F.max("daily_governorate_mean").alias("max_value"),
        F.countDistinct("observation_date").alias("valid_day_count"),
        F.min("spatial_coverage_pct").alias("spatial_coverage_pct"),
    )
)
cell_month = (
    daily_cell.withColumn("month_start_date", F.trunc("observation_date", "month"))
    .groupBy("governorate_code", "month_start_date")
    .agg(
        F.countDistinct(F.struct("response_latitude", "response_longitude")).alias(
            "grid_cell_count"
        )
    )
)
monthly = (
    monthly.join(cell_month, ["governorate_code", "month_start_date"], "inner")
    .join(expected_cells, "governorate_code", "inner")
    .withColumn("expected_day_count", F.dayofmonth(F.last_day("month_start_date")))
    .withColumn(
        "temporal_coverage_pct",
        100.0 * F.col("valid_day_count") / F.col("expected_day_count"),
    )
    .withColumn("sum_daily_average_value", F.round("sum_daily_average_value", 8))
    .withColumn("average_value", F.round("average_value", 8))
    .withColumn("min_value", F.round("min_value", 8))
    .withColumn("max_value", F.round("max_value", 8))
    .withColumn("temporal_coverage_pct", F.round("temporal_coverage_pct", 4))
    .withColumn("spatial_coverage_pct", F.round("spatial_coverage_pct", 4))
)

# 8) Restore descriptive dimension attributes from the approved baseline and enforce the product contract.
baseline = (
    spark.read.option("header", True)
    .option("inferSchema", False)
    .csv(BASELINE_PATH)
    .withColumn("month_start_date", F.to_date("month_start_date"))
    .withColumn("governorate_code", F.col("governorate_code").cast("string"))
)
governorate_names = baseline.select(
    "governorate_code", "governorate_key", "name_en", "name_ar"
).distinct()
result = (
    monthly.join(governorate_names, "governorate_code", "inner")
    .withColumn("metric_code", F.lit("PM25"))
    .withColumn("metric_name", F.lit("PM2.5"))
    .withColumn("canonical_unit", F.lit("μg/m³"))
    .withColumn("source_code", F.lit("open_meteo_cams_global"))
    .withColumn("source_name", F.lit("Open-Meteo CAMS Global"))
    .select(
        "month_start_date",
        "governorate_key",
        "governorate_code",
        "name_en",
        "name_ar",
        "metric_code",
        "metric_name",
        "canonical_unit",
        "source_code",
        "source_name",
        "sum_daily_average_value",
        "average_value",
        "min_value",
        "max_value",
        "valid_day_count",
        "expected_day_count",
        "temporal_coverage_pct",
        "grid_cell_count",
        "expected_grid_cell_count",
        "spatial_coverage_pct",
    )
)
row_count = result.count()
if (
    row_count != 324
    or result.select("governorate_code").distinct().count() != 27
    or result.select("month_start_date").distinct().count() != 12
):
    raise RuntimeError(
        f"Expected 324 rows at 27 governorates x 12 months; got {row_count}."
    )
if result.filter(
    (F.col("temporal_coverage_pct") < 95) | (F.col("spatial_coverage_pct") < 95)
).count():
    raise RuntimeError(
        "Monthly temporal/spatial coverage fell below the 95% eligibility threshold."
    )
duplicates = (
    result.groupBy("governorate_code", "month_start_date", "metric_code", "source_code")
    .count()
    .filter("count <> 1")
    .count()
)
if duplicates:
    raise RuntimeError(f"Duplicate monthly grains: {duplicates}")

# 9) Compare with the legacy UTC-day baseline for audit only. Differences are
# expected because the authoritative reporting calendar is now Cairo-local and
# each local cell-day must meet its own 95% hourly completeness threshold.
keys = ["governorate_code", "month_start_date"]
numeric = [
    "sum_daily_average_value",
    "average_value",
    "min_value",
    "max_value",
    "valid_day_count",
    "expected_day_count",
    "temporal_coverage_pct",
    "grid_cell_count",
    "expected_grid_cell_count",
    "spatial_coverage_pct",
]
left = result.select(
    *keys, *[F.col(c).cast("double").alias("new_" + c) for c in numeric]
).alias("n")
right = baseline.select(
    *keys, *[F.col(c).cast("double").alias("old_" + c) for c in numeric]
).alias("b")
joined = left.join(right, keys, "full")
missing_legacy_keys = joined.filter(
    F.col("new_average_value").isNull() | F.col("old_average_value").isNull()
).count()
if missing_legacy_keys:
    raise RuntimeError(
        f"Cairo-local result does not reconcile to all legacy monthly keys: {missing_legacy_keys}"
    )
diff_exprs = [
    F.max(F.abs(F.col("new_" + c) - F.col("old_" + c))).alias(c) for c in numeric
]
legacy_utc_baseline_differences = joined.agg(*diff_exprs).first().asDict()

# 10) Publish the Cairo-calendar monthly dataset to the isolated Silver Delta path.
(
    result.write.format("delta")
    .mode("overwrite")
    .option("overwriteSchema", "true")
    .save(SILVER_PATH)
)
persisted = spark.read.format("delta").load(SILVER_PATH)
if persisted.count() != 324:
    raise RuntimeError("Silver Delta read-after-write validation failed.")
generated_utc = datetime.now(timezone.utc)
manifest = {
    "dataset": "eaqi_cams_global_pm25_monthly_v1",
    "layer": "silver",
    "format": "delta",
    "path": SILVER_PATH,
    "period_start": "2025-12-01",
    "period_end": "2026-11-30",
    "grain": "month x governorate x PM2.5 x source",
    "raw_batches": 12,
    "hourly_records": 565 * 8760,
    "unique_grid_cells": 565,
    "governorates": 27,
    "monthly_rows": 324,
    "reporting_timezone": REPORTING_TIMEZONE,
    "canonical_storage_timezone": "UTC",
    "provider_native_temporal_resolution_seconds": 10800,
    "api_requested_temporal_resolution_seconds": 3600,
    "api_output_semantics": "hourly timestamps are provider-interpolated from the native 3-hour CAMS Global model cadence; not independent hourly model analyses",
    "expected_hourly_timestamps_per_grid_cell": 8760,
    "daily_hourly_completeness_threshold_pct": 95,
    "transformation_engine": "PySpark DataFrame API",
    "transformations": [
        "hourly JSON parsing",
        "UTC instant to Africa/Cairo projection",
        "Cairo-local calendar-day grid-cell means",
        "95% local-day hourly completeness",
        "latitude-band area-weighted daily governorate aggregation",
        "monthly daily-mean aggregation",
    ],
    "static_spatial_reference": "CAPMAS 2017 polygon-derived cell mapping; SHA256 f1f3b7a0d531ec22397dbaa44bd56f85c579371359e702199d9993fb30c8d68f",
    "bronze_raw_path": BRONZE_RAW_ROOT,
    "legacy_utc_baseline_reconciliation": "informational_only_expected_differences_after_cairo_calendar_cutover",
    "legacy_utc_baseline_max_abs_differences": legacy_utc_baseline_differences,
    "validation_status": "passed",
    "generated_at_utc": generated_utc.isoformat(),
    "generated_at_cairo": generated_utc.astimezone(cairo_zone).isoformat(),
}
dbutils.fs.mkdirs(SILVER_ROOT + "/_metadata")
dbutils.fs.put(
    SILVER_ROOT + "/_metadata/manifest.json",
    json.dumps(manifest, ensure_ascii=False, indent=2),
    True,
)
dbutils.notebook.exit(
    json.dumps(
        {
            "status": "silver_published",
            "path": SILVER_PATH,
            "rows": 324,
            "bronze_raw_files": 12,
            "hourly_records": 565 * 8760,
            "reporting_timezone": REPORTING_TIMEZONE,
            "legacy_utc_baseline_max_abs_differences": legacy_utc_baseline_differences,
            "validation_status": "passed",
        },
        ensure_ascii=False,
    )
)
