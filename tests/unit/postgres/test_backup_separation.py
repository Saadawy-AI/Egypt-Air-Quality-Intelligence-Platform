from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def test_airflow_has_no_backup_workflow_or_backup_worker():
    dag_dir = ROOT / "05_Orchestration" / "Airflow" / "dags"
    assert not (dag_dir / "egypt_air_quality_backup.py").exists()
    assert not any("backup" in path.name.lower() for path in dag_dir.glob("*.py"))
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8-sig")
    assert "airflow-worker-backup" not in compose
    assert "airflow-backup-egress" not in compose


def test_legacy_destructive_migration_is_not_in_active_migration_root():
    active = ROOT / "12_Infrastructure_DevOps/PostgreSQL/migrations"
    legacy = active / "legacy_archive" / "legacy_20261205_003_separate_oltp_olap.sql"
    assert legacy.is_file()
    assert not (active / "20261205_003_separate_oltp_olap.sql").exists()
    assert "DROP TABLE" in legacy.read_text(encoding="utf-8")
