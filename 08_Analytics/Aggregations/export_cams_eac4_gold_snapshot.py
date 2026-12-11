# Databricks notebook source
# Export a compact, validated CAMS EAC4 Gold consumer snapshot for Streamlit.
# Upstream dependency: independent Monthly Gold verification.

import json
from datetime import datetime, timezone

HOURLY_TABLE = (
    "eaqi_databricks_workspace.default.eaqi_fact_governorate_pm25_reanalysis_3hourly"
)
DAILY_TABLE = (
    "eaqi_databricks_workspace.default.eaqi_fact_governorate_pm25_reanalysis_daily"
)
MONTHLY_TABLE = (
    "eaqi_databricks_workspace.default.eaqi_fact_governorate_pm25_reanalysis_monthly"
)

GOLD_ROOT = "abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/monitoring/cams_eac4_pm25/v1"
MANIFEST_PATH = f"{GOLD_ROOT}/_metadata/manifest.json"
MONTHLY_MANIFEST_PATH = f"{GOLD_ROOT}/_metadata/monthly_manifest.json"

HOURLY_COLUMNS = [
    "valid_time_utc",
    "valid_time_cairo",
    "local_date",
    "local_hour",
    "local_period_code",
    "local_period_label",
    "governorate_code",
    "governorate_name",
    "pm25_ug_m3",
    "effective_grid_cells",
    "spatial_coverage_percent",
    "valid_cell_count",
]
DAILY_COLUMNS = [
    "local_date",
    "governorate_code",
    "governorate_name",
    "daily_mean_pm25_ug_m3",
    "daily_min_pm25_ug_m3",
    "daily_max_pm25_ug_m3",
    "observed_3hourly_instants",
    "temporal_coverage_percent",
    "mean_spatial_coverage_ratio",
    "mean_effective_grid_cells",
    "daily_quality_status",
]
MONTHLY_COLUMNS = [
    "month_start",
    "governorate_code",
    "governorate_name",
    "monthly_mean_daily_pm25_ug_m3",
    "monthly_min_daily_pm25_ug_m3",
    "monthly_max_daily_pm25_ug_m3",
    "observed_days",
    "complete_days",
    "expected_days",
    "monthly_temporal_coverage_ratio",
    "monthly_quality_status",
    "mean_daily_temporal_coverage_ratio",
    "mean_observed_3hourly_instants",
]


def read_manifest(path):
    return json.loads(dbutils.fs.head(path, 1_000_000))


def collect_rows(table_name, selected_columns, order_columns):
    df = spark.read.table(table_name)
    missing = sorted(set(selected_columns + order_columns) - set(df.columns))
    if missing:
        raise RuntimeError(f"{table_name} missing required snapshot columns: {missing}")
    rows = [
        row.asDict(recursive=True)
        for row in df.select(*selected_columns).orderBy(*order_columns).collect()
    ]
    return rows, selected_columns


gold_manifest = read_manifest(MANIFEST_PATH)
monthly_manifest = read_manifest(MONTHLY_MANIFEST_PATH)
for label, manifest in (("Gold", gold_manifest), ("Monthly Gold", monthly_manifest)):
    state = str(
        manifest.get("validation_status") or manifest.get("status") or ""
    ).lower()
    if state and state not in {"passed", "pass", "success", "complete", "published"}:
        raise RuntimeError(f"{label} manifest is not in a successful state: {state}")

hourly_rows, hourly_columns = collect_rows(
    HOURLY_TABLE, HOURLY_COLUMNS, ["valid_time_utc", "governorate_code"]
)
daily_rows, daily_columns = collect_rows(
    DAILY_TABLE, DAILY_COLUMNS, ["local_date", "governorate_code"]
)
monthly_rows, monthly_columns = collect_rows(
    MONTHLY_TABLE, MONTHLY_COLUMNS, ["month_start", "governorate_code"]
)

expected = {"hourly": 6696, "daily": 837, "monthly": 27}
actual = {
    "hourly": len(hourly_rows),
    "daily": len(daily_rows),
    "monthly": len(monthly_rows),
}
if actual != expected:
    raise RuntimeError(
        f"Unexpected EAC4 Gold row counts: expected={expected}, actual={actual}"
    )

for label, rows, key_columns in (
    ("hourly", hourly_rows, ["valid_time_utc", "governorate_code"]),
    ("daily", daily_rows, ["local_date", "governorate_code"]),
    ("monthly", monthly_rows, ["month_start", "governorate_code"]),
):
    keys = [tuple(str(row.get(k)) for k in key_columns) for row in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"Duplicate natural keys detected in {label} Gold snapshot.")

if len({str(row.get("governorate_code")) for row in monthly_rows}) != 27:
    raise RuntimeError("Monthly Gold snapshot does not contain 27 unique governorates.")

snapshot = {
    "dataset": "CAMS EAC4 Governorate PM2.5 Reanalysis Gold",
    "source": {
        "dataset": "cams-global-reanalysis-eac4",
        "source_type": "Reanalysis",
        "variable": "particulate_matter_2.5um",
        "source_unit": "kg m**-3",
        "target_unit": "ug m-3",
        "native_resolution_degrees": 0.75,
        "geography_source": "CAPMAS 2017 governorate boundaries",
        "spatial_method": "Area-weighted aggregation in EPSG:6933",
        "reporting_timezone": "Africa/Cairo",
        "classification": "REANALYSIS_NOT_GROUND_TRUTH",
    },
    "period_start": "2024-01-01",
    "period_end": "2024-01-31",
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "reporting_timezone": "Africa/Cairo",
    "validation_status": "passed",
    "independent_monthly_verification": "passed",
    "counts": actual,
    "manifests": {
        "gold_status": gold_manifest.get("status"),
        "gold_validation_status": gold_manifest.get("validation_status"),
        "monthly_status": monthly_manifest.get("status"),
        "monthly_validation_status": monthly_manifest.get("validation_status"),
    },
    "schemas": {
        "hourly": hourly_columns,
        "daily": daily_columns,
        "monthly": monthly_columns,
    },
    "hourly": hourly_rows,
    "daily": daily_rows,
    "monthly": monthly_rows,
}
dbutils.notebook.exit(
    json.dumps(snapshot, ensure_ascii=False, default=str, separators=(",", ":"))
)
