import json

from ingestion.utils.openaq_response_vintage import extract_openaq_response_vintage


def _descriptor(digest: str, received: str = "2026-12-10T10:00:00Z") -> dict:
    return {
        "binding_status": "bound_to_exact_http_response",
        "response_body_sha256": digest,
        "response_body_bytes": 100,
        "http_status": 200,
        "response_received_at_utc": received,
    }


def test_extracts_exact_measurement_response_evidence_without_claiming_availability():
    metadata = {
        "source_response_lineage_json": json.dumps(
            {
                "measurement_response": {
                    **_descriptor("a" * 64, "2026-12-10T10:01:00Z"),
                    "response_headers_allowlisted": {
                        "date": "Thu, 10 Dec 2026 10:01:00 GMT",
                        "etag": '"abc"',
                    },
                },
                "sensor_metadata_responses": [_descriptor("b" * 64)],
                "location_metadata_responses": [_descriptor("c" * 64)],
            }
        ),
    }

    result = extract_openaq_response_vintage(metadata)

    assert result["retrieved_at_utc"] == "2026-12-10T10:01:00.000000Z"
    assert result["raw_sha256"] == "a" * 64
    assert result["raw_response_bytes"] == 100
    assert result["http_response_binding_status"] == "bound_to_exact_http_response"
    assert result["sensor_metadata_response_count"] == 1
    assert result["sensor_metadata_response_sha256"] == ["b" * 64]
    assert result["location_metadata_response_count"] == 1
    assert result["location_metadata_response_sha256"] == ["c" * 64]
    assert result["lineage_complete"] is True
    assert result["availability_verified"] is False
    assert result["available_at_utc"] is None


def test_missing_or_malformed_measurement_response_evidence_fails_closed():
    for metadata in (
        {},
        {"source_response_lineage_json": "not-json"},
        {
            "source_response_lineage_json": json.dumps(
                {
                    "measurement_response": {
                        "binding_status": "bound_to_exact_http_response",
                        "response_received_at_utc": "2026-12-10T10:01:00",
                        "response_body_sha256": "not-a-hash",
                    },
                }
            )
        },
    ):
        result = extract_openaq_response_vintage(metadata)
        assert result["retrieved_at_utc"] is None
        assert result["raw_sha256"] is None
        assert result["lineage_complete"] is False
        assert result["availability_verified"] is False


def test_invalid_sensor_or_location_response_descriptor_breaks_complete_lineage():
    lineage = {
        "measurement_response": _descriptor("a" * 64),
        "sensor_metadata_responses": [_descriptor("b" * 64)],
        "location_metadata_responses": [_descriptor("c" * 64)],
    }
    lineage["sensor_metadata_responses"][0]["http_status"] = 500

    result = extract_openaq_response_vintage(
        {"source_response_lineage_json": json.dumps(lineage)}
    )

    assert result["retrieved_at_utc"] == "2026-12-10T10:00:00.000000Z"
    assert result["sensor_metadata_response_sha256"] == []
    assert result["location_metadata_response_sha256"] == ["c" * 64]
    assert result["lineage_complete"] is False
    assert result["availability_verified"] is False
