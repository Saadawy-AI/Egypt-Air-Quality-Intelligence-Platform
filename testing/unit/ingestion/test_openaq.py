from unittest.mock import Mock

import pytest

from ingestion.openaq.client import (
    OpenAQClient,
    OpenAQTransientError,
)


def test_get_rejects_non_object_json_payload():
    client = OpenAQClient.__new__(OpenAQClient)
    client.base_url = "https://api.openaq.org/v3"
    client.timeout = 10
    response = Mock(status_code=200)
    response.json.return_value = []
    client.session = Mock()
    client.session.get.return_value = response

    with pytest.raises(OpenAQTransientError, match="invalid JSON payload"):
        OpenAQClient._get.__wrapped__(client, "/locations")

    client.session.get.assert_called_once()


def test_get_hourly_measurements_uses_preferred_hours_endpoint(monkeypatch):
    client = OpenAQClient.__new__(OpenAQClient)
    captured = {}

    def fake_get_all_pages(endpoint, params):
        captured["endpoint"] = endpoint
        captured["params"] = params
        return [{"value": 12.5}]

    monkeypatch.setattr(client, "_get_all_pages", fake_get_all_pages)

    result = client.get_hourly_measurements(
        sensor_id=123,
        date_from="2026-11-01T00:00:00Z",
        date_to="2026-11-02T00:00:00Z",
    )

    assert result == [{"value": 12.5}]
    assert captured == {
        "endpoint": "/sensors/123/hours",
        "params": {
            "datetime_from": "2026-11-01T00:00:00Z",
            "datetime_to": "2026-11-02T00:00:00Z",
        },
    }


def test_get_captures_exact_response_body_hash_without_query_string():
    client = OpenAQClient.__new__(OpenAQClient)
    client.base_url = "https://api.openaq.org/v3"
    client.timeout = 10
    response = Mock(
        status_code=200,
        content=b'{"results":[{"id":1}]}',
        url="https://api.openaq.org/v3/locations?page=2&api_key=secret",
        headers={"Content-Type": "application/json", "X-API-Key": "must-not-copy"},
    )
    response.json.return_value = {"results": [{"id": 1}]}
    client.session = Mock()
    client.session.get.return_value = response

    payload = OpenAQClient._get.__wrapped__(client, "/locations", {"page": 2})

    assert payload == {"results": [{"id": 1}]}
    metadata = client._last_http_response_metadata
    assert metadata["binding_status"] == "bound_to_exact_http_response"
    assert len(metadata["response_body_sha256"]) == 64
    assert metadata["response_body_bytes"] == len(response.content)
    assert metadata["response_url_origin_path"] == "https://api.openaq.org/v3/locations"
    assert "X-API-Key" not in metadata["response_headers_allowlisted"]


def test_get_all_pages_binds_response_hashes_to_record_ranges():
    client = OpenAQClient.__new__(OpenAQClient)
    client.limit = 2
    client._response_batches_by_endpoint = {}
    page = {"number": 0}

    def fake_get(endpoint, params):
        page["number"] += 1
        client._last_http_response_metadata = {
            "binding_status": "bound_to_exact_http_response",
            "response_received_at_utc": f"2026-12-10T10:0{page['number']}:00Z",
            "response_body_sha256": str(page["number"]) * 64,
            "response_body_bytes": 50 + page["number"],
            "response_url_origin_path": "https://api.openaq.org/v3/locations",
        }
        return {
            "results": ([{"id": 1}, {"id": 2}] if page["number"] == 1 else [{"id": 3}])
        }

    client._get = fake_get
    records = client._get_all_pages("/locations", {"iso": "EG"})

    assert [row["id"] for row in records] == [1, 2, 3]
    batches = client.get_response_batches("/locations")
    assert [(row["record_start"], row["record_end"]) for row in batches] == [
        (0, 2),
        (2, 3),
    ]
    assert batches[0]["request_parameters"] == {"iso": "EG", "page": 1, "limit": 2}
