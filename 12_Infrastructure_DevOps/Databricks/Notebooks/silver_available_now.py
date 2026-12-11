# ruff: noqa: F821  # spark and dbutils are injected by Databricks notebooks.
# Databricks notebook source
# EAQI Silver Serverless AvailableNow: validate and persist Bronze occurrences.
# Canonical source for /Shared/eaqi/notebooks/silver_available_now.
import json
import os
import sys

from pyspark.sql import functions as F

SPARK_ROOT = "/Workspace/Shared/eaqi/spark"
SHARED_ROOT = os.path.dirname(SPARK_ROOT)
for _path in (SHARED_ROOT, SPARK_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

BRONZE_URI = "abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi"
SILVER_URI = "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi"
QUARANTINE_URI = (
    "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi/quarantine"
)
# New checkpoint: the previous watermark was incorrectly driven by future
# forecast event timestamps. Never reuse that state after changing dedupe_time.
CHECKPOINT_URI = (
    "abfss://checkpoints@egypthairqualitylake.dfs.core.windows.net/"
    "eaqi/silver_ingestion_clock_v2"
)
SILVER_REBASE_MARKER = (
    "abfss://silver@egypthairqualitylake.dfs.core.windows.net/"
    "eaqi/_metadata/silver_ingestion_clock_v2_rebase.json"
)
SILVER_REBASE_ARCHIVE_ROOT = (
    "abfss://silver@egypthairqualitylake.dfs.core.windows.net/"
    "eaqi/_archive/silver_ingestion_clock_v2_20261211"
)

os.environ.update(
    {
        "BRONZE_BASE_URI": BRONZE_URI,
        "SILVER_BASE_URI": SILVER_URI,
        "QUARANTINE_BASE_URI": QUARANTINE_URI,
        "CHECKPOINT_BASE_URI": CHECKPOINT_URI,
        "SILVER_TRIGGER_MODE": "available_now",
        "SILVER_PUBLISH_NOTIFICATIONS": "false",
        "SILVER_WATERMARK_DELAY": "48 hours",
    }
)

# Spark Serverless runs on Spark Connect; use the notebook filesystem API.
from spark.storage import configure_dbutils  # noqa: E402

configure_dbutils(dbutils)

from silver import ingestion as silver_ingestion  # noqa: E402

# Explicitly inject cloud destinations into the driver module. The foreachBatch
# closure captures these destinations for Spark Connect worker processes.
silver_ingestion.BRONZE_BASE_PATH = BRONZE_URI
silver_ingestion.SILVER_BASE_PATH = SILVER_URI
silver_ingestion.QUARANTINE_BASE_PATH = QUARANTINE_URI
silver_ingestion.CHECKPOINT_BASE_PATH = CHECKPOINT_URI


def _is_not_found_error(exc):
    message = str(exc).lower()
    return any(
        token in message
        for token in (
            "filenotfound",
            "path_not_found",
            "path does not exist",
            "statuscode=404",
            "resource not found",
        )
    )


def _path_exists(path):
    try:
        dbutils.fs.ls(path)
        return True
    except Exception as exc:
        if _is_not_found_error(exc):
            return False
        raise


def rebase_silver_outputs_once():
    """Archive Silver written with the old event-time watermark exactly once."""
    try:
        marker = json.loads(dbutils.fs.head(SILVER_REBASE_MARKER))
        return {"status": "already_completed", "marker": marker}
    except Exception as exc:
        if not _is_not_found_error(exc):
            raise

    dbutils.fs.mkdirs(SILVER_REBASE_ARCHIVE_ROOT)
    dbutils.fs.mkdirs(f"{SILVER_REBASE_ARCHIVE_ROOT}/quarantine")
    archived = []

    for dataset in ("air_quality", "openaq_measurements", "weather"):
        paths = (
            (f"{SILVER_URI}/{dataset}", f"{SILVER_REBASE_ARCHIVE_ROOT}/{dataset}"),
            (
                f"{QUARANTINE_URI}/{dataset}",
                f"{SILVER_REBASE_ARCHIVE_ROOT}/quarantine/{dataset}",
            ),
        )
        for source_path, archive_path in paths:
            if _path_exists(archive_path):
                archived.append(
                    {"source": source_path, "archive": archive_path, "status": "already_archived"}
                )
            elif _path_exists(source_path):
                dbutils.fs.mv(source_path, archive_path, True)
                archived.append(
                    {"source": source_path, "archive": archive_path, "status": "archived"}
                )
            else:
                archived.append(
                    {"source": source_path, "archive": archive_path, "status": "not_present"}
                )

    marker = {
        "status": "completed",
        "reason": "reset Silver outputs after correcting the streaming watermark clock",
        "checkpoint_uri": CHECKPOINT_URI,
        "archive_root": SILVER_REBASE_ARCHIVE_ROOT,
        "archived_paths": archived,
    }
    dbutils.fs.mkdirs(f"{SILVER_URI}/_metadata")
    dbutils.fs.put(
        SILVER_REBASE_MARKER,
        json.dumps(marker, ensure_ascii=False, default=str, indent=2),
        True,
    )
    return marker


def summarize_recent_path(root_uri, dataset, *, quarantine=False):
    """Return a small source/freshness summary for the last three ingestion days."""
    path = f"{root_uri.rstrip('/')}/{dataset}"
    try:
        frame = spark.read.parquet(path)
        if "ingestion_date" in frame.columns:
            frame = frame.filter(
                F.col("ingestion_date") >= F.date_sub(F.current_date(), 3)
            )

        if "raw_value" in frame.columns:
            frame = (
                frame.withColumn(
                    "source",
                    F.get_json_object(F.col("raw_value"), "$.source"),
                )
                .withColumn(
                    "governorate",
                    F.get_json_object(F.col("raw_value"), "$.governorate"),
                )
                .withColumn(
                    "retrieved_at_utc",
                    F.to_timestamp(
                        F.get_json_object(
                            F.col("raw_value"),
                            "$.metadata.retrieved_at_utc",
                        )
                    ),
                )
            )
        elif "retrieved_at_utc" in frame.columns:
            frame = frame.withColumn(
                "retrieved_at_utc", F.to_timestamp(F.col("retrieved_at_utc"))
            )

        rows = frame.count()
        if "source" in frame.columns:
            grouped = (
                frame.groupBy("source")
                .agg(
                    F.count("*").alias("rows"),
                    F.min("retrieved_at_utc").alias("earliest_retrieval_utc"),
                    F.max("retrieved_at_utc").alias("latest_retrieval_utc"),
                )
                .orderBy("source")
                .collect()
            )
            by_source = [row.asDict(recursive=True) for row in grouped]
        else:
            by_source = []

        if "governorate" in frame.columns and "retrieved_at_utc" in frame.columns:
            governorate_rows = (
                frame.groupBy("governorate")
                .agg(
                    F.count("*").alias("rows"),
                    F.max("retrieved_at_utc").alias("latest_retrieval_utc"),
                )
                .orderBy("governorate")
                .collect()
            )
            by_governorate = [
                row.asDict(recursive=True) for row in governorate_rows
            ]
        else:
            by_governorate = []

        validation_errors = []
        if quarantine and "validation_errors" in frame.columns:
            validation_errors = [
                row.asDict(recursive=True)
                for row in frame.groupBy("validation_errors")
                .count()
                .orderBy(F.desc("count"))
                .limit(20)
                .collect()
            ]

        return {
            "path": path,
            "recent_rows_last_3_days": rows,
            "by_source": by_source,
            "by_governorate": by_governorate,
            "top_validation_errors": validation_errors,
            "columns": frame.columns,
        }
    except Exception as exc:
        return {
            "path": path,
            "read_error": f"{type(exc).__name__}: {exc}",
        }


def lake_diagnostics():
    result = {}
    for dataset in ("air_quality", "openaq_measurements", "weather"):
        result[dataset] = {
            "bronze": summarize_recent_path(BRONZE_URI, dataset),
            "silver": summarize_recent_path(SILVER_URI, dataset),
            "quarantine": summarize_recent_path(
                QUARANTINE_URI, dataset, quarantine=True
            ),
        }
    return result


print("Silver Bronze source:", silver_ingestion.BRONZE_BASE_PATH)
print("Silver output:", silver_ingestion.SILVER_BASE_PATH)
print("Silver quarantine:", silver_ingestion.QUARANTINE_BASE_PATH)
print("Silver checkpoint:", silver_ingestion.CHECKPOINT_BASE_PATH)

rebase_result = rebase_silver_outputs_once()
print(
    "SILVER_REBASE_RESULT "
    + json.dumps(rebase_result, ensure_ascii=False, default=str)
)

before = lake_diagnostics()
print(
    "SILVER_LAKE_DIAGNOSTICS_BEFORE "
    + json.dumps(before, ensure_ascii=False, default=str)
)

pipeline_summary = silver_ingestion.main(stop_spark=False)
after = lake_diagnostics()
result = {
    "status": "success",
    "before": before,
    "pipeline": pipeline_summary,
    "after": after,
}
result_json = json.dumps(result, ensure_ascii=False, default=str)
print("SILVER_AVAILABLE_NOW_RESULT " + result_json)
dbutils.notebook.exit(result_json)
