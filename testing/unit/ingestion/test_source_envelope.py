from datetime import datetime, timezone

import pytest

from ingestion.utils.source_envelope import (
    build_source_envelope,
    derive_source_batch_ref,
    response_sha256,
    validate_source_envelope,
)


def build(**overrides):
    args = {
        "source_code": "open_meteo_air_quality",
        "dataset": "air_quality",
        "source_batch_ref": "extract-2026-12-08-001",
        "extraction_run_ref": "run-001",
        "retrieved_at_utc": datetime(2026, 12, 8, tzinfo=timezone.utc),
        "retrieval_mode": "realtime",
        "endpoint": "/v1/air-quality",
        "request_parameters": {"latitude": 30.0, "longitude": 31.0},
        "response_payload": {"hourly": {"time": ["2026-12-08T00:00"], "pm2_5": [10.2]}},
    }
    args.update(overrides)
    return build_source_envelope(**args)


def test_source_batch_ref_is_stable_for_retry_but_changes_for_new_run():
    scope = {
        "source_code": "open_meteo_air_quality",
        "dataset": "air_quality",
        "endpoint": "/v1/air-quality",
        "retrieval_mode": "forecast",
        "request_parameters": {"latitude": 30.0, "longitude": 31.0},
    }
    first = derive_source_batch_ref(extraction_run_ref="scheduled__run+00:00", **scope)
    retry = derive_source_batch_ref(extraction_run_ref="scheduled__run+00:00", **scope)
    next_run = derive_source_batch_ref(
        extraction_run_ref="scheduled__run+01:00", **scope
    )
    changed_scope = derive_source_batch_ref(
        extraction_run_ref="scheduled__run+00:00",
        **{**scope, "request_parameters": {"latitude": 31.0, "longitude": 32.0}},
    )
    changed_mode = derive_source_batch_ref(
        extraction_run_ref="scheduled__run+00:00",
        **{**scope, "retrieval_mode": "realtime"},
    )

    assert first == retry
    assert first != next_run
    assert first != changed_scope
    assert first != changed_mode


def test_source_envelope_separates_occurrence_reference_from_response_hash():
    first = build()
    second = build(
        source_batch_ref="extract-2026-12-08-002",
        retrieved_at_utc=datetime(2026, 12, 8, 1, tzinfo=timezone.utc),
    )
    assert first["source_batch_ref"] != second["source_batch_ref"]
    assert first["response_content_sha256"] == second["response_content_sha256"]


def test_source_envelope_retry_reuses_occurrence_reference():
    first = build()
    retry = build()
    assert first["source_batch_ref"] == retry["source_batch_ref"]
    assert first["response_content_sha256"] == retry["response_content_sha256"]


def test_source_envelope_content_hash_changes_when_payload_changes():
    assert response_sha256({"v": 1}) != response_sha256({"v": 2})


def test_source_envelope_is_validated_and_round_trips():
    envelope = build()
    assert validate_source_envelope(envelope) == envelope


@pytest.mark.parametrize("source_batch_ref", ["", "../bad", "x" * 201, None])
def test_source_envelope_rejects_invalid_occurrence_reference(source_batch_ref):
    with pytest.raises(ValueError, match="source_batch_ref"):
        build(source_batch_ref=source_batch_ref)


def test_source_envelope_rejects_naive_retrieval_timestamp():
    with pytest.raises(ValueError, match="explicit UTC offset"):
        build(retrieved_at_utc="2026-12-08T00:00:00")


def test_source_envelope_rejects_dataset_source_mismatch():
    with pytest.raises(ValueError, match="dataset mismatch"):
        build(dataset="weather")


def test_source_envelope_rejects_tampered_digest():
    envelope = build()
    envelope["response_content_sha256"] = "not-a-hash"
    with pytest.raises(ValueError, match="lowercase SHA-256"):
        validate_source_envelope(envelope)
