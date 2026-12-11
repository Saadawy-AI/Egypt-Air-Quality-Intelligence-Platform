"""Unit tests for layer-aware ADLS and local lake path helpers."""

import importlib
import sys
from pathlib import Path

import pytest

SPARK_DIR = (
    Path(__file__).resolve().parents[3]
    / "04_Big_Data_Processing"
    / "Shared_Components"
    / "spark"
)


@pytest.fixture()
def lake_paths(monkeypatch):
    if str(SPARK_DIR) not in sys.path:
        sys.path.insert(0, str(SPARK_DIR))
    module = importlib.import_module("spark.lake_paths")
    importlib.reload(module)
    for key in (
        "LAKE_BASE_URI",
        "BRONZE_BASE_URI",
        "SILVER_BASE_URI",
        "GOLD_BASE_URI",
        "CHECKPOINT_BASE_URI",
    ):
        monkeypatch.delenv(key, raising=False)
    return module


def test_local_defaults_to_independent_layer_directories(lake_paths):
    assert (
        lake_paths.lake_path("bronze", "air_quality")
        == "/opt/project-data/bronze/air_quality"
    )
    assert (
        lake_paths.lake_path("silver", "openaq_measurements")
        == "/opt/project-data/silver/openaq_measurements"
    )
    assert (
        lake_paths.lake_path("gold", "hourly_measurements")
        == "/opt/project-data/gold/hourly_measurements"
    )
    assert (
        lake_paths.checkpoint_path("bronze") == "/opt/project-data/checkpoints/bronze"
    )


def test_each_remote_layer_resolves_to_its_own_filesystem(lake_paths, monkeypatch):
    monkeypatch.setenv(
        "BRONZE_BASE_URI", "abfss://bronze@acct.dfs.core.windows.net/eaqi"
    )
    monkeypatch.setenv(
        "SILVER_BASE_URI", "abfss://silver@acct.dfs.core.windows.net/eaqi"
    )
    monkeypatch.setenv("GOLD_BASE_URI", "abfss://gold@acct.dfs.core.windows.net/eaqi")
    assert (
        lake_paths.lake_path("bronze", "air_quality")
        == "abfss://bronze@acct.dfs.core.windows.net/eaqi/air_quality"
    )
    assert (
        lake_paths.lake_path("silver", "dwh", "fact_air_quality")
        == "abfss://silver@acct.dfs.core.windows.net/eaqi/dwh/fact_air_quality"
    )
    assert (
        lake_paths.lake_path("gold", "ml", "features")
        == "abfss://gold@acct.dfs.core.windows.net/eaqi/ml/features"
    )


def test_remote_layer_requires_its_own_explicit_root(lake_paths, monkeypatch):
    monkeypatch.setenv("LAKE_BASE_URI", "abfss://legacy@acct.dfs.core.windows.net/root")
    monkeypatch.setenv(
        "SILVER_BASE_URI", "abfss://silver@acct.dfs.core.windows.net/eaqi"
    )
    assert (
        lake_paths.lake_path("silver", "dwh")
        == "abfss://silver@acct.dfs.core.windows.net/eaqi/dwh"
    )
    with pytest.raises(ValueError, match="BRONZE_BASE_URI"):
        lake_paths.lake_path("bronze", "air_quality")


def test_remote_checkpoint_requires_dedicated_filesystem(lake_paths, monkeypatch):
    monkeypatch.setenv("LAKE_BASE_URI", "abfss://lake@acct.dfs.core.windows.net/root")
    with pytest.raises(ValueError, match="CHECKPOINT_BASE_URI"):
        lake_paths.checkpoint_path("silver")


def test_checkpoint_root_is_independent_of_all_business_layers(lake_paths, monkeypatch):
    monkeypatch.setenv(
        "BRONZE_BASE_URI", "abfss://bronze@acct.dfs.core.windows.net/eaqi"
    )
    monkeypatch.setenv(
        "SILVER_BASE_URI", "abfss://silver@acct.dfs.core.windows.net/eaqi"
    )
    monkeypatch.setenv(
        "CHECKPOINT_BASE_URI", "abfss://checkpoints@acct.dfs.core.windows.net/eaqi"
    )
    assert (
        lake_paths.checkpoint_path("bronze", "air_quality")
        == "abfss://checkpoints@acct.dfs.core.windows.net/eaqi/bronze/air_quality"
    )
    assert "checkpoints@" not in lake_paths.lake_path("silver", "dwh")


def test_layer_name_must_be_a_single_path_segment(lake_paths):
    with pytest.raises(ValueError):
        lake_paths.lake_path("../silver", "dwh")


def test_is_remote_uri_distinguishes_local_and_remote(lake_paths):
    assert lake_paths.is_remote_uri("abfss://bronze@acct.dfs.core.windows.net/x")
    assert not lake_paths.is_remote_uri("/opt/project-data/bronze")


def test_azure_bronze_stream_requires_abfs_data_and_separate_checkpoint_filesystems(
    lake_paths,
):
    lake_paths.validate_bronze_stream_targets(
        "abfss://bronze@acct.dfs.core.windows.net/eaqi",
        "abfss://checkpoints@acct.dfs.core.windows.net/eaqi",
        storage_mode="azure",
        expected_storage_account="acct",
    )


@pytest.mark.parametrize(
    ("bronze_uri", "checkpoint_uri", "message"),
    [
        (
            "/opt/project-data/bronze",
            "abfss://checkpoints@acct.dfs.core.windows.net/eaqi",
            "BRONZE_BASE_URI",
        ),
        (
            "abfss://bronze@acct.dfs.core.windows.net/eaqi",
            "/opt/project-data/checkpoints",
            "CHECKPOINT_BASE_URI",
        ),
        (
            "abfss://bronze@acct.dfs.core.windows.net/eaqi",
            "abfss://bronze@acct.dfs.core.windows.net/eaqi/checkpoints",
            "dedicated checkpoints filesystem",
        ),
        (
            "abfss://bronze@acct.dfs.core.windows.net/eaqi",
            "abfss://checkpoints@other.dfs.core.windows.net/eaqi",
            "same ADLS storage account",
        ),
    ],
)
def test_azure_bronze_stream_fails_closed_on_invalid_routing(
    lake_paths, bronze_uri, checkpoint_uri, message
):
    with pytest.raises(ValueError, match=message):
        lake_paths.validate_bronze_stream_targets(
            bronze_uri, checkpoint_uri, storage_mode="azure"
        )


def test_local_bronze_stream_keeps_local_paths_supported(lake_paths):
    lake_paths.validate_bronze_stream_targets(
        "/opt/project-data/bronze",
        "/opt/project-data/checkpoints",
        storage_mode="local",
    )


def test_bronze_stream_rejects_unknown_storage_mode(lake_paths):
    with pytest.raises(ValueError, match="BRONZE_STORAGE_MODE"):
        lake_paths.validate_bronze_stream_targets(
            "/tmp/bronze", "/tmp/checkpoints", storage_mode="unknown"
        )
