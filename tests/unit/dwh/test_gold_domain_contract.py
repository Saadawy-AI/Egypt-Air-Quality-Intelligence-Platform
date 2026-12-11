from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = ROOT / "docs" / "architecture" / "gold_domain_contract_v1.yaml"
STAR_SCHEMA_DOC = (
    ROOT / "docs" / "architecture" / "dwh" / "GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md"
)
TIMEZONE_DOC = ROOT / "docs" / "architecture" / "TIMEZONE_POLICY.md"
AQI_DOC = ROOT / "docs" / "architecture" / "AQI_METHODOLOGY_AND_PIPELINE.md"
MONTHLY_SNAPSHOT = ROOT / "06_Lakehouse_Storage/Analytics_Data/ranking_snapshot.json"
AQI_SNAPSHOT = ROOT / "06_Lakehouse_Storage/Analytics_Data/aqi_snapshot.json"


def _is_materialized_lfs_file(path: Path) -> bool:
    """Return whether a tracked file exists as content rather than an LFS pointer."""
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return not stream.read(64).startswith(
            b"version https://git-lfs.github.com/spec/v1"
        )


def load_contract():
    return yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))["contract"]


def test_active_gold_scope_separates_monthly_analytics_and_hourly_aqi():
    contract = load_contract()
    scope = contract["scope"]
    assert contract["status"] == "published_monthly_analytics_and_hourly_aqi_monitoring"
    assert scope["active_domains"] == ["monthly_analytics", "aqi_monitoring"]
    assert scope["parked_domains"] == ["ml", "hourly_pollutant_concentration_analytics"]
    assert scope["monthly_analytics"]["reporting_grain"] == "monthly"
    assert "hourly" in scope["monthly_analytics"]["excluded_grains"]
    assert scope["aqi_monitoring"]["reporting_grain"] == "hourly"


def test_project_time_contract_is_cairo_with_utc_only_for_canonical_instants():
    contract = load_contract()
    time_contract = contract["time_contract"]
    assert time_contract["reporting_timezone"] == "Africa/Cairo"
    assert time_contract["canonical_event_time_storage"] == "UTC"
    assert time_contract["user_facing_time"] == "Africa/Cairo"
    assert time_contract["fixed_utc_offset_allowed"] is False
    assert time_contract["open_meteo_request_timezone"] == "UTC"
    assert "23, 24, or 25" in time_contract["daylight_saving"]
    assert "Airflow" in TIMEZONE_DOC.read_text(encoding="utf-8")


def test_dwh_compute_and_storage_stack_is_serverless_pyspark_delta_uc():
    contract = load_contract()
    assert contract["compute"]["platform"] == "azure_databricks"
    assert contract["compute"]["compute_type"] == "serverless"
    assert contract["compute"]["transformations"] == "pyspark_dataframe_api"
    assert contract["compute"]["classic_compute"] is False
    assert contract["compute"]["sql_warehouse"] is False
    assert contract["compute"]["standalone_hive_metastore"] is False
    assert contract["compute"]["catalog"] == "unity_catalog"
    assert contract["storage"]["format"] == "Delta"


def test_monthly_star_schema_has_one_fact_and_four_dimensions():
    analytics = load_contract()["monthly_analytics"]
    assert analytics["modeling"] == "dimensional_star_schema"
    assert analytics["dimensions"] == [
        "dim_date",
        "dim_governorate",
        "dim_metric",
        "dim_data_source",
    ]
    assert analytics["fact"]["name"] == "fact_governorate_air_quality_monthly"
    assert analytics["fact"]["grain"] == "month x governorate x metric x source"
    assert analytics["ranking"]["persist_in_fact"] is False


def test_monthly_ranking_and_quality_gates_are_explicit():
    analytics = load_contract()["monthly_analytics"]
    ranking = analytics["ranking"]
    gates = analytics["quality_gates"]
    assert ranking["measure"] == "pm25_average_12m_ugm3"
    assert ranking["formula"] == "SUM(sum_daily_average_value) / SUM(valid_day_count)"
    assert ranking["window"] == "12 latest complete Cairo calendar months"
    assert gates["required_complete_months"] == 12
    assert gates["required_governorates"] == 27
    assert gates["required_fact_rows"] == 324
    assert gates["monthly_temporal_coverage_pct_minimum"] == 95
    assert gates["monthly_spatial_coverage_pct_minimum"] == 95


def test_monthly_source_preparation_is_performed_in_databricks_pyspark():
    preparation = load_contract()["monthly_analytics"]["source_preparation"]
    assert "hourly CAMS JSON.GZ" in preparation["current_input"]
    assert "performed_in_databricks" in preparation
    assert "Cairo-local calendar" in preparation["performed_in_databricks"]
    assert "95%" in preparation["daily_cell_eligibility"]


def test_cams_model_output_is_not_mixed_with_openaq_ground_observations():
    source = load_contract()["monthly_analytics"]["source_semantics"]
    assert source["open_meteo_cams_global"]["source_type"] == "model_output"
    assert source["openaq"]["source_type"] == "ground_observation"
    assert source["openaq"]["active_in_this_fact"] is False


def test_aqi_monitoring_has_an_independent_hourly_star_schema():
    aqi = load_contract()["aqi_monitoring"]
    assert aqi["standard"]["code"] == "US_EPA_AQI"
    assert aqi["metrics"]["overall"] == "us_aqi"
    assert len(aqi["metrics"]["subindices"]) == 6
    assert aqi["fact"]["name"] == "fact_governorate_aqi_hourly"
    assert (
        aqi["fact"]["grain"] == "event_time_utc x governorate x source x AQI standard"
    )
    assert aqi["consumer_views"]["national_aggregate"].startswith("Not published")
    assert aqi["quality_gates"]["current_snapshot_rows"] == 27
    assert aqi["quality_gates"]["current_snapshot_requires_all_six_subindices"] is True


def test_aqi_gold_is_bounded_and_fails_closed_on_stale_silver():
    publisher = (
        ROOT
        / "04_Big_Data_Processing"
        / "Gold"
        / "AQI"
        / "publish_governorate_aqi_gold.py"
    ).read_text(encoding="utf-8")
    exporter = (
        ROOT / "08_Analytics" / "AQI_Analytics" / "export_governorate_aqi_snapshot.py"
    ).read_text(encoding="utf-8")
    refresher = (ROOT / "scripts" / "refresh_aqi_snapshot.py").read_text(
        encoding="utf-8"
    )
    publisher_compact = "".join(publisher.split())
    assert "F.date_sub(cairo_today, 3)" in publisher
    assert "MAX_SOURCE_AGE_MINUTES = 180" in publisher
    assert "retrieval_age_minutes > MAX_SOURCE_AGE_MINUTES" in publisher
    assert 'groupBy("governorate")' in publisher_compact
    assert 'groupBy("governorate_code")' in publisher_compact
    assert "oldest_of_27_governorate_latest_retrievals" in publisher
    assert "AQI_HISTORY_HOURS = 24" in publisher
    assert "AQI_FORECAST_HOURS = 48" in publisher
    assert "_aqi_event_window_bounds(latest_common)" in publisher
    assert "_assert_hourly_coverage(forecast, AQI_FORECAST_HOURS" in publisher
    assert "source_age_at_publish is None" in exporter
    assert "source_age_at_publish is None" in refresher


def test_unity_catalog_registration_and_cloud_publication_are_documented():
    contract = load_contract()
    uc = contract["unity_catalog"]
    assert uc["catalog_name"] == "eaqi_databricks_workspace"
    assert uc["schema_name"] == "default"
    assert len(uc["monthly_analytics_tables"]) == 6
    assert len(uc["aqi_monitoring_tables"]) == 6
    implementation = contract["implementation"]
    assert implementation["monthly_gold_delta_status"] == "published"
    assert implementation["monthly_fact_rows"] == 324
    assert implementation["monthly_ranking_rows"] == 27
    assert implementation["aqi_gold_delta_status"] == "published"
    assert implementation["aqi_fact_rows"] == 1296
    assert implementation["aqi_current_snapshot_rows"] == 27


# Curated analytics snapshots are tracked through Git LFS under the canonical
# lakehouse analytics folder. Validate their full contracts whenever their LFS
# objects are materialized; skip clean checkouts that contain pointer stubs.
@pytest.mark.skipif(
    not (
        _is_materialized_lfs_file(MONTHLY_SNAPSHOT)
        and _is_materialized_lfs_file(AQI_SNAPSHOT)
    ),
    reason="curated analytics Git LFS snapshots are not materialized; run git lfs pull",
)
def test_monthly_and_aqi_delta_snapshots_match_the_contract():
    monthly = json.loads(MONTHLY_SNAPSHOT.read_text(encoding="utf-8"))
    aqi = json.loads(AQI_SNAPSHOT.read_text(encoding="utf-8"))
    assert monthly["validation_status"] == "passed"
    assert monthly["period_start"] == "2025-12-01"
    assert monthly["period_end"] == "2026-11-30"
    assert monthly["reporting_timezone"] == "Africa/Cairo"
    assert len(monthly["ranking"]) == 27
    assert aqi["validation_status"] == "passed"
    assert aqi["reporting_timezone"] == "Africa/Cairo"
    assert len(aqi["current"]) == 27
    assert len({row["governorate_code"] for row in aqi["current"]}) == 27
    assert len(aqi["series"]) == aqi["counts"]["fact_rows"]
    assert aqi["counts"]["fact_rows"] == aqi["counts"]["time_dimension_rows"] * 27
    assert len(
        {(row["event_time_utc"], row["governorate_code"]) for row in aqi["series"]}
    ) == len(aqi["series"])
    assert all(row["is_complete"] for row in aqi["series"])
    assert all(row["is_complete"] for row in aqi["current"])
    assert (
        aqi["source_freshness_age_basis"]
        == "oldest_of_27_governorate_latest_retrievals"
    )
    assert aqi["source_retrieval_age_minutes_at_export"] <= 180
    assert aqi["earliest_retrieval_cairo"] is not None


def test_architecture_docs_match_the_active_gold_contract():
    doc = STAR_SCHEMA_DOC.read_text(encoding="utf-8")
    aqi_doc = AQI_DOC.read_text(encoding="utf-8")
    assert "PySpark DataFrame API" in doc
    assert "Unity Catalog" in doc
    assert "PostgreSQL OLAP" in doc
    assert "Africa/Cairo" in doc
    assert "fact_governorate_aqi_hourly" in aqi_doc
    assert "CAMS Global" in aqi_doc
