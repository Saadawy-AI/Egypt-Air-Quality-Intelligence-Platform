import pytest

from ingestion.processors.normalizer import (
    normalize_meteo_records,
    normalize_openaq_measurement,
)
from ingestion.utils.time_contract import to_reporting_timezone


def test_cairo_reporting_timezone_uses_standard_time_in_winter():
    value = to_reporting_timezone("2026-01-15T12:00:00Z")
    assert value.isoformat() == "2026-01-15T14:00:00+02:00"


def test_cairo_reporting_timezone_uses_daylight_time_in_summer():
    value = to_reporting_timezone("2026-07-15T12:00:00Z")
    assert value.isoformat() == "2026-07-15T15:00:00+03:00"


@pytest.mark.parametrize(
    ("utc_value", "expected"),
    [
        ("2026-04-23T21:59:00Z", "2026-04-23T23:59:00+02:00"),
        ("2026-04-23T22:00:00Z", "2026-04-24T01:00:00+03:00"),
        ("2026-10-29T20:59:00Z", "2026-10-29T23:59:00+03:00"),
        ("2026-10-29T21:00:00Z", "2026-10-29T23:00:00+02:00"),
    ],
)
def test_cairo_reporting_projection_obeys_2026_dst_transitions(utc_value, expected):
    assert to_reporting_timezone(utc_value).isoformat() == expected


@pytest.mark.parametrize(
    "value",
    [None, "", "2026-07-15T12:00:00", "not-a-timestamp"],
)
def test_reporting_projection_rejects_missing_or_naive_instants(value):
    with pytest.raises(ValueError):
        to_reporting_timezone(value)


def test_reporting_projection_rejects_unknown_iana_timezone():
    with pytest.raises(ValueError, match="Unknown IANA"):
        to_reporting_timezone("2026-07-15T12:00:00Z", "Egypt/Cairo")


@pytest.mark.parametrize(
    "utc_value",
    [None, "", "2026-12-07T08:00:00", "2026-12-07T10:00:00+02:00"],
)
def test_openaq_rejects_missing_naive_or_non_utc_event_time(utc_value):
    measurement = {
        "value": 12.0,
        "datetime": {
            "utc": utc_value,
            "local": "2026-12-07T10:00:00+02:00",
        },
    }
    sensor = {"parameter": {"name": "pm25", "units": "ug/m3"}}

    with pytest.raises(ValueError, match="OpenAQ"):
        normalize_openaq_measurement(measurement, {}, sensor)


def test_openaq_normalizer_canonicalizes_explicit_utc_timestamp():
    measurement = {
        "value": 12.0,
        "datetime": {
            "utc": "2026-12-07T08:00:00Z",
            "local": "2026-12-07T10:00:00+02:00",
        },
    }
    sensor = {"id": 10, "parameter": {"name": "pm25", "units": "ug/m3"}}

    result = normalize_openaq_measurement(measurement, {}, sensor)

    assert result["timestamp"] == "2026-12-07T08:00:00Z"
    assert result["metadata"]["datetime_local"] == "2026-12-07T10:00:00+02:00"
    assert result["metadata"]["event_time_cairo"] == "2026-12-07T10:00:00+02:00"
    assert result["metadata"]["reporting_timezone"] == "Africa/Cairo"


def test_open_meteo_normalizer_adds_cairo_projection_without_changing_utc_instant():
    record = {
        "source": "open_meteo_air_quality",
        "governorate": "Cairo",
        "governorate_ar": "القاهرة",
        "latitude": 30.0,
        "longitude": 31.0,
        "requested_domain": "cams_global",
        "provider_model_metadata": {},
        "data": {
            "hourly": {
                "time": ["2026-07-15T12:00"],
                "pm2_5": [12.5],
                "us_aqi": [55],
            },
            "hourly_units": {"pm2_5": "μg/m³"},
            "timezone": "UTC",
            "utc_offset_seconds": 0,
        },
    }

    result = normalize_meteo_records(record)

    assert len(result) == 1
    assert result[0]["timestamp"] == "2026-07-15T12:00:00Z"
    assert result[0]["metadata"]["event_time_cairo"] == "2026-07-15T15:00:00+03:00"
    assert result[0]["metadata"]["reporting_timezone"] == "Africa/Cairo"
