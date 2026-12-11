"""Silver must retain distinct source extraction occurrences and replay idempotently."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytestmark = pytest.mark.spark
if os.name == "nt" and os.getenv("EAQI_RUN_SPARK_TESTS_ON_WINDOWS") != "1":
    pytest.skip(
        "Run Spark Python-worker integration in the Linux Docker Spark runtime.",
        allow_module_level=True,
    )

pyspark = pytest.importorskip("pyspark")
PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture(scope="module")
def spark():
    session = (
        pyspark.sql.SparkSession.builder.master("local[1]")
        .appName("silver-source-occurrence-idempotency")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.sql.parquet.compression.codec", "uncompressed")
        .getOrCreate()
    )
    yield session
    session.stop()


@pytest.fixture(scope="module")
def silver():
    from spark.silver import ingestion

    return ingestion


def _source_envelope_metadata(source_batch_ref: str, run_ref: str) -> dict:
    envelope = {
        "envelope_version": "1.0",
        "source_code": "open_meteo_weather",
        "dataset": "weather",
        "source_batch_ref": source_batch_ref,
        "extraction_run_ref": run_ref,
        "retrieved_at_utc": "2026-12-08T10:00:00.000000Z",
        "retrieval_mode": "forecast",
        "endpoint": "/v1/forecast",
        "request_parameters": {"latitude": 30.0, "longitude": 31.0},
        "requested_time_range": None,
        "response_content_sha256": "a" * 64,
        "source_type": "model_output",
    }
    return {
        "source_batch_ref": source_batch_ref,
        "extraction_run_ref": run_ref,
        "source_envelope_version": "1.0",
        "retrieved_at_utc": envelope["retrieved_at_utc"],
        "response_content_sha256": envelope["response_content_sha256"],
        "retrieval_mode": "forecast",
        "source_envelope_json": json.dumps(envelope),
    }


def _bronze_frame(spark, silver, metadata_rows):
    now = datetime(2026, 12, 8, 10, 5, tzinfo=timezone.utc)
    rows = []
    for offset, metadata in enumerate(metadata_rows):
        raw = json.dumps(
            {
                "schema_version": "1.0",
                "source": "open_meteo_weather",
                "country_code": "EG",
                "governorate": "Cairo",
                "latitude": 30.04,
                "longitude": 31.23,
                "timestamp": "2026-12-08T10:00:00Z",
                "data": {"temperature_2m": "12.5"},
                "metadata": metadata,
            }
        )
        rows.append((None, raw, "weather", 0, offset, now, now, now.date()))
    return spark.createDataFrame(rows, silver.BRONZE_SCHEMA)


def test_same_measurement_in_distinct_source_batches_survives_and_replay_is_idempotent(
    spark, silver, tmp_path
):
    first_ref = "sbr1-" + "1" * 32
    second_ref = "sbr1-" + "2" * 32
    parsed = silver.parse_bronze_records(
        _bronze_frame(
            spark,
            silver,
            [
                _source_envelope_metadata(first_ref, "eaqi_local_ingestion:run-1"),
                _source_envelope_metadata(second_ref, "eaqi_local_ingestion:run-2"),
            ],
        )
    )
    assert parsed.filter("_is_valid").count() == 2

    # Match the streaming path: payload-aware state key, watermark dedupe,
    # then restore the logical measurement identity before foreachBatch.
    prepared = silver.prepare_payload_aware_dedupe(parsed)
    prepared = silver.restore_logical_record_id(prepared.dropDuplicates(["record_id"]))

    silver_path = str(tmp_path / "silver")
    quarantine_path = str(tmp_path / "quarantine")
    silver.write_batch(
        prepared, 77, "weather", spark, silver_path, quarantine_path, False
    )
    output = f"{silver_path}/weather/batch_id=00000000000000000077"
    first = (
        spark.read.parquet(output)
        .select("record_id", "content_fingerprint", "source_batch_ref")
        .orderBy("source_batch_ref")
        .collect()
    )

    silver.write_batch(
        prepared, 77, "weather", spark, silver_path, quarantine_path, False
    )
    second = (
        spark.read.parquet(output)
        .select("record_id", "content_fingerprint", "source_batch_ref")
        .orderBy("source_batch_ref")
        .collect()
    )

    assert len(first) == 2
    assert {row["source_batch_ref"] for row in first} == {first_ref, second_ref}
    assert second == first


def test_exact_duplicate_rows_are_counted_after_silver_deduplication(
    spark, silver, tmp_path
):
    first_ref = "sbr1-" + "3" * 32
    second_ref = "sbr1-" + "4" * 32
    parsed = silver.parse_bronze_records(
        _bronze_frame(
            spark,
            silver,
            [
                _source_envelope_metadata(first_ref, "eaqi_local_ingestion:run-3"),
                _source_envelope_metadata(second_ref, "eaqi_local_ingestion:run-4"),
            ],
        )
    )
    prepared = silver.prepare_payload_aware_dedupe(parsed)
    prepared = silver.restore_logical_record_id(prepared.dropDuplicates(["record_id"]))

    # Simulate exact replay duplicates arriving in the same micro-batch.
    replayed = prepared.unionByName(prepared).unionByName(prepared)
    assert replayed.filter("_is_valid").count() == 6

    silver_path = str(tmp_path / "silver-deduplicated")
    quarantine_path = str(tmp_path / "quarantine-deduplicated")
    silver.write_batch(
        replayed, 88, "weather", spark, silver_path, quarantine_path, False
    )

    output = f"{silver_path}/weather/batch_id=00000000000000000088"
    rows = spark.read.parquet(output).collect()
    assert len(rows) == 2
    assert {row["source_batch_ref"] for row in rows} == {first_ref, second_ref}
