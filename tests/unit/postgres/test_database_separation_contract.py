from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
RANKING_SNAPSHOT = ROOT / "06_Lakehouse_Storage/Analytics_Data/ranking_snapshot.json"
AQI_SNAPSHOT = ROOT / "06_Lakehouse_Storage/Analytics_Data/aqi_snapshot.json"


def _is_materialized_lfs_file(path: Path) -> bool:
    """Return whether a tracked file exists as content rather than an LFS pointer."""
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return not stream.read(64).startswith(
            b"version https://git-lfs.github.com/spec/v1"
        )


def test_compose_has_no_postgresql_olap_or_gold_loader_services():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    for retired in (
        "postgres-olap",
        "postgres-loader",
        "postgres-status-api",
        "anomaly-detector",
        "spark-gold",
    ):
        assert retired not in services

    assert "postgres" in services
    assert "airflow-meta-postgres" in services
    assert "postgres_data" in compose["volumes"]
    assert "airflow_meta_postgres_data" in compose["volumes"]
    assert "olap_postgres_data" not in compose["volumes"]
    assert "olap-private" not in compose.get("networks", {})


def test_streamlit_analytics_reads_a_validated_delta_snapshot_not_postgresql():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    analytics = compose["services"]["streamlit"]
    assert analytics["environment"]["EAQI_ANALYTICS_SNAPSHOT_PATH"] == (
        "/opt/eaqi-analytics/ranking_snapshot.json"
    )
    assert analytics["environment"]["EAQI_AQI_SNAPSHOT_PATH"] == (
        "/opt/eaqi-analytics/aqi_snapshot.json"
    )
    assert "./06_Lakehouse_Storage/Analytics_Data:/opt/eaqi-analytics:ro" in analytics["volumes"]
    assert not any(key.startswith("OLAP_PG") for key in analytics["environment"])


def test_fresh_database_compose_keeps_only_oltp():
    compose = yaml.safe_load(
        (
            ROOT
            / "docs"
            / "archive"
            / "compose_legacy"
            / "docker-compose.fresh-databases.yml.retired"
        ).read_text(encoding="utf-8")
    )
    assert set(compose["services"]) == {"postgres-oltp-fresh"}
    assert set(compose["volumes"]) == {"oltp_fresh_data"}
    assert set(compose["networks"]) == {"oltp_fresh_private"}


def test_pyspark_delta_publisher_is_idempotent_and_uses_unity_catalog():
    publisher = (
        ROOT / "04_Big_Data_Processing/Gold/Monthly/publish_governorate_monthly_gold.py"
    ).read_text(encoding="utf-8")
    source_preparation = (ROOT / "scripts/cams_raw_to_silver_pyspark.py").read_text(
        encoding="utf-8"
    )
    publisher_compact = "".join(publisher.split())
    assert 'spark.read.format("delta").load(SILVER_MONTHLY_PATH)' in publisher_compact
    assert '.format("delta")' in publisher
    assert '.mode("overwrite")' in publisher
    assert "CREATE TABLE IF NOT EXISTS" in publisher
    assert 'UC_CATALOG = "eaqi_databricks_workspace"' in publisher
    assert '.mode("append")' not in publisher
    assert "psycopg" not in publisher
    assert "OLAP_PG" not in publisher
    assert "from_utc_timestamp" in source_preparation
    assert "Africa/Cairo" in source_preparation
    assert "expected_local_hours" in source_preparation


# Curated analytics snapshots are tracked through Git LFS; validate materialized
# JSON files when available and skip explicitly when only LFS pointers are present.
@pytest.mark.skipif(
    not (
        _is_materialized_lfs_file(RANKING_SNAPSHOT)
        and _is_materialized_lfs_file(AQI_SNAPSHOT)
    ),
    reason="curated analytics Git LFS snapshots are not materialized; run git lfs pull",
)
def test_published_delta_snapshot_contains_all_governorates():
    snapshot = json.loads(RANKING_SNAPSHOT.read_text(encoding="utf-8"))
    assert snapshot["validation_status"] == "passed"
    assert snapshot["reporting_timezone"] == "Africa/Cairo"
    assert snapshot["period_start"] == "2025-12-01"
    assert snapshot["period_end"] == "2026-11-30"
    assert len(snapshot["ranking"]) == 27
    assert snapshot["counts"]["fact_rows"] == 324
    assert snapshot["counts"]["ranking_rows"] == 27

    aqi_snapshot = json.loads(AQI_SNAPSHOT.read_text(encoding="utf-8"))
    assert aqi_snapshot["validation_status"] == "passed"
    assert aqi_snapshot["reporting_timezone"] == "Africa/Cairo"
    assert len(aqi_snapshot["current"]) == 27
    assert len(aqi_snapshot["series"]) == aqi_snapshot["counts"]["fact_rows"]
    assert (
        aqi_snapshot["counts"]["fact_rows"]
        == aqi_snapshot["counts"]["time_dimension_rows"] * 27
    )
    assert len(
        {
            (row["event_time_utc"], row["governorate_code"])
            for row in aqi_snapshot["series"]
        }
    ) == len(aqi_snapshot["series"])
    assert all(row["is_complete"] for row in aqi_snapshot["series"])


def test_oltp_schema_contains_no_analytical_warehouse_ledger():
    schema = (ROOT / "12_Infrastructure_DevOps/PostgreSQL/oltp/schema.sql").read_text(
        encoding="utf-8"
    )
    assert "processed_gold_batches" not in schema
    assert "egypt_air_warehouse" not in schema
    assert "postgres-olap" not in schema
