from pathlib import Path


def test_databricks_silver_available_now_notebook_contract():
    repo_root = Path(__file__).resolve().parents[3]
    notebook = (
        repo_root
        / "12_Infrastructure_DevOps"
        / "Databricks"
        / "Notebooks"
        / "silver_available_now.py"
    )
    source = notebook.read_text(encoding="utf-8")

    assert 'SPARK_ROOT = "/Workspace/Shared/eaqi/spark"' in source
    assert "from spark.storage import configure_dbutils" in source
    assert 'from silver import ingestion as silver_ingestion' in source
    assert 'SILVER_TRIGGER_MODE": "available_now"' in source
    assert 'CHECKPOINT_URI = (' in source
    assert "eaqi/silver_ingestion_clock_v2" in source
    assert "SILVER_REBASE_MARKER" in source
    assert "SILVER_REBASE_ARCHIVE_ROOT" in source
    assert "def rebase_silver_outputs_once():" in source
    assert "dbutils.fs.mv(source_path, archive_path, True)" in source
    assert "def _is_not_found_error(exc):" in source
    assert "if not _is_not_found_error(exc):" in source
    assert "SILVER_REBASE_RESULT" in source
    assert "silver_ingestion.main(stop_spark=False)" in source
    assert "SILVER_LAKE_DIAGNOSTICS_BEFORE" in source
    assert '"by_governorate": by_governorate' in source
    assert 'dbutils.notebook.exit(result_json)' in source


def test_silver_available_now_runtime_reports_stream_progress_and_batches():
    repo_root = Path(__file__).resolve().parents[3]
    source_file = (
        repo_root
        / "04_Big_Data_Processing"
        / "Silver"
        / "silver"
        / "ingestion.py"
    )
    source = source_file.read_text(encoding="utf-8")

    assert "SILVER_AVAILABLE_NOW_SUMMARY" in source
    assert "query.lastProgress" in source
    assert "callable(progress_json)" in source
    assert "BATCH_SUMMARIES" in source
    assert "persisted_valid_rows" in source
    assert "persisted_rejected_rows" in source
    assert "def main(*, stop_spark=True):" in source
    assert "if stop_spark:" in source
    assert "Forecast event_time can be several days ahead" in source
    assert (
        'coalesce(\n            col("ingestion_timestamp"),\n            col("kafka_timestamp"),\n            col("event_time"),'
        in source
    )
