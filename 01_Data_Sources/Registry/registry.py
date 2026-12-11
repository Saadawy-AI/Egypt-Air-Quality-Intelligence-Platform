"""Canonical registry of supported ingestion sources.

IoT/Wokwi/ESP32 ingestion is out of scope and intentionally absent.
"""

from types import MappingProxyType


SOURCE_REGISTRY = MappingProxyType(
    {
        "openaq": MappingProxyType(
            {
                "source_type": "ground_observation",
                "status": "active",
                "dataset": "openaq_measurements",
                "topic": "openaq-measurements",
                "client_module": "eaqi_source_adapters.openaq.client",
                "pipeline_module": "ingestion.openaq.pipeline",
            }
        ),
        "open_meteo_air_quality": MappingProxyType(
            {
                "source_type": "model_output",
                "status": "active",
                "dataset": "air_quality",
                "topic": "air-quality",
                "client_module": "eaqi_source_adapters.open_meteo_air_quality.client",
                "pipeline_module": "ingestion.common.open_meteo_pipeline",
            }
        ),
        "open_meteo_weather": MappingProxyType(
            {
                "source_type": "model_output",
                "status": "active",
                "dataset": "weather",
                "topic": "weather",
                "client_module": "eaqi_source_adapters.open_meteo_weather.client",
                "pipeline_module": "ingestion.common.open_meteo_pipeline",
            }
        ),
    }
)

SUPPORTED_SOURCE_CODES = frozenset(SOURCE_REGISTRY)
