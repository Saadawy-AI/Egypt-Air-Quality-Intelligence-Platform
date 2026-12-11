import importlib.util
from pathlib import Path

import yaml

from ingestion.processors.schema import SUPPORTED_SOURCES
from ingestion.sources import SOURCE_REGISTRY, SUPPORTED_SOURCE_CODES


ROOT = Path(__file__).resolve().parents[3]


def test_ingestion_registry_contains_only_approved_external_sources():
    assert SUPPORTED_SOURCE_CODES == {
        "openaq",
        "open_meteo_air_quality",
        "open_meteo_weather",
    }
    assert SUPPORTED_SOURCES == set(SUPPORTED_SOURCE_CODES)
    assert "esp32_pm_sensor" not in SOURCE_REGISTRY
    assert all("wokwi" not in code.lower() for code in SOURCE_REGISTRY)


def test_ingestion_source_adapters_are_present_and_typed():
    expected_types = {
        "openaq": "ground_observation",
        "open_meteo_air_quality": "model_output",
        "open_meteo_weather": "model_output",
    }
    for source_code, source in SOURCE_REGISTRY.items():
        assert source["status"] == "active"
        assert source["source_type"] == expected_types[source_code]
        assert importlib.util.find_spec(source["client_module"]) is not None
        assert importlib.util.find_spec(source["pipeline_module"]) is not None


def test_silver_contract_source_codes_match_ingestion_registry():
    contract_path = (
        ROOT
        / "docs"
        / "architecture"
        / "dwh"
        / "contracts"
        / "silver_dwh_contracts_v0.2.yaml"
    )
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))["contract_set"]
    contract_sources = {
        source["code"]: source["source_type"] for source in contract["sources"]
    }
    registry_types = {
        source_code: source["source_type"]
        for source_code, source in SOURCE_REGISTRY.items()
    }
    assert contract_sources == registry_types


def test_postgres_olap_source_seed_is_retired_in_favor_of_unity_catalog():
    seed_path = (
        ROOT
        / "12_Infrastructure_DevOps"
        / "PostgreSQL"
        / "olap"
        / "seed_dimensions.sql"
    )
    assert not seed_path.exists()

    contract_path = ROOT / "docs" / "architecture" / "gold_domain_contract_v1.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))["contract"]
    assert contract["unity_catalog"]["catalog_name"] == "eaqi_databricks_workspace"
    assert (
        "eaqi_dim_data_source" in contract["unity_catalog"]["monthly_analytics_tables"]
    )


def test_active_oltp_service_registry_contains_no_iot_services():
    schema_path = (
        ROOT / "12_Infrastructure_DevOps" / "PostgreSQL" / "oltp" / "schema.sql"
    )
    schema_sql = schema_path.read_text(encoding="utf-8").lower()
    assert "'mqtt'" not in schema_sql
    assert "mqtt-kafka" not in schema_sql
    assert "'esp32" not in schema_sql
