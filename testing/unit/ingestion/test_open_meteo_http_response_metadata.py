import hashlib

from ingestion.utils.http_response_metadata import capture_http_response_metadata


class FakeResponse:
    status_code = 200
    url = "https://api.open-meteo.com/v1/forecast?latitude=30&token=secret"
    content = b'{"hourly":{"time":["2026-12-09T10:00"],"pm2_5":[12.3]}}'
    headers = {
        "Date": "Wed, 09 Dec 2026 10:00:00 GMT",
        "Content-Type": "application/json",
        "Set-Cookie": "session=secret",
        "Authorization": "Bearer secret",
    }


def test_captures_exact_response_metadata_without_query_or_sensitive_headers():
    result = capture_http_response_metadata(
        FakeResponse(),
        request_started_at_utc="2026-12-09T09:59:59Z",
        response_received_at_utc="2026-12-09T10:00:00Z",
    )
    assert result["binding_status"] == "bound_to_exact_http_response"
    assert result["http_status"] == 200
    assert (
        result["response_body_sha256"]
        == hashlib.sha256(FakeResponse.content).hexdigest()
    )
    assert result["response_body_bytes"] == len(FakeResponse.content)
    assert result["response_url_origin_path"] == (
        "https://api.open-meteo.com/v1/forecast"
    )
    assert result["response_headers_allowlisted"] == {
        "date": "Wed, 09 Dec 2026 10:00:00 GMT",
        "content-type": "application/json",
    }
    assert "secret" not in str(result)


def test_missing_response_url_is_not_fabricated():
    class MinimalResponse:
        status_code = 200
        headers = {}

    result = capture_http_response_metadata(
        MinimalResponse(),
        request_started_at_utc="2026-12-09T09:59:59Z",
        response_received_at_utc="2026-12-09T10:00:00Z",
    )
    assert result["response_url_origin_path"] is None
    assert result["response_body_sha256"] is None
    assert result["response_body_bytes"] is None


def test_both_clients_bind_http_metadata_to_their_exact_response(monkeypatch):
    from ingestion.open_meteo_air_quality.client import OpenMeteoAirQualityClient
    from ingestion.open_meteo_weather.client import OpenMeteoWeatherClient

    class Response:
        status_code = 200
        url = "https://api.open-meteo.com/v1/test?latitude=30"
        headers = {"Date": "Wed, 09 Dec 2026 10:00:00 GMT"}

        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True}

    for client_class in (OpenMeteoAirQualityClient, OpenMeteoWeatherClient):
        client = client_class()
        monkeypatch.setattr(client.session, "get", lambda *args, **kwargs: Response())
        assert client._get({"latitude": 30}) == {"ok": True}
        captured = client._last_response_metadata
        assert captured["binding_status"] == "bound_to_exact_http_response"
        assert captured["http_status"] == 200
        assert captured["response_url_origin_path"] == (
            "https://api.open-meteo.com/v1/test"
        )
        assert captured["response_headers_allowlisted"]["date"]
        client.close()
