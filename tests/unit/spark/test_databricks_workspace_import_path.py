"""Regression coverage for the Databricks Workspace Silver import layout."""

from pathlib import Path


def test_silver_workspace_layout_adds_parent_of_spark_namespace_to_sys_path():
    project_root = Path(__file__).resolve().parents[3]
    source_path = (
        project_root
        / "04_Big_Data_Processing"
        / "Silver"
        / "silver"
        / "ingestion.py"
    )
    source = source_path.read_text(encoding="utf-8")

    # In Workspace, ingestion.py sits below <shared-root>/spark/silver.
    # Python needs <shared-root>, not <shared-root>/spark, to resolve spark.*.
    assert 'os.path.basename(_package_root).lower() == "spark"' in source
    assert "os.path.dirname(_package_root)" in source
    assert "sys.path.insert(0, _shared_root)" in source
    assert "sys.path.insert(0, _package_root)" in source


def test_silver_available_now_entrypoint_uses_the_same_spark_storage_module():
    project_root = Path(__file__).resolve().parents[3]
    entrypoint = (
        project_root
        / "04_Big_Data_Processing"
        / "Silver"
        / "silver"
        / "available_now.py"
    )
    source = entrypoint.read_text(encoding="utf-8")

    assert 'SHARED_ROOT = os.path.dirname(SPARK_ROOT)' in source
    assert "for _path in (SHARED_ROOT, SPARK_ROOT)" in source
    assert "from spark.storage import configure_dbutils" in source
    assert "from storage import configure_dbutils" not in source
