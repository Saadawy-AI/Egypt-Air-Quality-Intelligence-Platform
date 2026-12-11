from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLTP_SCHEMA = ROOT / "12_Infrastructure_DevOps" / "PostgreSQL" / "oltp" / "schema.sql"


def test_oltp_bootstrap_contains_operational_tables_only():
    sql = OLTP_SCHEMA.read_text(encoding="utf-8")
    required = {
        "platform_migrations",
        "anomaly_alerts",
        "service_registry",
        "service_status_events",
        "control_action_audit",
        "notification_recipients",
        "notification_preferences",
        "notification_events",
        "notification_deliveries",
        "notification_delivery_attempts",
    }
    for table in required:
        assert f"CREATE TABLE IF NOT EXISTS public.{table} (" in sql

    forbidden = {
        "processed_gold_batches",
        "dim_source",
        "dim_governorate",
        "dim_metric",
        "dim_date",
        "fact_hourly_measurements",
        "fact_hourly_forecasts",
        "fact_hourly_risk_assessments",
        "model_registry",
        "model_evaluations",
    }
    for table in forbidden:
        assert f"CREATE TABLE IF NOT EXISTS public.{table} (" not in sql


def test_oltp_schema_does_not_reference_a_postgresql_warehouse():
    sql = OLTP_SCHEMA.read_text(encoding="utf-8").lower()
    assert "egypt_air_warehouse" not in sql
    assert "postgres-olap" not in sql
    assert "processed_gold_batches" not in sql
