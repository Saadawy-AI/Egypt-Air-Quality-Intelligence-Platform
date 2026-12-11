import json
from datetime import datetime

import pyarrow.parquet as pq
import pytest

from ingestion.load_openaq_historical_silver import (
    build_table,
    classify_records,
    published_index,
    read_jsonl,
    utc_naive,
)
from ingestion.utils.measurement_identity import identify
from ingestion.utils.source_envelope import build_source_envelope


def sample_record(value="18.5"):
    return {
        "record_id": "openaq:123:pm25:2026-11-20T10:00:00Z",
        "schema_version": "1.0",
        "source": "openaq",
        "country_code": "EG",
        "governorate": None,
        "governorate_ar": None,
        "latitude": 30.1,
        "longitude": 31.6,
        "timestamp": "2026-11-20T10:00:00Z",
        "data": {"pollutant": "pm25", "value": value, "unit": "µg/m³"},
        "metadata": {"sensor_id": "123", "ingestion_mode": "historical_backfill"},
    }


def record_with_source_envelope():
    record = sample_record()
    envelope = build_source_envelope(
        source_code="openaq",
        dataset="openaq_measurements",
        source_batch_ref="sbr1-0123456789abcdef0123456789abcdef",
        extraction_run_ref="historical-backfill:run-001",
        retrieved_at_utc="2026-12-08T10:00:00Z",
        retrieval_mode="historical",
        endpoint="/sensors/123/hours",
        request_parameters={
            "sensor_id": 123,
            "datetime_from": "2026-11-20T00:00:00Z",
            "datetime_to": "2026-11-21T00:00:00Z",
            "pagination": "all_pages",
            "page_size": 1000,
        },
        requested_time_range={
            "start": "2026-11-20T00:00:00Z",
            "end": "2026-11-21T00:00:00Z",
        },
        response_payload={"measurements": [{"value": 18.5}]},
    )
    record["metadata"].update(
        {
            "source_batch_ref": envelope["source_batch_ref"],
            "extraction_run_ref": envelope["extraction_run_ref"],
            "source_envelope_version": envelope["envelope_version"],
            "retrieved_at_utc": envelope["retrieved_at_utc"],
            "response_content_sha256": envelope["response_content_sha256"],
            "retrieval_mode": envelope["retrieval_mode"],
            "source_envelope_json": json.dumps(envelope, sort_keys=True),
        }
    )
    return record


def test_read_jsonl_reconstructs_stable_openaq_record_id(tmp_path):
    record = sample_record()
    record.pop("record_id")
    path = tmp_path / "history.jsonl"
    path.write_text(__import__("json").dumps(record), encoding="utf-8")

    loaded = read_jsonl(path)

    expected_identity, _ = identify(loaded[0])
    assert loaded[0]["record_id"] == expected_identity


def test_utc_naive_normalizes_offset_to_utc():
    assert utc_naive("2026-11-20T12:00:00+02:00") == datetime(2026, 11, 20, 10, 0)


def kinds(audit):
    return [entry["classification"] for entry in audit]


def publish(tmp_path, record):
    folder = tmp_path / "batch_id=published"
    folder.mkdir()
    pq.write_table(build_table([record], "published"), folder / "part-00000.parquet")
    return published_index(tmp_path)


def test_conflicts_within_input_quarantine_every_variant():
    accepted, audit = classify_records([sample_record(), sample_record("19.0")])
    assert accepted == []
    assert kinds(audit) == ["conflict", "conflict"]


def test_repeated_record_is_audited_as_exact_duplicate():
    accepted, audit = classify_records([sample_record(), sample_record("18.50")])
    assert accepted == [sample_record()]
    assert kinds(audit) == ["exact_duplicate"]


def test_replay_against_published_is_exact_duplicate(tmp_path):
    accepted, audit = classify_records(
        [sample_record()], publish(tmp_path, sample_record())
    )
    assert accepted == []
    assert kinds(audit) == ["exact_duplicate"]


@pytest.mark.parametrize("field, value", [("value", "19.0"), ("unit", "ppm")])
def test_changed_content_against_published_is_conflict(tmp_path, field, value):
    incoming = sample_record()
    incoming["data"][field] = value
    accepted, audit = classify_records([incoming], publish(tmp_path, sample_record()))
    assert accepted == []
    assert kinds(audit) == ["conflict"]


@pytest.mark.parametrize("field, value", [("sensor_id", "456"), ("pollutant", "pm10")])
def test_other_sensor_or_metric_is_accepted(tmp_path, field, value):
    incoming = sample_record()
    section = "metadata" if field == "sensor_id" else "data"
    incoming[section][field] = value
    incoming["record_id"] = f"other:{value}"
    accepted, audit = classify_records([incoming], publish(tmp_path, sample_record()))
    assert accepted == [incoming]
    assert audit == []


@pytest.mark.parametrize("value", ["nan", "inf", "-1", None])
def test_invalid_values_are_quarantined(value):
    accepted, audit = classify_records([sample_record(value)])
    assert accepted == []
    assert kinds(audit) == ["invalid"]


def test_unreadable_published_file_stops_the_load(tmp_path):
    (tmp_path / "part-00000.parquet").write_bytes(b"broken")
    with pytest.raises(Exception):
        published_index(tmp_path)


def test_build_table_matches_silver_contract():
    table = build_table([sample_record()], "historical_backfill_test")

    assert table.num_rows == 1
    row = table.to_pylist()[0]
    assert row["source"] == "openaq"
    assert row["event_time"] == datetime(2026, 11, 20, 10, 0)
    assert dict(row["data"])["pollutant"] == "pm25"
    assert dict(row["data"])["value"] == "18.5"
    assert row["batch_id"] == "historical_backfill_test"
    assert row["topic"] == "openaq-measurements"
    assert row["partition"] is None
    assert row["offset"] is None


def test_historical_silver_loader_projects_valid_source_envelope_to_typed_columns():
    record = record_with_source_envelope()

    accepted, audit = classify_records([record])
    table = build_table(accepted, "historical_lineage_test")

    assert audit == []
    row = table.to_pylist()[0]
    assert row["source_batch_ref"] == record["metadata"]["source_batch_ref"]
    assert row["extraction_run_ref"] == record["metadata"]["extraction_run_ref"]
    assert row["source_envelope_version"] == "1.0"
    assert row["source_dataset"] == "openaq_measurements"
    assert row["source_type"] == "ground_observation"
    assert row["source_endpoint"] == "/sensors/123/hours"
    assert row["retrieved_at_utc"] == datetime(2026, 12, 8, 10, 0)
    assert (
        row["response_content_sha256"] == record["metadata"]["response_content_sha256"]
    )
    assert row["retrieval_mode"] == "historical"
    assert (
        json.loads(row["source_envelope_json"])["source_batch_ref"]
        == (row["source_batch_ref"])
    )


def test_historical_silver_loader_rejects_inconsistent_flattened_lineage():
    record = record_with_source_envelope()
    record["metadata"]["response_content_sha256"] = "0" * 64

    accepted, audit = classify_records([record])

    assert accepted == []
    assert kinds(audit) == ["invalid"]
    assert "disagrees with source_envelope_json" in audit[0]["reason"]


def test_historical_silver_loader_keeps_legacy_lineage_nullable():
    row = build_table([sample_record()], "legacy_test").to_pylist()[0]

    assert row["source_batch_ref"] is None
    assert row["extraction_run_ref"] is None
    assert row["source_envelope_json"] is None
