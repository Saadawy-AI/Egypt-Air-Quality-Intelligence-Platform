from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest

from ingestion.utils.cross_batch_identity_registry import CrossBatchIdentityRegistry


def record(
    *,
    record_id="m1-event-1",
    fingerprint="c1-content-a",
    batch_ref="silver:openaq:1",
    dataset="openaq_measurements",
    source_code="openaq",
    event_time_utc="2026-12-08T08:00:00Z",
    observed_at_utc="2026-12-08T09:00:00Z",
):
    return {
        "dataset": dataset,
        "record_id": record_id,
        "content_fingerprint": fingerprint,
        "batch_ref": batch_ref,
        "source_code": source_code,
        "event_time_utc": event_time_utc,
        "observed_at_utc": observed_at_utc,
    }


def test_registry_persists_and_detects_same_content_across_batches(tmp_path):
    path = tmp_path / "state" / "identity.sqlite"
    first = CrossBatchIdentityRegistry(path)
    assert first.register_batch([record()])[0]["status"] == "NEW_IDENTITY"
    assert first.register_batch([record()])[0]["status"] == "SAME_BATCH_REPLAY"

    second = CrossBatchIdentityRegistry(path)
    result = second.register_batch([record(batch_ref="silver:openaq:2")])[0]
    assert result["status"] == "DUPLICATE_SAME_CONTENT_CROSS_BATCH"
    assert second.summary() == {
        "schema_version": 1,
        "identities": 1,
        "fingerprints": 1,
        "conflicting_identities": 0,
        "same_content_seen_in_multiple_batches": 1,
    }


def test_registry_detects_cross_batch_content_conflict_without_overwriting(tmp_path):
    registry = CrossBatchIdentityRegistry(tmp_path / "registry.sqlite")
    registry.register_batch([record()])
    result = registry.register_batch(
        [record(fingerprint="c1-content-b", batch_ref="silver:openaq:2")]
    )[0]

    assert result["status"] == "CONTENT_CONFLICT_CROSS_BATCH"
    assert registry.summary()["conflicting_identities"] == 1
    conflicts = registry.conflicts()
    assert len(conflicts) == 2
    assert {item["content_fingerprint"] for item in conflicts} == {
        "c1-content-a",
        "c1-content-b",
    }


def test_registry_detects_conflicting_payload_inside_same_batch(tmp_path):
    registry = CrossBatchIdentityRegistry(tmp_path / "registry.sqlite")
    registry.register_batch([record()])
    result = registry.register_batch([record(fingerprint="c1-content-b")])[0]
    assert result["status"] == "CONTENT_CONFLICT_SAME_BATCH"
    assert registry.summary()["conflicting_identities"] == 1


def test_registry_scopes_identity_by_dataset(tmp_path):
    registry = CrossBatchIdentityRegistry(tmp_path / "registry.sqlite")
    registry.register_batch([record(dataset="dataset_a")])
    result = registry.register_batch(
        [record(dataset="dataset_b", batch_ref="batch-2")]
    )[0]
    assert result["status"] == "NEW_IDENTITY"
    assert registry.summary()["identities"] == 2


def test_registry_batch_registration_rolls_back_on_identity_contract_drift(tmp_path):
    registry = CrossBatchIdentityRegistry(tmp_path / "registry.sqlite")
    batch = [
        record(record_id="new-id"),
        record(
            record_id="new-id",
            fingerprint="c1-other",
            event_time_utc="2026-12-08T08:01:00Z",
            batch_ref="silver:openaq:2",
        ),
    ]
    with pytest.raises(ValueError, match="identity contract drift"):
        registry.register_batch(batch)
    assert registry.summary()["identities"] == 0
    assert registry.summary()["fingerprints"] == 0


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"dataset": "x"},
        {
            "dataset": "x",
            "record_id": "r",
            "content_fingerprint": "f",
            "batch_ref": "b",
            "source_code": "s",
            "observed_at_utc": "2026-12-08T09:00:00",
        },
    ],
)
def test_registry_rejects_incomplete_or_naive_records_atomically(tmp_path, bad):
    registry = CrossBatchIdentityRegistry(tmp_path / "registry.sqlite")
    with pytest.raises(ValueError):
        registry.register_batch([record(), bad])
    assert registry.summary()["identities"] == 0


def test_registry_rejects_remote_and_in_memory_paths(tmp_path):
    with pytest.raises(ValueError, match="local persistent"):
        CrossBatchIdentityRegistry(
            "abfss://container@account.dfs.core.windows.net/registry.db"
        )
    with pytest.raises(ValueError, match="local persistent"):
        CrossBatchIdentityRegistry(":memory:")


def test_registry_requires_stable_source_and_event_identity(tmp_path):
    registry = CrossBatchIdentityRegistry(tmp_path / "registry.sqlite")
    registry.register_batch([record()])
    with pytest.raises(ValueError, match="identity contract drift"):
        registry.register_batch(
            [record(source_code="open_meteo_air_quality", batch_ref="silver:other:1")]
        )


def test_registry_serializes_concurrent_batch_writers(tmp_path):
    path = tmp_path / "registry.sqlite"
    registries = [CrossBatchIdentityRegistry(path) for _ in range(4)]

    def write(index):
        return registries[index].register_batch(
            [record(batch_ref=f"silver:openaq:{index + 1}")]
        )[0]["status"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(write, range(4)))

    assert statuses.count("NEW_IDENTITY") == 1
    assert statuses.count("DUPLICATE_SAME_CONTENT_CROSS_BATCH") == 3
    assert registries[0].summary()["same_content_seen_in_multiple_batches"] == 1


def test_registry_normalizes_observation_timestamps_to_utc(tmp_path):
    registry = CrossBatchIdentityRegistry(tmp_path / "registry.sqlite")
    item = record(observed_at_utc=datetime(2026, 12, 8, 11, 0, tzinfo=timezone.utc))
    assert registry.register_batch([item])[0]["status"] == "NEW_IDENTITY"


def test_same_batch_conflict_takes_precedence_over_cross_batch_duplicate(tmp_path):
    registry = CrossBatchIdentityRegistry(tmp_path / "registry.sqlite")
    registry.register_batch([record(fingerprint="c1-content-a", batch_ref="batch-1")])
    registry.register_batch([record(fingerprint="c1-content-b", batch_ref="batch-2")])
    result = registry.register_batch(
        [record(fingerprint="c1-content-a", batch_ref="batch-2")]
    )[0]
    assert result["status"] == "CONTENT_CONFLICT_SAME_BATCH"
