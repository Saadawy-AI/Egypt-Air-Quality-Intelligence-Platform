import json

import pytest

from ingestion.utils.dwh_publication import (
    publish_manifest_last,
    sha256_file,
    validate_committed_manifest,
    verify_manifest_files,
)
from ingestion.utils.record_lineage import build_lineage_event
from ingestion.utils.source_batch import build_source_batch_metadata


def test_source_batch_metadata_is_deterministic_and_not_provider_fabrication():
    payload = {"results": [{"value": 18.5}]}
    common = dict(
        source_code="openaq",
        dataset="openaq_measurements",
        retrieval_mode="historical",
        endpoint="/sensors/123/measurements",
        request_parameters={"datetime_from": "2026-01-01T00:00:00Z"},
        requested_time_range={
            "start": "2026-01-01T00:00:00Z",
            "end": "2026-01-02T00:00:00Z",
        },
        response_payload=payload,
    )
    from datetime import datetime, timezone

    retrieved = datetime(2026, 1, 2, tzinfo=timezone.utc)
    first = build_source_batch_metadata(**common, retrieved_at_utc=retrieved)
    second = build_source_batch_metadata(**common, retrieved_at_utc=retrieved)
    assert first == second
    assert first["source_batch_id"].startswith("sb1-")
    assert first["provider"] == "OpenAQ"
    assert first["schema_version"] == "1.0"


@pytest.mark.parametrize(
    ("source_code", "dataset", "provider", "source_type"),
    [
        ("openaq", "openaq_measurements", "OpenAQ", "ground_observation"),
        ("open_meteo_air_quality", "air_quality", "Open-Meteo", "model_output"),
        ("open_meteo_weather", "weather", "Open-Meteo", "model_output"),
    ],
)
def test_source_batch_metadata_uses_canonical_registry(
    source_code, dataset, provider, source_type
):
    metadata = build_source_batch_metadata(
        source_code=source_code,
        dataset=dataset,
        retrieval_mode="realtime",
        endpoint="/api",
        request_parameters={},
        requested_time_range=None,
        response_payload={"ok": True},
    )
    assert metadata["provider"] == provider
    assert metadata["source_type"] == source_type
    assert metadata["dataset"] == dataset


def test_source_batch_rejects_unknown_source_and_dataset_mismatch():
    common = dict(
        retrieval_mode="historical",
        endpoint="/api",
        request_parameters={},
        requested_time_range=None,
        response_payload={},
    )
    with pytest.raises(ValueError, match="unsupported source"):
        build_source_batch_metadata(source_code="fake", dataset="air_quality", **common)
    with pytest.raises(ValueError, match="dataset mismatch"):
        build_source_batch_metadata(
            source_code="open_meteo_weather", dataset="air_quality", **common
        )


def test_lineage_event_preserves_historical_transport_without_kafka_metadata():
    event = build_lineage_event(
        bronze_record={"record_id": "bronze-1"},
        source_batch={"source_batch_id": "sb1-test"},
        delivery=None,
        measurement_identity="m1-test",
        content_fingerprint="c1-test",
        silver_reference={"fact": "fact_air_quality_observation_hourly", "row": 1},
    )
    assert event["delivery"]["transport"] == "historical_backfill"
    assert event["delivery"]["topic"] is None
    assert event["delivery"]["partition"] is None
    assert event["delivery"]["offset"] is None


def valid_manifest():
    return {
        "manifest_version": "0.1",
        "batch_id": "b1-test",
        "idempotency_key": "test",
        "dataset": "facts/fact_air_quality_observation_hourly",
        "schema_version": 1,
        "created_at_utc": "2026-12-08T00:00:00Z",
        "source": {
            "source_code": "openaq",
            "source_type": "ground_observation",
            "source_dataset": "openaq_measurements",
        },
        "event_time_range": {"min_utc": None, "max_utc": None},
        "counts": {
            "input_rows": 1,
            "accepted_rows": 1,
            "rejected_rows": 0,
            "quarantined_rows": 0,
            "unmapped_rows": 0,
        },
        "files": [
            {
                "path": "part-00000.parquet",
                "row_count": 1,
                "size_bytes": 1,
                "sha256": "a" * 64,
            }
        ],
        "quality_gates": [{"check_id": "schema", "status": "PASS"}],
        "publication": {
            "status": "COMMITTED",
            "commit_protocol": "manifest_written_last",
        },
    }


def test_manifest_validation_rejects_uncommitted_publication():
    manifest = valid_manifest()
    manifest["publication"]["status"] = "PENDING"
    with pytest.raises(ValueError, match="not committed"):
        validate_committed_manifest(manifest)


def test_manifest_rejects_non_passing_quality_gate():
    manifest = valid_manifest()
    manifest["quality_gates"][0]["status"] = "WARN"
    with pytest.raises(ValueError, match="non-passing"):
        validate_committed_manifest(manifest)


@pytest.mark.parametrize(
    "unsafe", ["../outside.parquet", "/absolute.parquet", "folder\\escape.parquet"]
)
def test_manifest_rejects_unsafe_paths(unsafe):
    manifest = valid_manifest()
    manifest["files"][0]["path"] = unsafe
    with pytest.raises(ValueError, match="unsafe"):
        validate_committed_manifest(manifest)


def test_manifest_file_integrity_verified_before_commit(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    parquet = staging / "part-00000.parquet"
    parquet.write_bytes(b"parquet")
    manifest = valid_manifest()
    manifest["files"][0]["size_bytes"] = parquet.stat().st_size
    manifest["files"][0]["sha256"] = sha256_file(parquet)
    final = tmp_path / "final"

    published = publish_manifest_last(staging, final, manifest)

    assert published == final
    assert (
        json.loads((final / "manifest.json").read_text(encoding="utf-8"))["batch_id"]
        == "b1-test"
    )


def test_manifest_integrity_rejects_corrupted_file(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    parquet = staging / "part-00000.parquet"
    parquet.write_bytes(b"actual-data")
    manifest = valid_manifest()
    manifest["files"][0]["size_bytes"] = 1
    manifest["files"][0]["sha256"] = sha256_file(parquet)
    with pytest.raises(ValueError, match="size mismatch"):
        verify_manifest_files(staging, manifest)


def test_source_batch_id_is_explicitly_a_response_snapshot_not_an_occurrence():
    from datetime import datetime, timezone

    common = dict(
        source_code="openaq",
        dataset="openaq_measurements",
        retrieval_mode="latest",
        endpoint="/locations/1/latest",
        request_parameters={"location_id": 1},
        requested_time_range=None,
        response_payload={"results": [{"value": 10}]},
    )
    first = build_source_batch_metadata(
        **common, retrieved_at_utc=datetime(2026, 12, 8, tzinfo=timezone.utc)
    )
    later = build_source_batch_metadata(
        **common, retrieved_at_utc=datetime(2026, 12, 9, tzinfo=timezone.utc)
    )
    assert first["source_batch_semantics"] == "response_content_snapshot"
    assert first["source_batch_snapshot_id"] == first["source_batch_id"]
    assert first["source_batch_snapshot_id"] == later["source_batch_snapshot_id"]
    assert first["retrieval_timestamp_utc"] != later["retrieval_timestamp_utc"]
