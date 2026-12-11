# Databricks notebook source
# Read-only profile of the successfully replayed Silver ML source snapshots.
# No writes to any lake layer.
import json
from pyspark.sql import functions as F

spark.conf.set("spark.sql.session.timeZone", "UTC")
ROOT = "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi/ml_source_replay_v1/run_id=bronze_replay_20261209_v1"


def load(ds):
    return spark.read.parquet(f"{ROOT}/{ds}/accepted")


aq = load("air_quality")
wx = load("weather")
op = load("openaq_measurements")


def rows(df):
    return [r.asDict(recursive=True) for r in df.collect()]


report = {
    "audit": "silver_ml_replay_temporal_profile",
    "read_only": True,
    "silver_replay_root": ROOT,
    "air_quality": {},
    "weather": {},
    "openaq": {},
}

for name, df in [("air_quality", aq), ("weather", wx)]:
    x = (
        df.withColumn(
            "event_local_ts", F.from_utc_timestamp("event_time_utc", "Africa/Cairo")
        )
        .withColumn("local_date", F.to_date("event_local_ts"))
        .withColumn("local_hour", F.hour("event_local_ts"))
        .withColumn(
            "period",
            F.when(F.col("local_hour") < 8, "00_08")
            .when(F.col("local_hour") < 16, "08_16")
            .otherwise("16_24"),
        )
        .withColumn(
            "hours_from_retrieval",
            (
                F.col("event_time_utc").cast("long")
                - F.col("retrieved_at_utc").cast("long")
            )
            / 3600.0,
        )
    )
    report[name] = {
        "rows": x.count(),
        "distinct_governorates": x.select("governorate").distinct().count(),
        "distinct_event_hours": x.select("event_time_utc").distinct().count(),
        "distinct_extraction_runs": x.select("extraction_run_ref").distinct().count(),
        "retrieval_run_distribution": rows(
            x.groupBy("extraction_run_ref")
            .agg(
                F.count("*").alias("rows"),
                F.min("retrieved_at_utc").alias("first_retrieved_utc"),
                F.max("retrieved_at_utc").alias("last_retrieved_utc"),
                F.min("event_time_utc").alias("min_valid_time_utc"),
                F.max("event_time_utc").alias("max_valid_time_utc"),
            )
            .orderBy("first_retrieved_utc")
        ),
        "local_date_period_coverage": rows(
            x.groupBy("local_date", "period")
            .agg(
                F.count("*").alias("rows"),
                F.countDistinct("governorate").alias("governorates"),
                F.countDistinct("event_time_utc").alias("distinct_utc_hours"),
            )
            .orderBy("local_date", "period")
        ),
        "versions_per_governorate_valid_hour": rows(
            x.groupBy("governorate", "event_time_utc")
            .agg(
                F.count("*").alias("snapshot_rows"),
                F.countDistinct("extraction_run_ref").alias("extraction_runs"),
                F.countDistinct("response_content_sha256").alias("response_hashes"),
            )
            .groupBy("snapshot_rows", "extraction_runs", "response_hashes")
            .count()
            .orderBy("snapshot_rows")
        ),
        "native_interval_metadata": rows(
            x.groupBy("native_model_interval_seconds")
            .count()
            .orderBy("native_model_interval_seconds")
        ),
        "forecast_age_hours": rows(
            x.agg(
                F.min("hours_from_retrieval").alias("min_hours_from_retrieval"),
                F.expr("percentile_approx(hours_from_retrieval, 0.5)").alias(
                    "median_hours_from_retrieval"
                ),
                F.max("hours_from_retrieval").alias("max_hours_from_retrieval"),
            )
        ),
        "aqi_value_counts": rows(
            x.agg(
                F.count(F.expr("try_cast(data['us_aqi'] as double)")).alias(
                    "nonnull_us_aqi"
                ),
                F.count(F.expr("try_cast(data['pm2_5'] as double)")).alias(
                    "nonnull_pm25"
                ),
                F.min(F.expr("try_cast(data['us_aqi'] as double)")).alias("min_us_aqi"),
                F.max(F.expr("try_cast(data['us_aqi'] as double)")).alias("max_us_aqi"),
                F.min(F.expr("try_cast(data['pm2_5'] as double)")).alias("min_pm25"),
                F.max(F.expr("try_cast(data['pm2_5'] as double)")).alias("max_pm25"),
            )
        )
        if name == "air_quality"
        else {},
    }

report["openaq"] = {
    "rows": op.count(),
    "governorates": rows(op.groupBy("governorate").count().orderBy("governorate")),
    "source_months": rows(
        op.groupBy(F.date_format("event_time_utc", "yyyy-MM").alias("month"))
        .count()
        .orderBy("month")
    ),
    "pollutants": rows(
        op.groupBy(
            F.col("data").getItem("pollutant").alias("pollutant"),
            F.col("data").getItem("unit").alias("unit"),
        )
        .count()
        .orderBy("pollutant", "unit")
    ),
    "measurement_values": rows(
        op.agg(
            F.min(F.expr("try_cast(data['value'] as double)")).alias("min_value"),
            F.max(F.expr("try_cast(data['value'] as double)")).alias("max_value"),
            F.count(F.expr("try_cast(data['value'] as double)")).alias(
                "numeric_values"
            ),
        )
    ),
}

payload = json.dumps(report, default=str, ensure_ascii=False)
print("SILVER_ML_TEMPORAL_PROFILE=" + payload)
dbutils.notebook.exit(payload)
