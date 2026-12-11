# Databricks notebook source
# Read-only ML source-readiness profile. Does not write to Silver or Gold.
import json
from pyspark.sql import functions as F

SILVER_ROOT = "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi"
DATASETS = ["air_quality", "weather", "openaq_measurements"]


def scalar_rows(df):
    return [r.asDict(recursive=True) for r in df.collect()]


report = {
    "profile_version": "1.0",
    "purpose": "read_only_ml_source_readiness",
    "datasets": {},
}

for name in DATASETS:
    df = spark.read.parquet(f"{SILVER_ROOT}/{name}")
    cols = set(df.columns)
    base = {
        "row_count": df.count(),
        "columns": df.columns,
    }
    if "record_id" in cols:
        base["null_record_id"] = df.filter(F.col("record_id").isNull()).count()
        base["distinct_record_id"] = df.select("record_id").distinct().count()
    if "governorate" in cols:
        base["null_governorate"] = df.filter(F.col("governorate").isNull()).count()
        base["governorate_coverage"] = scalar_rows(
            df.groupBy("governorate")
            .agg(F.count("*").alias("rows"))
            .orderBy(F.desc("rows"), "governorate")
        )
    if "event_time" in cols:
        base["event_time_nulls"] = df.filter(F.col("event_time").isNull()).count()
        base["event_time_bounds_utc"] = scalar_rows(
            df.agg(
                F.min("event_time").alias("min_utc"),
                F.max("event_time").alias("max_utc"),
            )
        )
    if "retrieval_mode" in cols:
        base["retrieval_modes"] = scalar_rows(
            df.groupBy("retrieval_mode").count().orderBy(F.desc("count"))
        )
    if "source_type" in cols:
        base["source_types"] = scalar_rows(
            df.groupBy("source_type").count().orderBy(F.desc("count"))
        )
    if "source" in cols:
        base["sources"] = scalar_rows(
            df.groupBy("source").count().orderBy(F.desc("count"))
        )
    if "metadata" in cols:
        metadata = df.select(
            F.col("metadata").getItem("provider_model").alias("provider_model"),
            F.col("metadata")
            .getItem("provider_run_initialisation_utc")
            .alias("provider_run_initialisation_utc"),
            F.col("metadata")
            .getItem("provider_run_available_at_utc")
            .alias("provider_run_available_at_utc"),
            F.col("metadata")
            .getItem("provider_data_end_time_utc")
            .alias("provider_data_end_time_utc"),
            F.col("metadata")
            .getItem("interpolation_semantics")
            .alias("interpolation_semantics"),
            F.col("metadata")
            .getItem("native_model_interval_seconds")
            .alias("native_model_interval_seconds"),
            F.col("metadata")
            .getItem("requested_forecast_days")
            .alias("requested_forecast_days"),
        )
        base["provider_metadata_distinct"] = scalar_rows(metadata.distinct().limit(100))
    if "data" in cols and name == "air_quality":
        aqi = df.select(
            "record_id",
            "governorate",
            "event_time",
            "retrieval_mode",
            "source_type",
            F.col("data").getItem("us_aqi").cast("double").alias("us_aqi"),
            F.col("data").getItem("pm2_5").cast("double").alias("pm2_5"),
            F.col("data").getItem("pm10").cast("double").alias("pm10"),
        )
        base["aqi_rows"] = aqi.filter(F.col("us_aqi").isNotNull()).count()
        base["aqi_null_rows"] = aqi.filter(F.col("us_aqi").isNull()).count()
        base["aqi_value_bounds"] = scalar_rows(
            aqi.agg(
                F.min("us_aqi").alias("min_us_aqi"),
                F.max("us_aqi").alias("max_us_aqi"),
                F.min("pm2_5").alias("min_pm2_5"),
                F.max("pm2_5").alias("max_pm2_5"),
            )
        )
        local = aqi.withColumn(
            "local_ts", F.from_utc_timestamp("event_time", "Africa/Cairo")
        )
        local = local.withColumn("local_date", F.to_date("local_ts")).withColumn(
            "local_hour", F.hour("local_ts")
        )
        local = local.withColumn(
            "period_code",
            F.when(F.col("local_hour") < 8, "00_08")
            .when(F.col("local_hour") < 16, "08_16")
            .otherwise("16_24"),
        )
        local = local.withColumn(
            "hour_slot", F.date_format("local_ts", "yyyy-MM-dd HH:00:00")
        )
        base["aqi_daily_period_coverage"] = scalar_rows(
            local.filter(F.col("us_aqi").isNotNull())
            .groupBy("governorate", "local_date", "period_code")
            .agg(
                F.count("*").alias("rows"),
                F.countDistinct("hour_slot").alias("distinct_hour_slots"),
                F.min("local_ts").alias("first_local_ts"),
                F.max("local_ts").alias("last_local_ts"),
                F.max("us_aqi").alias("period_max_us_aqi"),
                F.avg("us_aqi").alias("period_mean_us_aqi"),
                F.sum(F.when(F.col("pm2_5").isNotNull(), 1).otherwise(0)).alias(
                    "pm25_non_null_rows"
                ),
            )
            .orderBy("local_date", "governorate", "period_code")
        )
        base["aqi_retrieval_by_governorate"] = scalar_rows(
            aqi.groupBy("governorate", "retrieval_mode", "source_type")
            .agg(
                F.count("*").alias("rows"),
                F.min("event_time").alias("min_event"),
                F.max("event_time").alias("max_event"),
            )
            .orderBy("governorate", "retrieval_mode")
        )
        base["aqi_duplicate_record_ids"] = (
            df.count() - df.select("record_id").distinct().count()
        )
        base["aqi_duplicate_governorate_hour"] = (
            aqi.groupBy("governorate", "event_time")
            .count()
            .filter(F.col("count") > 1)
            .count()
        )
    if "data" in cols and name == "weather":
        weather = df.select(
            "governorate",
            "event_time",
            "retrieval_mode",
            F.col("data")
            .getItem("temperature_2m")
            .cast("double")
            .alias("temperature_2m"),
            F.col("data")
            .getItem("relative_humidity_2m")
            .cast("double")
            .alias("relative_humidity_2m"),
            F.col("data")
            .getItem("wind_speed_10m")
            .cast("double")
            .alias("wind_speed_10m"),
            F.col("data")
            .getItem("precipitation")
            .cast("double")
            .alias("precipitation"),
        )
        base["weather_feature_nulls"] = scalar_rows(
            weather.agg(
                *[
                    F.sum(F.when(F.col(c).isNull(), 1).otherwise(0)).alias(c)
                    for c in [
                        "temperature_2m",
                        "relative_humidity_2m",
                        "wind_speed_10m",
                        "precipitation",
                    ]
                ]
            )
        )
        base["weather_retrieval_by_governorate"] = scalar_rows(
            weather.groupBy("governorate", "retrieval_mode")
            .agg(
                F.count("*").alias("rows"),
                F.min("event_time").alias("min_event"),
                F.max("event_time").alias("max_event"),
            )
            .orderBy("governorate", "retrieval_mode")
        )
    if "data" in cols and name == "openaq_measurements":
        base["openaq_parameter_counts"] = scalar_rows(
            df.groupBy(F.col("data").getItem("pollutant").alias("pollutant"))
            .agg(
                F.count("*").alias("rows"),
                F.countDistinct("governorate").alias("governorates"),
            )
            .orderBy(F.desc("rows"))
        )
    report["datasets"][name] = base

print(json.dumps(report, default=str, ensure_ascii=False))
dbutils.notebook.exit(json.dumps(report, default=str, ensure_ascii=False))
