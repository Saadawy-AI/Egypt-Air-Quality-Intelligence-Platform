import json

from ingestion.processors.normalizer import (
    normalize_meteo_records,
    normalize_openaq_measurement,
)


def test_openaq_normalizer_preserves_provider_owner_license_and_monitor_metadata():
    location = {
        "id": 17,
        "name": "Station A",
        "locality": "Cairo",
        "timezone": "Africa/Cairo",
        "isMonitor": True,
        "isMobile": False,
        "provider": {"id": 2, "name": "Provider A"},
        "owner": {"id": 3, "name": "Owner A"},
        "licenses": [{"name": "CC BY 4.0"}],
        "coordinates": {"latitude": 30.0, "longitude": 31.0},
    }
    sensor = {
        "id": 91,
        "name": "PM2.5 sensor",
        "parameter": {"id": 2, "displayName": "PM2.5", "units": "µg/m³"},
    }
    measurement = {
        "value": 12.5,
        "parameter": {"name": "pm25", "units": "µg/m³"},
        "datetime": {
            "utc": "2026-12-07T08:00:00Z",
            "local": "2026-12-07T10:00:00+02:00",
        },
    }

    record = normalize_openaq_measurement(
        measurement, location, sensor, governorate="Cairo"
    )
    metadata = record["metadata"]

    assert metadata["location_timezone"] == "Africa/Cairo"
    assert metadata["location_is_monitor"] is True
    assert metadata["location_is_mobile"] is False
    assert json.loads(metadata["location_provider_json"]) == {
        "id": 2,
        "name": "Provider A",
    }
    assert json.loads(metadata["location_owner_json"]) == {"id": 3, "name": "Owner A"}
    assert json.loads(metadata["location_licenses_json"]) == [{"name": "CC BY 4.0"}]
    assert metadata["sensor_id"] == 91
    assert metadata["sensor_name"] == "PM2.5 sensor"
    assert metadata["sensor_parameter_units"] == "µg/m³"


def test_open_meteo_normalizer_preserves_grid_units_and_provider_metadata():
    source_record = {
        "source": "open_meteo_air_quality",
        "governorate": "Cairo",
        "governorate_ar": "القاهرة",
        "latitude": 30.0444,
        "longitude": 31.2357,
        "requested_domain": "cams_global",
        "requested_forecast_days": 2,
        "data": {
            "latitude": 30.0,
            "longitude": 31.2,
            "elevation": 22.0,
            "generationtime_ms": 0.42,
            "utc_offset_seconds": 0,
            "timezone": "GMT",
            "timezone_abbreviation": "GMT",
            "hourly_units": {"pm2_5": "µg/m³", "us_aqi": "USAQI"},
            "hourly": {
                "time": ["2026-12-07T08:00", "2026-12-07T09:00"],
                "pm2_5": [14.2, 14.8],
                "us_aqi": [52, 53],
            },
        },
    }

    record = normalize_meteo_records(source_record)[0]
    metadata = record["metadata"]

    assert metadata["provider_name"] == "Open-Meteo"
    assert metadata["requested_domain"] == "cams_global"
    assert metadata["requested_forecast_days"] == "2"
    assert metadata["returned_time_step_seconds"] == "3600"
    assert (
        metadata["returned_time_step_method"]
        == "all_adjacent_returned_hourly_timestamps"
    )
    assert json.loads(metadata["returned_time_step_intervals_seconds_json"]) == [3600]
    assert metadata["interpolation_semantics"] == "unknown"
    assert metadata["provider_model_metadata_status"] == "not_requested"
    assert metadata["native_model_interval_seconds"] is None
    assert metadata["provider_run_initialisation_utc"] is None
    assert "us_aqi" in json.loads(metadata["returned_hourly_fields_json"])
    assert metadata["requested_latitude"] == "30.0444"
    assert metadata["requested_longitude"] == "31.2357"
    assert metadata["returned_grid_latitude"] == "30.0"
    assert metadata["returned_grid_longitude"] == "31.2"
    assert metadata["returned_grid_elevation_m"] == "22.0"
    assert metadata["provider_utc_offset_seconds"] == "0"
    assert metadata["provider_timezone"] == "GMT"
    assert metadata["provider_model"] is None
    assert json.loads(metadata["hourly_units_json"]) == {
        "pm2_5": "µg/m³",
        "us_aqi": "USAQI",
    }
    assert metadata["provider_metadata_capture_version"] == "2"
    assert record["data"]["us_aqi"] == 52


def test_open_meteo_normalizer_distinguishes_native_and_returned_cadence():
    source_record = {
        "source": "open_meteo_air_quality",
        "governorate": "Cairo",
        "latitude": 30.0,
        "longitude": 31.0,
        "requested_domain": "cams_global",
        "provider_model_metadata": {
            "metadata_status": "available",
            "metadata_binding_status": "latest_model_metadata_not_bound_to_individual_response",
            "metadata_observed_at_utc": "2026-12-08T10:00:00Z",
            "provider_model_code": "cams_global",
            "provider_run_initialisation_utc": "2026-12-08T00:00:00Z",
            "provider_run_available_at_utc": "2026-12-08T10:00:00Z",
            "native_model_interval_seconds": 10800,
            "provider_update_interval_seconds": 43200,
            "provider_data_end_time_utc": "2026-12-13T00:00:00Z",
            "metadata_source_url": "https://openmeteo.s3.amazonaws.com/data/cams_global/static/meta.json",
        },
        "data": {
            "timezone": "GMT",
            "utc_offset_seconds": 0,
            "hourly_units": {"pm2_5": "µg/m³"},
            "hourly": {
                "time": ["2026-12-08T00:00", "2026-12-08T01:00"],
                "pm2_5": [10.0, 11.0],
            },
        },
    }

    metadata = normalize_meteo_records(source_record)[0]["metadata"]

    assert metadata["provider_model"] == "cams_global"
    assert metadata["provider_model_metadata_status"] == "available"
    assert metadata["provider_model_metadata_binding_status"] == (
        "latest_model_metadata_not_bound_to_individual_response"
    )
    assert metadata["provider_model_metadata_observed_at_utc"] == "2026-12-08T10:00:00Z"
    assert metadata["provider_run_initialisation_utc"] == "2026-12-08T00:00:00Z"
    # The latest model metadata is not tied to this exact response. Its
    # native cadence must not be used to label the response as interpolated.
    assert metadata["native_model_interval_seconds"] == "10800"
    assert metadata["returned_time_step_seconds"] == "3600"
    assert metadata["interpolation_semantics"] == "unknown"

    bound_record = {
        **source_record,
        "provider_model_metadata": {
            **source_record["provider_model_metadata"],
            "metadata_binding_status": "bound_to_response",
            "provider_run_id": "cams-global-run-20261208T0000Z",
        },
    }
    bound_metadata = normalize_meteo_records(bound_record)[0]["metadata"]
    assert bound_metadata["interpolation_semantics"] == "provider_interpolated"
