"""Unit tests for Hadoop-aware lake filesystem helpers."""

import importlib
from pathlib import Path

import pytest

SPARK_DIR = (
    Path(__file__).resolve().parents[3]
    / "04_Big_Data_Processing"
    / "Shared_Components"
    / "spark"
)


@pytest.fixture()
def storage(monkeypatch):
    monkeypatch.syspath_prepend(str(SPARK_DIR))
    module = importlib.import_module("spark.storage")
    return importlib.reload(module)


def test_join_path_preserves_abfss_scheme(storage):
    assert (
        storage.join_path(
            "abfss://silver@acct.dfs.core.windows.net/eaqi", "dwh", "batch_id=1"
        )
        == "abfss://silver@acct.dfs.core.windows.net/eaqi/dwh/batch_id=1"
    )


def test_local_filesystem_operations_are_atomic_and_idempotent(storage, tmp_path):
    target = tmp_path / "dead-letter" / "failure.json"
    storage.ensure_directory(None, str(target.parent))
    storage.write_json_atomic(None, str(target), {"status": "first"})
    storage.write_json_atomic(None, str(target), {"status": "second"})

    assert storage.exists(None, str(target))
    assert target.read_text(encoding="utf-8") == '{"status": "first"}\n'
    assert sorted(path.name for path in target.parent.iterdir()) == ["failure.json"]


def test_remote_operations_require_spark_session(storage):
    with pytest.raises(ValueError, match="SparkSession"):
        storage.exists(None, "abfss://silver@acct.dfs.core.windows.net/eaqi/_SUCCESS")
