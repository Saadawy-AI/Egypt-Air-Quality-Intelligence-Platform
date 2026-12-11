import hashlib
import json

from ingestion.utils.provider_vintage_metadata import (
    extract_open_meteo_vintage_metadata,
)


def base_record():
    body = b'{"hourly":{"pm2_5":[10]}}'
    return {
        "source": "open_meteo_air_quality",
        "retrieved_at_utc": "2026-12-10T10:00:00Z",
        "response_metadata": {
            "binding_status": "bound_to_exact_http_response",
            "http_status": 200,
            "response_received_at_utc": "2026-12-10T10:00:00Z",
            "response_body_sha256": hashlib.sha256(body).hexdigest(),
            "response_body_bytes": len(body),
            "response_headers_allowlisted": {"date": "Wed, 10 Dec 2026 10:00:00 GMT"},
        },
        "provider_model_metadata": {
            "metadata_status": "available",
            "metadata_binding_status": "latest_model_metadata_not_bound_to_individual_response",
            "provider_model_code": "cams_global",
            "provider_run_initialisation_utc": "2026-12-10T00:00:00Z",
            "provider_run_available_at_utc": "2026-12-10T06:00:00Z",
        },
        "data": {
            "hourly": {"time": ["2026-12-10T10:00"], "pm2_5": [10.0]},
            "hourly_units": {"time": "iso8601", "pm2_5": "μg/m³"},
        },
    }


def test_preserves_raw_response_hash_but_does_not_promote_unbound_latest_run():
    result = extract_open_meteo_vintage_metadata(
        base_record(),
        ingestion_observed_at_utc="2026-12-10T10:00:01Z",
    )
    assert result["retrieved_at_utc"] == "2026-12-10T10:00:00Z"
    assert result["ingestion_observed_at_utc"] == "2026-12-10T10:00:01Z"
    assert (
        result["raw_sha256"] == hashlib.sha256(b'{"hourly":{"pm2_5":[10]}}').hexdigest()
    )
    assert result["raw_response_bytes"] == len(b'{"hourly":{"pm2_5":[10]}}')
    assert result["available_at_utc"] is None
    assert result["availability_verified"] is False
    assert result["model_run_id"] is None
    assert result["provider_run_available_at_utc_observed"] == "2026-12-10T06:00:00Z"
    assert result["hourly_units"]["pm2_5"] == "μg/m³"


def test_only_response_bound_run_with_past_availability_can_be_verified():
    record = base_record()
    record["provider_model_metadata"].update(
        {
            "metadata_binding_status": "bound_to_response",
            "provider_run_id": "provider-run-123",
        }
    )
    result = extract_open_meteo_vintage_metadata(record)
    assert result["availability_verified"] is True
    assert result["model_run_id"] == "provider-run-123"
    assert result["available_at_utc"] == "2026-12-10T06:00:00Z"


def test_future_provider_availability_is_not_verified():
    record = base_record()
    record["provider_model_metadata"].update(
        {
            "metadata_binding_status": "bound_to_response",
            "provider_run_id": "provider-run-123",
            "provider_run_available_at_utc": "2026-12-10T11:00:00Z",
        }
    )
    result = extract_open_meteo_vintage_metadata(record)
    assert result["availability_verified"] is False
    assert result["available_at_utc"] is None
    assert result["model_run_id"] is None


def test_normalized_kafka_record_uses_nested_metadata_and_units_json():
    record = {
        "metadata": {
            "retrieved_at_utc": "2026-12-10T10:00:00Z",
            "http_response_metadata": {
                "binding_status": "bound_to_exact_http_response",
                "response_body_sha256": "a" * 64,
                "response_body_bytes": 50,
            },
            "provider_model_metadata_observed": {
                "metadata_binding_status": "latest_model_metadata_not_bound_to_individual_response",
                "provider_model_code": "cams_global",
            },
            "hourly_units_json": json.dumps({"temperature_2m": "°C"}),
        }
    }
    result = extract_open_meteo_vintage_metadata(record)
    assert result["retrieved_at_utc"] == "2026-12-10T10:00:00Z"
    assert result["raw_sha256"] == "a" * 64
    assert result["hourly_units"]["temperature_2m"] == "°C"
    assert result["availability_verified"] is False
