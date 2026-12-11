import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from ingestion.utils.postgres_identity_registry import (
    PostgresCrossBatchIdentityRegistry,
)


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def record(
    *,
    record_id="sensor-1:event-1",
    content="payload-a",
    batch_ref="bronze:openaq:batch-1",
    dataset="openaq_measurements",
    source_code="openaq",
    event_time_utc="2026-12-08T08:00:00Z",
    observed_at_utc="2026-12-08T09:00:00Z",
):
    return {
        "dataset": dataset,
        "record_id": record_id,
        "content_fingerprint": fingerprint(content),
        "batch_ref": batch_ref,
        "source_code": source_code,
        "event_time_utc": event_time_utc,
        "observed_at_utc": observed_at_utc,
    }


@pytest.fixture
def registry_dsn():
    dsn = os.getenv("EAQI_IDENTITY_REGISTRY_TEST_DSN")
    if not dsn:
        pytest.skip(
            "set EAQI_IDENTITY_REGISTRY_TEST_DSN to an isolated PostgreSQL test database"
        )
    import psycopg

    with psycopg.connect(dsn) as connection:
        database = connection.execute("SELECT current_database()").fetchone()[0]
        if database != "eaqi_identity_registry_test":
            pytest.fail(
                "refusing integration tests unless database is exactly eaqi_identity_registry_test"
            )
        schema_exists = connection.execute(
            "SELECT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name='identity_registry')"
        ).fetchone()[0]
        if not schema_exists:
            pytest.fail(
                "identity_registry draft schema has not been installed in the disposable test database"
            )
        connection.execute(
            "TRUNCATE identity_registry.batch_observation, "
            "identity_registry.fingerprint, identity_registry.identity"
        )
    yield dsn
    with psycopg.connect(dsn) as connection:
        connection.execute(
            "TRUNCATE identity_registry.batch_observation, "
            "identity_registry.fingerprint, identity_registry.identity"
        )


def test_postgres_registry_replay_and_cross_batch_duplicate(registry_dsn):
    registry = PostgresCrossBatchIdentityRegistry(registry_dsn)
    assert registry.register_batch([record()])[0]["status"] == "NEW_IDENTITY"
    assert registry.register_batch([record()])[0]["status"] == "SAME_BATCH_REPLAY"
    assert (
        registry.register_batch([record(batch_ref="bronze:openaq:batch-2")])[0][
            "status"
        ]
        == "DUPLICATE_SAME_CONTENT_CROSS_BATCH"
    )


def test_postgres_registry_retains_cross_batch_content_conflict(registry_dsn):
    registry = PostgresCrossBatchIdentityRegistry(registry_dsn)
    registry.register_batch([record()])
    result = registry.register_batch(
        [record(content="payload-b", batch_ref="bronze:openaq:batch-2")]
    )[0]
    assert result["status"] == "CONTENT_CONFLICT_CROSS_BATCH"
    import psycopg

    with psycopg.connect(registry_dsn) as connection:
        count = connection.execute(
            "SELECT count(*) FROM identity_registry.fingerprint"
        ).fetchone()[0]
    assert count == 2


def test_postgres_registry_conflict_precedence_for_same_batch(registry_dsn):
    registry = PostgresCrossBatchIdentityRegistry(registry_dsn)
    registry.register_batch([record(content="payload-a", batch_ref="batch-1")])
    registry.register_batch([record(content="payload-b", batch_ref="batch-2")])
    result = registry.register_batch(
        [record(content="payload-a", batch_ref="batch-2")]
    )[0]
    assert result["status"] == "CONTENT_CONFLICT_SAME_BATCH"


def test_postgres_registry_rolls_back_identity_drift_atomically(registry_dsn):
    registry = PostgresCrossBatchIdentityRegistry(registry_dsn)
    with pytest.raises(ValueError, match="identity contract drift"):
        registry.register_batch(
            [
                record(record_id="new-record"),
                record(
                    record_id="new-record",
                    content="second",
                    batch_ref="batch-2",
                    event_time_utc="2026-12-08T08:01:00Z",
                ),
            ]
        )
    import psycopg

    with psycopg.connect(registry_dsn) as connection:
        count = connection.execute(
            "SELECT count(*) FROM identity_registry.identity"
        ).fetchone()[0]
    assert count == 0


def test_postgres_registry_serializes_concurrent_writers(registry_dsn):
    def write(index):
        registry = PostgresCrossBatchIdentityRegistry(registry_dsn)
        return registry.register_batch([record(batch_ref=f"concurrent-batch-{index}")])[
            0
        ]["status"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(write, range(4)))
    assert statuses.count("NEW_IDENTITY") == 1
    assert statuses.count("DUPLICATE_SAME_CONTENT_CROSS_BATCH") == 3


def test_postgres_registry_rejects_non_sha256_fingerprint_before_connect(registry_dsn):
    registry = PostgresCrossBatchIdentityRegistry(registry_dsn)
    item = record()
    item["content_fingerprint"] = "not-a-sha256"
    with pytest.raises(ValueError, match="lowercase SHA-256"):
        registry.register_batch([item])


def test_postgres_registry_scopes_identity_by_dataset(registry_dsn):
    registry = PostgresCrossBatchIdentityRegistry(registry_dsn)
    assert (
        registry.register_batch([record(dataset="dataset_a")])[0]["status"]
        == "NEW_IDENTITY"
    )
    assert (
        registry.register_batch([record(dataset="dataset_b", batch_ref="batch-2")])[0][
            "status"
        ]
        == "NEW_IDENTITY"
    )


def test_postgres_registry_orders_locks_for_opposite_batch_input(registry_dsn):
    def write(reverse: bool):
        registry = PostgresCrossBatchIdentityRegistry(
            registry_dsn, lock_timeout_ms=5_000
        )
        records = [
            record(record_id="identity-a", batch_ref=f"opposite-{reverse}"),
            record(record_id="identity-b", batch_ref=f"opposite-{reverse}"),
        ]
        if reverse:
            records.reverse()
        return registry.register_batch(records)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(write, (False, True)))
    assert len(results) == 2
    assert all(len(batch) == 2 for batch in results)


def test_postgres_registry_classifies_concurrent_variants_in_same_source_batch(
    registry_dsn,
):
    barrier = Barrier(2)

    def write(payload):
        barrier.wait(timeout=5)
        registry = PostgresCrossBatchIdentityRegistry(registry_dsn)
        return registry.register_batch(
            [
                record(
                    content=payload,
                    batch_ref="one-persisted-source-batch",
                )
            ]
        )[0]["status"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(write, ("variant-a", "variant-b")))

    assert sorted(statuses) == sorted(
        [
            "NEW_IDENTITY",
            "CONTENT_CONFLICT_SAME_BATCH",
        ]
    )

    import psycopg

    with psycopg.connect(registry_dsn) as connection:
        fingerprint_count = connection.execute(
            "SELECT count(*) FROM identity_registry.fingerprint "
            "WHERE dataset_code=%s AND source_record_id=%s",
            ("openaq_measurements", "sensor-1:event-1"),
        ).fetchone()[0]
        observation_count = connection.execute(
            "SELECT count(*) FROM identity_registry.batch_observation "
            "WHERE dataset_code=%s AND source_record_id=%s "
            "AND source_batch_ref=%s",
            (
                "openaq_measurements",
                "sensor-1:event-1",
                "one-persisted-source-batch",
            ),
        ).fetchone()[0]

    assert fingerprint_count == 2
    assert observation_count == 2
