from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_live_oltp_registry_seed_covers_operations_dashboard_services():
    schema = (ROOT / "12_Infrastructure_DevOps/PostgreSQL/oltp/schema.sql").read_text(
        encoding="utf-8"
    )
    for service in (
        "airflow-meta-postgres",
        "docker-socket-proxy",
        "streamlit-operations",
    ):
        assert service in schema
    assert (
        "'spark-silver','Spark Silver (optional local-silver profile)','optional',false,false"
        in schema
    )
    assert (
        "'source-control-api','Source Control API (optional control-api profile)','optional',false,false"
        in schema
    )


def test_oltp_dashboard_migration_is_additive_and_reconciles_registry():
    migration = (
        ROOT
        / "12_Infrastructure_DevOps/PostgreSQL/migrations/20261211_005_reconcile_oltp_registry_and_dashboard_indexes.sql"
    ).read_text(encoding="utf-8")
    assert (
        "CREATE INDEX IF NOT EXISTS ix_service_status_events_observed_at" in migration
    )
    assert "CREATE INDEX IF NOT EXISTS ix_notification_events_open_recent" in migration
    assert "streamlit-operations" in migration
    assert "docker-socket-proxy" in migration
    assert "is_enabled=false" in migration
    assert "DROP TABLE" not in migration
    assert "TRUNCATE" not in migration


def test_operations_dashboard_has_no_container_mutation_controls():
    page = (
        ROOT / "09_Consumption/Streamlit/pages/03_Platform_Operations.py"
    ).read_text(encoding="utf-8")
    assert "queue_test_notification" in page
    assert "start_container" not in page
    assert "stop_container" not in page
    assert "Docker API" not in page or "read-only" in page


def test_streamlit_operations_image_contains_the_oltp_repository():
    dockerfile = (
        ROOT / "12_Infrastructure_DevOps/Docker/streamlit-operations.Dockerfile"
    ).read_text(encoding="utf-8")
    assert "11_Monitoring_Quality/monitoring/oltp_repository.py" in dockerfile
