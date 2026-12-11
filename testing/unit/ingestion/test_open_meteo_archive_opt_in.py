import pytest

from ingestion.common import open_meteo_pipeline as pipeline


def test_archive_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ENABLED", raising=False)
    monkeypatch.delenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ROOT", raising=False)
    monkeypatch.setattr(pipeline, "normalize_meteo_records", lambda record: [])
    calls = []
    monkeypatch.setattr(
        pipeline,
        "write_snapshot",
        lambda *args: calls.append(args),
    )

    valid, rejected = pipeline.process_meteo_records(
        [{"source": "open_meteo_air_quality"}]
    )

    assert valid == []
    assert rejected == []
    assert calls == []


def test_enabled_archive_writes_before_normalization(monkeypatch, tmp_path):
    monkeypatch.setenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ENABLED", "true")
    monkeypatch.setenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ROOT", str(tmp_path))
    order = []
    monkeypatch.setattr(
        pipeline,
        "write_snapshot",
        lambda record, root, run_ref: order.append(("archive", record, root, run_ref)),
    )
    monkeypatch.setattr(
        pipeline,
        "normalize_meteo_records",
        lambda record: order.append(("normalize",)) or [],
    )

    valid, rejected = pipeline.process_meteo_records(
        [{"source": "open_meteo_air_quality"}],
        extraction_run_ref="unit-test-run",
    )

    assert valid == []
    assert rejected == []
    assert order[0][0] == "archive"
    assert order[0][3] == "unit-test-run"
    assert order[1] == ("normalize",)


@pytest.mark.parametrize("missing", ["root", "run_ref"])
def test_enabled_archive_fails_closed_when_configuration_missing(
    monkeypatch, tmp_path, missing
):
    monkeypatch.setenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ENABLED", "true")
    monkeypatch.setenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ROOT", str(tmp_path))
    run_ref = "unit-test-run"
    if missing == "root":
        monkeypatch.delenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ROOT")
    else:
        run_ref = None

    monkeypatch.setattr(pipeline, "normalize_meteo_records", lambda record: [])

    valid, rejected = pipeline.process_meteo_records(
        [{"source": "open_meteo_air_quality"}],
        extraction_run_ref=run_ref,
    )

    assert valid == []
    assert len(rejected) == 1
    assert "Normalization failed" in rejected[0]["errors"][0]


def test_http_and_provider_metadata_are_propagated_to_normalized_records(monkeypatch):
    monkeypatch.delenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ENABLED", raising=False)
    monkeypatch.setattr(
        pipeline,
        "SOURCE_REGISTRY",
        {"open_meteo_air_quality": {"dataset": "air_quality"}},
    )
    monkeypatch.setattr(
        pipeline,
        "derive_source_batch_ref",
        lambda **kwargs: "stable-batch-ref",
    )
    monkeypatch.setattr(
        pipeline,
        "build_source_envelope",
        lambda **kwargs: {
            "source_batch_ref": "stable-batch-ref",
            "extraction_run_ref": kwargs["extraction_run_ref"],
            "envelope_version": "1.0",
            "retrieved_at_utc": "2026-12-09T10:00:00Z",
            "response_content_sha256": "a" * 64,
            "retrieval_mode": "forecast",
        },
    )
    monkeypatch.setattr(
        pipeline,
        "normalize_meteo_records",
        lambda record: [{"metadata": {}}],
    )
    monkeypatch.setattr(pipeline, "get_validation_errors", lambda record: [])

    response_metadata = {
        "binding_status": "bound_to_exact_http_response",
        "http_status": 200,
    }
    provider_metadata = {
        "metadata_status": "available",
        "metadata_binding_status": "latest_model_metadata_not_bound_to_individual_response",
    }
    valid, rejected = pipeline.process_meteo_records(
        [
            {
                "source": "open_meteo_air_quality",
                "governorate": "Cairo",
                "endpoint": "https://air-quality-api.open-meteo.com/v1/air-quality",
                "request_parameters": {"timezone": "UTC"},
                "retrieved_at_utc": "2026-12-09T10:00:00Z",
                "data": {"hourly": {"time": ["2026-12-09T10:00"]}},
                "response_metadata": response_metadata,
                "provider_model_metadata": provider_metadata,
            }
        ],
        extraction_run_ref="unit-run",
    )

    assert rejected == []
    assert len(valid) == 1
    assert valid[0]["metadata"]["http_response_metadata"] == response_metadata
    assert valid[0]["metadata"]["provider_model_metadata_observed"] == provider_metadata


def test_archive_writer_is_available_from_the_ingestion_runtime_package(tmp_path):
    import base64
    import hashlib
    import json

    from ingestion.utils.forecast_vintage_archive import write_archive_manifest

    raw_body = b'{"hourly":{"time":["2026-12-11T00:00"]}}'
    raw_body_b64 = base64.b64encode(raw_body).decode("ascii")
    source_record = {
        "source": "open_meteo_air_quality",
        "governorate": "Cairo",
        "latitude": 30.0,
        "longitude": 31.0,
        "endpoint": "https://example.invalid/v1/air-quality",
        "request_parameters": {"timezone": "UTC", "forecast_days": 5},
        "retrieved_at_utc": "2026-12-11T00:00:00Z",
        "provider_model_metadata": {
            "metadata_status": "available",
            "metadata_binding_status": (
                "latest_model_metadata_not_bound_to_individual_response"
            ),
            "provider_run_initialisation_utc": "2026-12-10T18:00:00Z",
            "provider_run_available_at_utc": "2026-12-10T21:00:00Z",
        },
        "response_metadata": {
            "binding_status": "bound_to_exact_http_response",
            "http_status": 200,
            "response_received_at_utc": "2026-12-11T00:00:00Z",
            "response_body_sha256": hashlib.sha256(raw_body).hexdigest(),
            "response_body_bytes": len(raw_body),
        },
        "raw_response_body_base64": raw_body_b64,
        "data": {
            "hourly": {
                "time": ["2026-12-11T00:00", "2026-12-11T01:00"],
                "pm2_5": [10.0, 11.0],
            },
            "hourly_units": {"time": "iso8601", "pm2_5": "ug/m3"},
        },
    }

    saved = pipeline.write_snapshot(source_record, tmp_path, "runtime-import-test")
    snapshot = json.loads(saved.read_text(encoding="utf-8"))

    assert saved.exists()
    assert snapshot["point_in_time_eligible"] is False
    assert (
        "provider_run_metadata_not_bound_to_exact_response"
        in snapshot["point_in_time_block_reasons"]
    )
    assert snapshot["raw_response_body_sha256"] == hashlib.sha256(raw_body).hexdigest()
    assert snapshot["raw_response_body_base64"] == raw_body_b64
    assert snapshot["raw_response_body_bytes"] == len(raw_body)
    manifest_path = write_archive_manifest(tmp_path, "runtime-import-test")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["snapshot_count"] == 1
    assert manifest["raw_http_body_preserved_count"] == 1
    assert manifest["point_in_time_eligible_count"] == 0
