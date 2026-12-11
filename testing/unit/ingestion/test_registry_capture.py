import json
from datetime import datetime, timezone

import pytest

from ingestion.utils.registry_capture import capture_registry_partition
from ingestion.utils.source_envelope import build_source_envelope


class RecordingRegistry:
    def __init__(self, *, fail_on_call=None, wrong_result_count=False):
        self.calls = []
        self.fail_on_call = fail_on_call
        self.wrong_result_count = wrong_result_count

    def register_batch(self, records):
        self.calls.append(records)
        if self.fail_on_call == len(self.calls):
            raise RuntimeError("database transaction failed")
        results = [{"status": "NEW_IDENTITY"} for _ in records]
        return results[:-1] if self.wrong_result_count else results


def observation(index):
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
        response_payload={"record": index},
    )
    return {
        "source": "openaq",
        "source_dataset": "openaq_measurements",
        "record_id": "m1-" + f"{index:064x}",
        "content_fingerprint": "c2-" + f"{index + 100:064x}",
        "source_batch_ref": batch_ref,
        "extraction_run_ref": run_ref,
        "source_envelope_json": json.dumps(envelope),
        "event_time": datetime(2026, 12, 8, 8, tzinfo=timezone.utc),
    }


def test_capture_chunks_records_and_aggregates_statuses():
    registry = RecordingRegistry()
    result = capture_registry_partition(
        [observation(i) for i in range(5)],
        registry,
        observed_at_utc="2026-12-08T09:00:00Z",
        chunk_size=2,
    )
    assert [len(call) for call in registry.calls] == [2, 2, 1]
    assert result == {"registered_observations": 5, "NEW_IDENTITY": 5}


def test_capture_empty_partition_does_not_open_registry_transaction():
    registry = RecordingRegistry()
    assert capture_registry_partition(
        [], registry, observed_at_utc="2026-12-08T09:00:00Z"
    ) == {"registered_observations": 0}
    assert registry.calls == []


def test_capture_propagates_database_failure_for_spark_task_retry():
    registry = RecordingRegistry(fail_on_call=2)
    with pytest.raises(RuntimeError, match="database transaction failed"):
        capture_registry_partition(
            [observation(i) for i in range(5)],
            registry,
            observed_at_utc="2026-12-08T09:00:00Z",
            chunk_size=2,
        )
    assert len(registry.calls) == 2


def test_capture_rejects_invalid_chunk_before_any_registry_write():
    registry = RecordingRegistry()
    with pytest.raises(ValueError, match="chunk_size"):
        capture_registry_partition(
            [observation(1)],
            registry,
            observed_at_utc="2026-12-08T09:00:00Z",
            chunk_size=0,
        )
    assert registry.calls == []


def test_capture_validates_full_chunk_before_registry_write():
    invalid = observation(2)
    invalid["content_fingerprint"] = "not-a-sha256"
    registry = RecordingRegistry()
    with pytest.raises(ValueError, match="only versioned OpenAQ c2"):
        capture_registry_partition(
            [observation(1), invalid],
            registry,
            observed_at_utc="2026-12-08T09:00:00Z",
            chunk_size=2,
        )
    assert registry.calls == []


def test_capture_rejects_naive_observation_timestamp_before_write():
    registry = RecordingRegistry()
    with pytest.raises(ValueError, match="observed_at_utc must be timezone-aware"):
        capture_registry_partition(
            [observation(1)],
            registry,
            observed_at_utc=datetime(2026, 12, 8, 9),
        )
    assert registry.calls == []


def test_capture_rejects_registry_result_count_mismatch():
    registry = RecordingRegistry(wrong_result_count=True)
    with pytest.raises(RuntimeError, match="result count"):
        capture_registry_partition(
            [observation(1)],
            registry,
            observed_at_utc="2026-12-08T09:00:00Z",
        )
