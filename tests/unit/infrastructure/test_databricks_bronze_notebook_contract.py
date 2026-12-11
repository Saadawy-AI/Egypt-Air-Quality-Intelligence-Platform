from pathlib import Path


def test_databricks_bronze_available_now_notebook_contract():
    repo_root = Path(__file__).resolve().parents[3]
    notebook = (
        repo_root
        / "12_Infrastructure_DevOps"
        / "Databricks"
        / "Notebooks"
        / "bronze_available_now.py"
    )
    source = notebook.read_text(encoding="utf-8")

    assert 'NAMESPACE = "eaqi-eventhubs-uaenorth-01"' in source
    assert '.option("databricks.serviceCredential", CREDENTIAL)' in source
    assert '.option("startingOffsets", "earliest")' in source
    assert '.option("checkpointLocation", checkpoint_path)' in source
    assert ".trigger(availableNow=True)" in source
    assert "query.awaitTermination()" in source
    assert "query.lastProgress" in source
    assert "metadata.retrieved_at_utc" in source
    assert "dbutils.notebook.exit(json.dumps(summary" in source
