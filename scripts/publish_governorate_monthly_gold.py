# Databricks notebook source
# EAQI Gold Analytics: monthly governorate PM2.5 Star Schema
# Databricks Serverless + PySpark DataFrame API + Delta Lake + Unity Catalog.
# This notebook publishes monthly PM2.5 Analytics only. General hourly concentration Analytics and ML are out of scope; AQI monitoring is a separate Gold domain.
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from pyspark.sql import functions as F
from pyspark.sql.window import Window

SILVER_MONTHLY_PATH = "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi/analytics/cams_global_pm25_monthly/v1/monthly_governorate_pm25"
GOLD_ROOT = "abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/analytics/governorate_pollution_monthly/v1"
FACT_PATH = f"{GOLD_ROOT}/facts/fact_governorate_air_quality_monthly"
DIM_ROOT = f"{GOLD_ROOT}/dimensions"
RANKING_PATH = f"{GOLD_ROOT}/views/vw_governorate_pollution_ranking_12m"
MANIFEST_PATH = f"{GOLD_ROOT}/_metadata/manifest.json"

spark.conf.set("spark.sql.session.timeZone", "UTC")
spark.conf.set("spark.sql.shuffle.partitions", "8")

# Idempotent publication: each Delta target is replaced atomically at table level.
# Delta transaction history remains available for time travel and rollback.
# Read and validate the source entirely with PySpark (no pandas or PostgreSQL dependency).
raw = (
    spark.read.format("delta")
    .load(SILVER_MONTHLY_PATH)
    .withColumn("month_start_date", F.to_date("month_start_date"))
    .withColumn("governorate_code", F.col("governorate_code").cast("string"))
)
required = {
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
}
missing = sorted(required - set(raw.columns))
if missing:
    raise ValueError(f"Silver Delta source is missing required columns: {missing}")

source_count = raw.count()
if source_count != 324:
    raise ValueError(f"Expected 324 monthly fact rows, received {source_count}")
duplicate_grains = (
    raw.groupBy("governorate_code", "month_start_date", "metric_code", "source_code")
    .count()
    .filter(F.col("count") != 1)
    .count()
)
if duplicate_grains:
    raise ValueError(
        f"Duplicate rows at the declared monthly fact grain: {duplicate_grains}"
    )
if (
    raw.select(F.countDistinct("governorate_code").alias("n")).first()["n"] != 27
    or raw.select(F.countDistinct("month_start_date").alias("n")).first()["n"] != 12
):
    raise ValueError("Expected exactly 27 governorates and 12 complete months")

invalid_source_rows = raw.filter(
    (F.col("temporal_coverage_pct") < 95)
    | (F.col("spatial_coverage_pct") < 95)
    | (
        F.abs(
            F.col("average_value")
            - F.col("sum_daily_average_value") / F.col("valid_day_count")
        )
        > 0.0001
    )
    | (F.col("min_value") > F.col("average_value"))
    | (F.col("average_value") > F.col("max_value"))
    | (F.col("min_value") < 0)
    | F.col("month_start_date").isNull()
).count()
if invalid_source_rows:
    raise ValueError(f"Source validation failed for {invalid_source_rows} rows")

# Dimensions: month-level date dimension; no time/hour dimension.
dim_date = (
    raw.select("month_start_date")
    .distinct()
    .withColumn("date_key", F.date_format("month_start_date", "yyyyMMdd").cast("int"))
    .withColumn("month_end_date", F.last_day("month_start_date"))
    .withColumn("year_number", F.year("month_start_date").cast("smallint"))
    .withColumn("quarter_number", F.quarter("month_start_date").cast("smallint"))
    .withColumn("month_number", F.month("month_start_date").cast("smallint"))
    .withColumn("year_month", F.date_format("month_start_date", "yyyy-MM"))
    .select(
        "date_key",
        "month_start_date",
        "month_end_date",
        "year_number",
        "quarter_number",
        "month_number",
        "year_month",
    )
)
# governorate_key is INT in the fact, the ranking view and the Unity Catalog
# contract. Cast explicitly so an untyped Silver source cannot silently change
# the conformed dimension key to STRING (audit EAQI-012).
dim_governorate = (
    raw.select(
        F.col("governorate_key").cast("int").alias("governorate_key"),
        "governorate_code",
        "name_en",
        "name_ar",
    )
    .distinct()
    .withColumn("region_name", F.lit(None).cast("string"))
    .withColumn("is_active", F.lit(True))
    .select(
        "governorate_key",
        "governorate_code",
        "name_en",
        "name_ar",
        "region_name",
        "is_active",
    )
)
if dim_governorate.filter(F.col("governorate_key").isNull()).count():
    raise ValueError(
        "dim_governorate contains governorate_key values that are not valid integers"
    )
dim_metric = spark.createDataFrame(
    [(1, "PM25", "PM2.5", "Particulate Matter", "μg/m³")],
    ["metric_key", "metric_code", "metric_name", "pollutant_group", "canonical_unit"],
)
dim_data_source = spark.createDataFrame(
    [
        (
            1,
            "open_meteo_cams_global",
            "Open-Meteo CAMS Global",
            "Open-Meteo / Copernicus CAMS Global",
            "model_output",
            "Atmospheric model output; not ground observation or regulatory-certified data",
            45.0,
            "https://open-meteo.com/en/docs/air-quality-api",
        )
    ],
    [
        "source_key",
        "source_code",
        "source_name",
        "provider",
        "source_type",
        "source_quality_tier",
        "spatial_resolution_km",
        "source_uri",
    ],
)

fact = raw.join(
    dim_date.select("date_key", "month_start_date"), "month_start_date", "inner"
).select(
    "date_key",
    F.col("governorate_key").cast("int").alias("governorate_key"),
    F.lit(1).cast("smallint").alias("metric_key"),
    F.lit(1).cast("smallint").alias("source_key"),
    F.col("sum_daily_average_value")
    .cast("decimal(20,8)")
    .alias("sum_daily_average_value"),
    F.col("average_value").cast("decimal(14,8)").alias("average_value"),
    F.col("min_value").cast("decimal(14,8)").alias("min_value"),
    F.col("max_value").cast("decimal(14,8)").alias("max_value"),
    F.col("valid_day_count").cast("smallint").alias("valid_day_count"),
    F.col("expected_day_count").cast("smallint").alias("expected_day_count"),
    F.col("temporal_coverage_pct").cast("decimal(7,4)").alias("temporal_coverage_pct"),
    F.col("grid_cell_count").cast("int").alias("grid_cell_count"),
    F.col("expected_grid_cell_count").cast("int").alias("expected_grid_cell_count"),
    F.col("spatial_coverage_pct").cast("decimal(7,4)").alias("spatial_coverage_pct"),
)

# Ranking is computed from the published monthly fact, not stored in the fact table.
f = fact.alias("f")
d = dim_date.alias("d")
g = dim_governorate.alias("g")
joined_fact = f.join(d, F.col("f.date_key") == F.col("d.date_key")).select(
    F.col("f.governorate_key").alias("governorate_key"),
    F.col("f.date_key").alias("date_key"),
    F.col("f.sum_daily_average_value").alias("sum_daily_average_value"),
    F.col("f.valid_day_count").alias("valid_day_count"),
    F.col("f.expected_day_count").alias("expected_day_count"),
    F.col("f.temporal_coverage_pct").alias("temporal_coverage_pct"),
    F.col("f.spatial_coverage_pct").alias("spatial_coverage_pct"),
)
eligible = (
    joined_fact.groupBy("governorate_key")
    .agg(
        (F.sum("sum_daily_average_value") / F.sum("valid_day_count")).alias(
            "pm25_average_12m"
        ),
        F.countDistinct("date_key").alias("months_present"),
        F.min("temporal_coverage_pct").alias("min_monthly_temporal_coverage_pct"),
        F.min("spatial_coverage_pct").alias("min_monthly_spatial_coverage_pct"),
        F.sum("valid_day_count").alias("valid_days"),
        F.sum("expected_day_count").alias("expected_days"),
    )
    .filter(
        (F.col("months_present") == 12)
        & (F.col("min_monthly_temporal_coverage_pct") >= 95)
        & (F.col("min_monthly_spatial_coverage_pct") >= 95)
    )
)
rank_window = Window.orderBy(F.col("pm25_average_12m").desc())
ranking = (
    eligible.join(g, "governorate_key")
    .withColumn("pollution_rank", F.rank().over(rank_window))
    .withColumn("pm25_average_12m_ugm3", F.round("pm25_average_12m", 3))
    .withColumn(
        "temporal_coverage_pct",
        F.round(100 * F.col("valid_days") / F.col("expected_days"), 2),
    )
    .select(
        "pollution_rank",
        "governorate_key",
        "governorate_code",
        "name_en",
        "name_ar",
        "pm25_average_12m_ugm3",
        "temporal_coverage_pct",
        "months_present",
        "min_monthly_temporal_coverage_pct",
        "min_monthly_spatial_coverage_pct",
    )
    .orderBy("pollution_rank", "name_en")
)


# Persist the four dimensions, one fact, and ranking as Delta.
# OVERWRITE is intentional: this is a complete 12-month snapshot, not an incremental batch.
# It makes retries idempotent and prevents duplicate facts/dimensions after a failed run.
def write_delta_snapshot(frame, target_path):
    (
        frame.write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .save(target_path)
    )


dimension_frames = {
    "dim_date": dim_date,
    "dim_governorate": dim_governorate,
    "dim_metric": dim_metric,
    "dim_data_source": dim_data_source,
}
for name, frame in dimension_frames.items():
    write_delta_snapshot(frame, f"{DIM_ROOT}/{name}")

write_delta_snapshot(fact, FACT_PATH)
write_delta_snapshot(ranking, RANKING_PATH)

# Register the physical Delta datasets in Unity Catalog for governed discovery.
# No standalone Hive Metastore/Thrift Server is introduced.
UC_CATALOG = "eaqi_databricks_workspace"
UC_SCHEMA = "default"
table_locations = {
    **{f"eaqi_{name}": f"{DIM_ROOT}/{name}" for name in dimension_frames},
    "eaqi_fact_governorate_air_quality_monthly": FACT_PATH,
    "eaqi_vw_governorate_pollution_ranking_12m": RANKING_PATH,
}
for table_name, location in table_locations.items():
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS {UC_CATALOG}.{UC_SCHEMA}.{table_name} "
        f"USING DELTA LOCATION '{location}'"
    )

# Path-based overwrites do not refresh Unity Catalog metadata for existing
# external tables, so the catalog drifts from the Delta log (audit EAQI-011).
# Re-sync after every publication and record the outcome in the manifest.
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

# Read-after-write validation from the actual Delta destinations.
persisted_fact = spark.read.format("delta").load(FACT_PATH)
persisted_ranking = spark.read.format("delta").load(RANKING_PATH)
counts = {
    "fact_rows": persisted_fact.count(),
    "dim_date_rows": spark.read.format("delta").load(f"{DIM_ROOT}/dim_date").count(),
    "dim_governorate_rows": spark.read.format("delta")
    .load(f"{DIM_ROOT}/dim_governorate")
    .count(),
    "dim_metric_rows": spark.read.format("delta")
    .load(f"{DIM_ROOT}/dim_metric")
    .count(),
    "dim_data_source_rows": spark.read.format("delta")
    .load(f"{DIM_ROOT}/dim_data_source")
    .count(),
    "ranking_rows": persisted_ranking.count(),
}
if counts != {
    "fact_rows": 324,
    "dim_date_rows": 12,
    "dim_governorate_rows": 27,
    "dim_metric_rows": 1,
    "dim_data_source_rows": 1,
    "ranking_rows": 27,
}:
    raise RuntimeError(f"Gold read-after-write row-count validation failed: {counts}")
grain_duplicates = (
    persisted_fact.groupBy("date_key", "governorate_key", "metric_key", "source_key")
    .count()
    .filter(F.col("count") != 1)
    .count()
)
invalid = persisted_fact.filter(
    F.col("date_key").isNull()
    | F.col("governorate_key").isNull()
    | (F.col("average_value") < 0)
    | (F.col("min_value") > F.col("average_value"))
    | (F.col("average_value") > F.col("max_value"))
    | (F.col("temporal_coverage_pct") < 95)
    | (F.col("spatial_coverage_pct") < 95)
).count()
if grain_duplicates or invalid:
    raise RuntimeError(
        f"Gold fact quality validation failed: duplicate_grains={grain_duplicates}, invalid_rows={invalid}"
    )

top_rows = [
    r.asDict(recursive=True)
    for r in persisted_ranking.orderBy("pollution_rank").collect()
]
manifest = {
    "dataset": "eaqi_analytics_cams_global_pm25_monthly_v1",
    "layer": "gold",
    "domain": "analytics_only",
    "grain": "month x governorate x metric x source",
    "period_start": "2025-12-01",
    "period_end": "2026-11-30",
    "current_incomplete_month_excluded": True,
    "format": "delta",
    "gold_root": GOLD_ROOT,
    "fact_path": FACT_PATH,
    "dimensions": {
        name: f"{DIM_ROOT}/{name}"
        for name in ["dim_date", "dim_governorate", "dim_metric", "dim_data_source"]
    },
    "ranking_path": RANKING_PATH,
    "unity_catalog": {
        "catalog": UC_CATALOG,
        "schema": UC_SCHEMA,
        "tables": sorted(table_locations),
        "metadata_sync": uc_metadata_sync,
    },
    "counts": counts,
    "duplicate_fact_grains": grain_duplicates,
    "invalid_fact_rows": invalid,
    "coverage_thresholds": {"temporal_pct_min": 95, "spatial_pct_min": 95},
    "source": {
        "code": "open_meteo_cams_global",
        "type": "model_output",
        "model": "CAMS Global",
        "native_temporal_resolution_seconds": 10800,
        "api_requested_temporal_resolution_seconds": 3600,
        "api_output_semantics": "Hourly API values are interpolated from the native 3-hour model cadence; they are not independent hourly model analyses.",
        "spatial_resolution_km": 45,
        "unit": "μg/m³",
        "caveat": "Atmospheric model output; not ground observation or regulatory-certified station data.",
    },
    "spatial_method": "CAPMAS 2017 governorate polygons; CAMS 0.4-degree grid-centre inclusion; exact latitude-band area weight sin(lat+0.2)-sin(lat-0.2) in radians.",
    "aggregation_method": "UTC hourly source instants -> Africa/Cairo local calendar days -> per-cell daily means requiring >=95% of expected local-day hours -> daily area-weighted governorate means requiring >=95% spatial coverage -> monthly means; 12-month mean is day-weighted.",
    "ranking": top_rows,
    "ml_status": "parked",
    "reporting_timezone": "Africa/Cairo",
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "generated_at_cairo": datetime.now(timezone.utc)
    .astimezone(ZoneInfo("Africa/Cairo"))
    .isoformat(),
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
            "top_5": top_rows[:5],
        },
        ensure_ascii=False,
        default=str,
    )
)
