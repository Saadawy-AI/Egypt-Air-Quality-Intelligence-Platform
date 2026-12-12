import requests
import pytest

from ingestion.open_meteo_air_quality import client as open_meteo_air_quality
from ingestion.open_meteo_weather import client as open_meteo_weather


def test_air_quality_client_pins_global_cams_domain(monkeypatch):
    from ingestion.open_meteo_air_quality.client import OpenMeteoAirQualityClient

    captured = {}

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "timezone": "GMT",
                "utc_offset_seconds": 0,
                "hourly": {"time": [], "us_aqi": []},
            }

    client = OpenMeteoAirQualityClient()

    def fake_get(url, params, timeout):
        captured.update(params)
        return FakeResponse()

    monkeypatch.setattr(client.session, "get", fake_get)
    client.get_governorate_data("Cairo")
    client.close()

    assert captured["domains"] == "cams_global"
    assert captured["past_days"] == 1
    from ingestion.config.settings import settings

    assert captured["forecast_days"] == settings.OPEN_METEO_FORECAST_DAYS
    assert captured["forecast_days"] >= 3  # Covers the 48-hour AQI consumer contract.
    assert "us_aqi" in captured["hourly"].split(",")
    assert "us_aqi_pm2_5" in captured["hourly"].split(",")


@pytest.mark.parametrize(
    ("module", "client_class", "method_name", "message"),
    [
        (
            open_meteo_air_quality,
            open_meteo_air_quality.OpenMeteoAirQualityClient,
            "get_governorate_data",
            "Open-Meteo Air Quality fetch failed",
        ),
        (
            open_meteo_weather,
            open_meteo_weather.OpenMeteoWeatherClient,
            "get_governorate_weather",
            "Open-Meteo Weather fetch failed",
        ),
    ],
)
def test_governorate_fetch_failure_is_not_silently_ignored(
    monkeypatch,
    module,
    client_class,
    method_name,
    message,
):
    monkeypatch.setattr(
        module,
        "GOVERNORATES",
        {
            "Cairo": {"name_ar": "القاهرة"},
            "Giza": {"name_ar": "الجيزة"},
        },
    )
    client = object.__new__(client_class)

    def fetch(governorate):
        if governorate == "Giza":
            raise requests.exceptions.Timeout("simulated timeout")
        return {"governorate": governorate}

    monkeypatch.setattr(client, method_name, fetch)

    with pytest.raises(RuntimeError, match=message) as error:
        client.get_all_governorates()

    assert "Giza" in str(error.value)
    assert "simulated timeout" in str(error.value)


def test_open_meteo_clients_request_utc_event_time(monkeypatch):
    from ingestion.open_meteo_air_quality.client import OpenMeteoAirQualityClient
    from ingestion.open_meteo_weather.client import OpenMeteoWeatherClient

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"timezone": "UTC", "utc_offset_seconds": 0, "hourly": {"time": []}}

    from ingestion.config.settings import settings

    for client_class, method_name in (
        (OpenMeteoAirQualityClient, "get_governorate_data"),
        (OpenMeteoWeatherClient, "get_governorate_weather"),
    ):
        client = client_class()
        captured = {}

        def fake_get(url, params, timeout):
            captured.update(params)
            return FakeResponse()

        monkeypatch.setattr(client.session, "get", fake_get)
        getattr(client, method_name)("Cairo")
        client.close()
        assert captured["timezone"] == "UTC"
        assert captured["forecast_days"] == settings.OPEN_METEO_FORECAST_DAYS
        assert captured["forecast_days"] >= 3  # Covers the 48-hour consumer horizon.


@pytest.mark.parametrize(
    ("timezone_name", "offset"),
    [("Africa/Cairo", 7200), ("UTC", 3600), (None, 0), ("UTC", None)],
)
def test_open_meteo_rejects_unexpected_timezone_metadata(timezone_name, offset):
    from ingestion.utils.time_contract import validate_open_meteo_utc_response

    with pytest.raises(ValueError):
        validate_open_meteo_utc_response(
            {
                "timezone": timezone_name,
                "utc_offset_seconds": offset,
                "hourly": {"time": []},
            }
        )


def test_open_meteo_accepts_zero_offset_gmt_response():
    from ingestion.utils.time_contract import validate_open_meteo_utc_response

    payload = {"timezone": "GMT", "utc_offset_seconds": 0, "hourly": {"time": []}}
    assert validate_open_meteo_utc_response(payload) is payload


def test_air_quality_client_captures_authoritative_cams_run_metadata_once(monkeypatch):
    from datetime import datetime, timezone
    from ingestion.config.settings import settings
    from ingestion.open_meteo_air_quality.client import OpenMeteoAirQualityClient

    calls = []

    class FakeResponse:
        status_code = 200

        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    metadata_payload = {
        "last_run_initialisation_time": 1796688000,
        "last_run_availability_time": 1796723917,
        "temporal_resolution_seconds": 3600,
        "update_interval_seconds": 43200,
        "data_end_time": 1797123600,
    }

    def fake_get(url, params, timeout):
        calls.append(url)
        if url == settings.OPEN_METEO_AIR_QUALITY_MODEL_METADATA_URL:
            return FakeResponse(metadata_payload)
        return FakeResponse(
            {
                "timezone": "GMT",
                "utc_offset_seconds": 0,
                "hourly": {"time": ["2026-12-08T00:00"]},
            }
        )

    client = OpenMeteoAirQualityClient()
    monkeypatch.setattr(client.session, "get", fake_get)

    cairo = client.get_governorate_data("Cairo")
    giza = client.get_governorate_data("Giza")
    client.close()

    assert calls.count(settings.OPEN_METEO_AIR_QUALITY_MODEL_METADATA_URL) == 1
    assert cairo["provider_model_metadata"] == giza["provider_model_metadata"]
    assert cairo["provider_model_metadata"]["metadata_status"] == "available"
    assert cairo["provider_model_metadata"]["metadata_binding_status"] == (
        "latest_model_metadata_not_bound_to_individual_response"
    )
    assert cairo["provider_model_metadata"]["metadata_observed_at_utc"]
    assert cairo["provider_model_metadata"]["provider_model_code"] == "cams_global"
    assert cairo["provider_model_metadata"]["native_model_interval_seconds"] == 3600
    assert cairo["provider_model_metadata"]["provider_update_interval_seconds"] == 43200
    assert cairo["provider_model_metadata"]["provider_run_initialisation_utc"] == (
        datetime.fromtimestamp(1796688000, timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def test_air_quality_client_fails_soft_when_model_metadata_is_unavailable(monkeypatch):
    from ingestion.config.settings import settings
    from ingestion.open_meteo_air_quality.client import OpenMeteoAirQualityClient

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"timezone": "GMT", "utc_offset_seconds": 0, "hourly": {"time": []}}

    client = OpenMeteoAirQualityClient()

    def fake_get(url, params, timeout):
        if url == settings.OPEN_METEO_AIR_QUALITY_MODEL_METADATA_URL:
            raise requests.exceptions.Timeout("metadata timeout")
        return FakeResponse()

    monkeypatch.setattr(client.session, "get", fake_get)
    result = client.get_governorate_data("Cairo")
    client.close()

    assert result["provider_model_metadata"]["metadata_status"] == "unavailable"
    assert result["provider_model_metadata"]["provider_run_initialisation_utc"] is None
