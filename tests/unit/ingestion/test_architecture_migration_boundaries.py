import importlib
from pathlib import Path

import eaqi_source_adapters
import eaqi_transport
import ingestion
import ml
import spark
import ingestion.openaq.client as legacy_openaq_client
import ingestion.open_meteo_air_quality.client as legacy_air_client
import ingestion.open_meteo_weather.client as legacy_weather_client
import ingestion.producers.kafka_producer as legacy_kafka_producer
import ingestion.consumers.kafka_consumer as legacy_kafka_consumer
import ingestion.config.kafka_security as legacy_kafka_security
import ingestion.sources.catalog as legacy_source_catalog
from ingestion.config.settings import PROJECT_ROOT
from ingestion.sources import SOURCE_REGISTRY


def test_provider_clients_resolve_to_source_adapter_layer():
    assert (
        "02_Data_Ingestion/Source_Adapters/openaq/client.py"
        in legacy_openaq_client.__file__.replace(chr(92), "/")
    )
    assert (
        "02_Data_Ingestion/Source_Adapters/open_meteo_air_quality/client.py"
        in legacy_air_client.__file__.replace(chr(92), "/")
    )
    assert (
        "02_Data_Ingestion/Source_Adapters/open_meteo_weather/client.py"
        in legacy_weather_client.__file__.replace(chr(92), "/")
    )


def test_transport_modules_resolve_to_transport_layer():
    assert (
        "03_Data_Transport/Kafka/producer.py"
        in legacy_kafka_producer.__file__.replace(chr(92), "/")
    )
    assert (
        "03_Data_Transport/Kafka/consumer.py"
        in legacy_kafka_consumer.__file__.replace(chr(92), "/")
    )
    assert (
        "03_Data_Transport/Security/kafka_security.py"
        in legacy_kafka_security.__file__.replace(chr(92), "/")
    )


def test_source_catalog_resolves_to_data_sources_layer():
    assert (
        "01_Data_Sources/Registry/catalog.py"
        in legacy_source_catalog.__file__.replace(chr(92), "/")
    )


def test_registry_client_module_references_resolve_to_new_adapters():
    for source in SOURCE_REGISTRY.values():
        module = importlib.import_module(source["client_module"])
        assert "02_Data_Ingestion/Source_Adapters/" in module.__file__.replace(
            chr(92), "/"
        )


def test_ingestion_runtime_root_resolves_repository_root():
    assert (PROJECT_ROOT / "01_Data_Sources" / "Registry" / "catalog.json").is_file()


def test_python_import_namespaces_are_physically_owned_by_architecture_layers():
    expected_paths = {
        ingestion: "02_Data_Ingestion/Collectors/ingestion/",
        ml: "07_Machine_Learning/ml/",
        spark: "04_Big_Data_Processing/Shared_Components/spark/",
        eaqi_source_adapters: "02_Data_Ingestion/Source_Adapters/eaqi_source_adapters/",
        eaqi_transport: "03_Data_Transport/eaqi_transport/",
    }
    for package, expected in expected_paths.items():
        actual = Path(package.__file__).resolve().relative_to(PROJECT_ROOT).as_posix()
        assert actual.startswith(expected), (
            f"{package.__name__} resolved outside its layer: {actual}"
        )
