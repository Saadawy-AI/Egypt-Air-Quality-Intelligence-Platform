import json
from datetime import datetime, timezone

import pytest

from ingestion.utils.registry_observation import build_registry_observation
from ingestion.utils.source_envelope import build_source_envelope


def row(**overrides):
    batch_ref = "sbr1-" + "1" * 32
    run_ref = "eaqi_local_ingestion:scheduled__2026-12-08T08:00:00+00:00"
    envelope = build_source_envelope(
        source_code="openaq",
        dataset="openaq_measurements",
        source_batch_ref=batch_ref,
        extraction_run_ref=run_ref,
        retrieved_at_utc="2026-12-08T08:30:00Z",
        retrieval_mode="latest",
        endpoint="/locations/100/latest",
        request_parameters={"location_id": 100},
        response_payload={"results": []},
    )
    value = {
        "source": "openaq",
        "source_dataset": "openaq_measurements",
        "record_id": "m1-" + "a" * 64,
        "content_fingerprint": "c2-" + "b" * 64,
        "source_batch_ref": batch_ref,
        "extraction_run_ref": run_ref,
        "source_envelope_json": json.dumps(envelope),
        "event_time": datetime(2026, 12, 8, 8, tzinfo=timezone.utc),
    }
    value.update(overrides)
    return value


def test_builds_postgres_compatible_observation_from_typed_silver_row():
    result = build_registry_observation(row(), observed_at_utc="2026-12-08T09:00:00Z")
    assert result["content_fingerprint"] == "b" * 64
    assert result["batch_ref"] == "sbr1-" + "1" * 32
    assert result["event_time_utc"].utcoffset().total_seconds() == 0
    assert result["observed_at_utc"].utcoffset().total_seconds() == 0


@pytest.mark.parametrize(
    "overrides, message",
    [
        (
            {"source": "open_meteo_weather", "source_dataset": "weather"},
            "only contract-qualified",
        ),
        ({"content_fingerprint": "p2-" + "b" * 64}, "only versioned OpenAQ c2"),
        ({"content_fingerprint": None}, "only versioned OpenAQ c2"),
        ({"source_batch_ref": None}, "persisted source_batch_ref"),
        ({"source_batch_ref": "silver:batch:7"}, "persisted source_batch_ref"),
        ({"event_time": datetime(2026, 12, 8, 8)}, "event_time must be timezone-aware"),
        ({"source_envelope_json": "{}"}, "source_envelope_json is invalid"),
    ],
)
def test_rejects_unqualified_registry_observations(overrides, message):
    with pytest.raises(ValueError, match=message):
        build_registry_observation(
            row(**overrides), observed_at_utc="2026-12-08T09:00:00Z"
        )


def test_rejects_flattened_batch_ref_that_disagrees_with_envelope():
    with pytest.raises(
        ValueError, match="does not match source envelope: source_batch_ref"
    ):
        build_registry_observation(
            row(source_batch_ref="sbr1-" + "2" * 32),
            observed_at_utc="2026-12-08T09:00:00Z",
        )


def test_rejects_extraction_run_ref_that_disagrees_with_envelope():
    with pytest.raises(
        ValueError, match="does not match source envelope: extraction_run_ref"
    ):
        build_registry_observation(
            row(extraction_run_ref="other-run"),
            observed_at_utc="2026-12-08T09:00:00Z",
        )


def test_rejects_naive_observation_timestamp():
    with pytest.raises(ValueError, match="observed_at_utc must be timezone-aware"):
        build_registry_observation(row(), observed_at_utc=datetime(2026, 12, 8, 9))
