# Databricks notebook source
# Export a compact AQI consumer snapshot from validated Delta Gold.
import json
from datetime import datetime
from zoneinfo import ZoneInfo

GOLD_ROOT = (
    "abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/monitoring/aqi/v1"
)
FACT_PATH = f"{GOLD_ROOT}/facts/fact_governorate_aqi_hourly"
CURRENT_PATH = f"{GOLD_ROOT}/views/vw_governorate_aqi_current"
FORECAST_PATH = f"{GOLD_ROOT}/views/vw_governorate_aqi_forecast_48h"
MANIFEST_PATH = f"{GOLD_ROOT}/_metadata/manifest.json"

manifest = json.loads(dbutils.fs.head(MANIFEST_PATH, 1_000_000))
if manifest.get("validation_status") != "passed":
    raise RuntimeError("AQI Gold manifest is not marked as validated.")
source_age_at_publish = manifest.get("source_retrieval_age_minutes")
freshness_limit = float(manifest.get("source_freshness_threshold_minutes") or 180)
reporting_timezone = manifest.get("reporting_timezone", "Africa/Cairo")
earliest_retrieval_cairo = manifest.get("earliest_retrieval_cairo") or manifest.get(
    "latest_retrieval_cairo"
)
if source_age_at_publish is None or earliest_retrieval_cairo is None:
    raise RuntimeError(
        "Refusing to export AQI Gold: manifest is missing its source freshness evidence."
    )
earliest_retrieval = datetime.fromisoformat(
    str(earliest_retrieval_cairo).replace("Z", "+00:00")
)
if earliest_retrieval.tzinfo is None:
    earliest_retrieval = earliest_retrieval.replace(tzinfo=ZoneInfo(reporting_timezone))
freshness_checked_at = datetime.now(ZoneInfo(reporting_timezone))
source_age_at_export = (
    freshness_checked_at - earliest_retrieval
).total_seconds() / 60.0
if source_age_at_export < -5 or source_age_at_export > freshness_limit:
    raise RuntimeError(
        "Refusing to export stale/future AQI Gold: oldest governorate retrieval "
        f"is {source_age_at_export:.1f} minutes from the export clock "
        f"(allowed: -5 to {freshness_limit:.0f} minutes)."
    )

current_df = (
    spark.read.format("delta").load(CURRENT_PATH).orderBy("current_rank", "name_en")
)
series_df = (
    spark.read.format("delta")
    .load(FACT_PATH)
    .orderBy("event_time_utc", "governorate_code")
)
current_rows = [row.asDict(recursive=True) for row in current_df.collect()]
series_rows = [row.asDict(recursive=True) for row in series_df.collect()]

if len(current_rows) != 27:
    raise RuntimeError(f"Expected 27 current AQI rows; found {len(current_rows)}.")
if len({row["governorate_code"] for row in current_rows}) != 27:
    raise RuntimeError("Current AQI snapshot has duplicate/missing governorates.")
if not series_rows:
    raise RuntimeError("AQI Gold hourly fact is empty.")

snapshot = {
    "dataset": manifest.get("dataset"),
    "reporting_timezone": manifest.get("reporting_timezone", "Africa/Cairo"),
    "generated_at_cairo": manifest.get("generated_at_cairo"),
    "latest_common_model_hour_cairo": manifest.get("latest_common_model_hour_cairo"),
    "earliest_retrieval_cairo": earliest_retrieval_cairo,
    "latest_retrieval_cairo": manifest.get("latest_retrieval_cairo"),
    "source_retrieval_age_minutes": manifest.get("source_retrieval_age_minutes"),
    "source_retrieval_age_minutes_at_export": round(source_age_at_export, 2),
    "source_retrieval_spread_minutes": manifest.get("source_retrieval_spread_minutes"),
    "source_freshness_age_basis": manifest.get("source_freshness_age_basis"),
    "source_freshness_threshold_minutes": freshness_limit,
    "source_freshness_checked_at_cairo": freshness_checked_at.isoformat(),
    "silver_ingestion_date_lookback_cairo_days": manifest.get(
        "silver_ingestion_date_lookback_cairo_days"
    ),
    "event_time_window_hours": manifest.get("event_time_window_hours"),
    "event_time_min_utc": manifest.get("event_time_min_utc"),
    "event_time_max_utc": manifest.get("event_time_max_utc"),
    "source": manifest.get("source"),
    "standard": manifest.get("standard"),
    "counts": manifest.get("counts"),
    "quality": manifest.get("quality"),
    "validation_status": manifest.get("validation_status"),
    "current": current_rows,
    "series": series_rows,
}
dbutils.notebook.exit(json.dumps(snapshot, ensure_ascii=False, default=str))
