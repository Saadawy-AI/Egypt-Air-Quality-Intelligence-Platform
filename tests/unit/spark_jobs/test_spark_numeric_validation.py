"""Regression tests: Silver/Gold must reject non-finite measurement values.

Spark orders NaN above every number and treats +Infinity as >= 0, so a bare
``cast(value as double) >= 0`` check accepted "NaN" and "Infinity" OpenAQ
readings. One NaN would then poison the weighted-average upsert in PostgreSQL.

These tests need pyspark and a JVM; they are skipped when either is missing
(e.g. the lightweight dev venv) and run inside the apache/spark image.
"""

import importlib.util
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytestmark = pytest.mark.spark

# Spark Python workers are stable in the Linux Docker runtime. Windows' local
# socket transport intermittently crashes workers (WinError 10038), so opt in
# explicitly only when investigating that platform-specific runtime.
if os.name == "nt" and os.getenv("EAQI_RUN_SPARK_TESTS_ON_WINDOWS") != "1":
    pytest.skip(
        "Run Spark integration tests in the Linux Docker Spark runtime.",
        allow_module_level=True,
    )

# Ensure Spark's child Python workers use the same interpreter as pytest.
os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)

pyspark = pytest.importorskip("pyspark")
if shutil.which("java") is None:
    pytest.skip("a JVM is required for Spark tests", allow_module_level=True)

from pyspark.sql import SparkSession  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SPARK_DIR = PROJECT_ROOT / "04_Big_Data_Processing" / "Shared_Components"
SILVER_INGESTION_PATH = (
    PROJECT_ROOT / "04_Big_Data_Processing" / "Silver" / "silver" / "ingestion.py"
)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _load(name, relative):
    path = relative if isinstance(relative, Path) else SPARK_DIR / relative
    if str(SPARK_DIR) not in sys.path:
        sys.path.insert(0, str(SPARK_DIR))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder.master("local[1]")
        .appName("numeric-validation-tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.driver.host", "127.0.0.1")
        .getOrCreate()
    )
    yield session
    session.stop()


@pytest.fixture(scope="module")
def silver():
    return _load("silver_ingestion_under_test", SILVER_INGESTION_PATH)


@pytest.fixture(scope="module")
def gold():
    return _load(
        "gold_aggregation_under_test",
        PROJECT_ROOT / "docs" / "archive" / "legacy_hourly_gold" / "aggregation.py",
    )


def _record(source, data, topic, **metadata):
    return json.dumps(
        {
            "schema_version": "1.0",
            "source": source,
            "country_code": "EG",
            "governorate": "Cairo",
            "latitude": 30.04,
            "longitude": 31.23,
            "timestamp": "2026-11-27T10:00:00Z",
            "data": data,
            "metadata": metadata,
        }
    ), topic


def _bronze(spark, silver, records):
    now = datetime(2026, 11, 27, 10, 5, tzinfo=timezone.utc)
    rows = [
        (None, raw, topic, 0, offset, now, now, now.date())
        for offset, (raw, topic) in enumerate(records)
    ]
    return spark.createDataFrame(rows, silver.BRONZE_SCHEMA)


def _openaq(value, **metadata):
    return _record(
        "openaq",
        {"pollutant": "pm25", "unit": "ug/m3", "value": value},
        "openaq-measurements",
        sensor_id="42",
        **metadata,
    )


def _weather(value, **metadata):
    return _record(
        "open_meteo_weather",
        {"temperature_2m": value},
        "weather",
        **metadata,
    )


def _meteo_aqi(data, version=None):
    metadata = {"aqi_payload_version": version} if version else {}
    return _record(
        "open_meteo_air_quality",
        data,
        "air-quality",
        **metadata,
    )


def _source_envelope_metadata(
    source="open_meteo_weather",
    dataset="weather",
    retrieval_mode="forecast",
):
    envelope = {
        "envelope_version": "1.0",
        "source_code": source,
        "dataset": dataset,
        "source_batch_ref": "sbr1-" + "1" * 32,
        "extraction_run_ref": "eaqi_local_ingestion:scheduled__2026-12-08T10:00:00+00:00",
        "retrieved_at_utc": "2026-12-08T10:00:00.000000Z",
        "retrieval_mode": retrieval_mode,
        "endpoint": "/v1/forecast",
        "request_parameters": {"latitude": 30.0, "longitude": 31.0},
        "requested_time_range": None,
        "response_content_sha256": "a" * 64,
        "source_type": "model_output",
    }
    return {
        "source_batch_ref": envelope["source_batch_ref"],
        "extraction_run_ref": envelope["extraction_run_ref"],
        "source_envelope_version": envelope["envelope_version"],
        "retrieved_at_utc": envelope["retrieved_at_utc"],
        "response_content_sha256": envelope["response_content_sha256"],
        "retrieval_mode": envelope["retrieval_mode"],
        "source_envelope_json": json.dumps(envelope),
    }


def _validity(spark, silver, records):
    frame = silver.parse_bronze_records(_bronze(spark, silver, records))
    return {
        row["offset"]: row["_is_valid"]
        for row in frame.select("offset", "_is_valid").collect()
    }


def test_missing_fingerprint_is_quarantined_before_stateful_dedupe(spark, silver):
    frame = spark.createDataFrame(
        [
            ("m1-a", None, True),
            ("m1-b", "c2-" + "a" * 64, True),
            ("invalid-1", None, False),
        ],
        ["record_id", "content_fingerprint", "_is_valid"],
    )

    guarded = silver.quarantine_missing_content_fingerprints(frame)
    rows = {row["record_id"]: row for row in guarded.collect()}

    assert rows["m1-a"]["_is_valid"] is False
    assert rows["m1-a"]["_content_fingerprint_missing"] is True
    assert rows["m1-b"]["_is_valid"] is True
    assert rows["m1-b"]["_content_fingerprint_missing"] is False
    assert rows["invalid-1"]["_is_valid"] is False
    assert rows["invalid-1"]["_content_fingerprint_missing"] is False


def test_silver_projects_valid_source_envelope_into_typed_lineage_columns(
    spark, silver
):
    metadata = _source_envelope_metadata()
    raw, topic = _record(
        "open_meteo_weather",
        {"temperature_2m": "22.5"},
        "weather",
        **metadata,
    )
    row = silver.parse_bronze_records(_bronze(spark, silver, [(raw, topic)])).first()

    assert row["_is_valid"] is True
    assert row["source_batch_ref"] == metadata["source_batch_ref"]
    assert row["extraction_run_ref"] == metadata["extraction_run_ref"]
    assert row["source_envelope_version"] == "1.0"
    assert row["source_dataset"] == "weather"
    assert row["source_type"] == "model_output"
    assert row["source_endpoint"] == "/v1/forecast"
    assert row["retrieved_at_utc"] == datetime(2026, 12, 8, 10, 0)
    assert row["response_content_sha256"] == "a" * 64
    assert row["retrieval_mode"] == "forecast"
    assert row["source_envelope_json"] == metadata["source_envelope_json"]


def test_silver_quarantines_inconsistent_source_envelope_metadata(spark, silver):
    metadata = _source_envelope_metadata()
    metadata["response_content_sha256"] = "b" * 64
    raw, topic = _record(
        "open_meteo_weather",
        {"temperature_2m": "22.5"},
        "weather",
        **metadata,
    )
    row = silver.parse_bronze_records(_bronze(spark, silver, [(raw, topic)])).first()

    assert row["_is_valid"] is False
    assert row["_source_envelope_valid"] is False


def test_silver_quarantines_partial_source_envelope_without_json(spark, silver):
    metadata = _source_envelope_metadata()
    metadata.pop("source_envelope_json")
    raw, topic = _record(
        "open_meteo_weather",
        {"temperature_2m": "22.5"},
        "weather",
        **metadata,
    )
    row = silver.parse_bronze_records(_bronze(spark, silver, [(raw, topic)])).first()

    assert row["_is_valid"] is False
    assert row["_source_envelope_present"] is True


def test_openaq_rejects_nan_and_infinity_but_keeps_valid_values(spark, silver):
    records = [
        _openaq("12.5"),  # 0 valid
        _openaq("0"),  # 1 valid boundary
        _openaq("NaN"),  # 2 must be rejected
        _openaq("Infinity"),  # 3 must be rejected
        _openaq("-1"),  # 4 negative
        _openaq("abc"),  # 5 non numeric
    ]
    assert _validity(spark, silver, records) == {
        0: True,
        1: True,
        2: False,
        3: False,
        4: False,
        5: False,
    }


def test_meteo_rejects_infinity_but_keeps_negative_temperatures(spark, silver):
    records = [
        _weather("-5.5"),  # 0 valid: sub-zero temperature
        _weather("Infinity"),  # 1 rejected
        _weather("-Infinity"),  # 2 rejected
        _weather("NaN"),  # 3 rejected
    ]
    assert _validity(spark, silver, records) == {0: True, 1: False, 2: False, 3: False}


def test_aqi_enrichment_has_a_distinct_silver_dedupe_identity(spark, silver):
    legacy = _meteo_aqi({"pm2_5": "10.0"})
    enriched = _meteo_aqi(
        {"pm2_5": "10.0", "us_aqi": "35", "us_aqi_pm2_5": "35"},
        version="1",
    )
    frame = silver.parse_bronze_records(_bronze(spark, silver, [legacy, enriched]))
    parsed_rows = frame.select("record_id", "data").collect()
    ids = [row["record_id"] for row in parsed_rows]

    assert ids[0] != ids[1]
    assert ids[0].endswith("2026-11-27T10:00:00Z")
    assert ids[1].endswith("2026-11-27T10:00:00Z:aqi_v1")
    assert parsed_rows[1]["data"]["us_aqi"] == "35"
    assert parsed_rows[1]["data"]["us_aqi_pm2_5"] == "35"


def test_meteo_payload_variants_keep_same_identity_but_distinct_fingerprints(
    spark, silver
):
    first = _weather("12.5")
    corrected = _weather("13.0")
    frame = silver.parse_bronze_records(_bronze(spark, silver, [first, corrected]))
    rows = frame.select("record_id", "content_fingerprint").collect()

    assert rows[0]["record_id"] == rows[1]["record_id"]
    assert rows[0]["content_fingerprint"]
    assert rows[1]["content_fingerprint"]
    assert rows[0]["content_fingerprint"] != rows[1]["content_fingerprint"]


def test_meteo_fingerprint_includes_provider_temporal_resolution(spark, silver):
    hourly = _weather(
        "12.5",
        returned_time_step_seconds="3600",
        returned_time_step_intervals_seconds_json="[3600]",
        requested_domain="cams_global",
        provider_model="",
        hourly_units_json='{"temperature_2m":"°C"}',
    )
    three_hour = _weather(
        "12.5",
        returned_time_step_seconds="10800",
        returned_time_step_intervals_seconds_json="[10800]",
        requested_domain="cams_global",
        provider_model="",
        hourly_units_json='{"temperature_2m":"°C"}',
    )
    frame = silver.parse_bronze_records(_bronze(spark, silver, [hourly, three_hour]))
    rows = frame.select("record_id", "content_fingerprint").collect()

    assert rows[0]["record_id"] == rows[1]["record_id"]
    assert rows[0]["content_fingerprint"].startswith("p2-")
    assert rows[1]["content_fingerprint"].startswith("p2-")
    assert rows[0]["content_fingerprint"] != rows[1]["content_fingerprint"]


def test_payload_aware_dedupe_key_preserves_logical_identity(spark, silver):
    frame = silver.parse_bronze_records(
        _bronze(spark, silver, [_weather("12.5"), _weather("13.0")])
    )
    prepared = silver.prepare_payload_aware_dedupe(frame)
    dedupe_ids = [row["record_id"] for row in prepared.select("record_id").collect()]
    assert dedupe_ids[0] != dedupe_ids[1]

    restored = silver.restore_logical_record_id(prepared)
    logical_ids = [row["record_id"] for row in restored.select("record_id").collect()]
    assert logical_ids[0] == logical_ids[1]


def test_openaq_payload_variants_keep_same_identity_but_distinct_fingerprints(
    spark, silver
):
    frame = silver.parse_bronze_records(
        _bronze(spark, silver, [_openaq("12.5"), _openaq("13.0")])
    )
    rows = frame.select("record_id", "content_fingerprint").collect()

    assert rows[0]["record_id"] == rows[1]["record_id"]
    assert rows[0]["content_fingerprint"] != rows[1]["content_fingerprint"]


def test_openaq_fingerprint_includes_period_and_quality_semantics(spark, silver):
    common = {
        "sensor_parameter_id": "2",
        "measurement_source": "historical",
        "datetime_to": "2026-11-27T11:00:00Z",
        "coverage_percent": "98.5",
        "has_flags": "false",
    }
    hourly = _openaq("12.5", interval="PT1H", **common)
    daily = _openaq("12.5", interval="P1D", **common)
    latest_same_content = _openaq(
        "12.5",
        interval="PT1H",
        **{**common, "measurement_source": "latest"},
    )
    frame = silver.parse_bronze_records(
        _bronze(spark, silver, [hourly, daily, latest_same_content])
    )
    rows = frame.select("record_id", "content_fingerprint").collect()

    assert rows[0]["record_id"] == rows[1]["record_id"] == rows[2]["record_id"]
    assert all(row["content_fingerprint"].startswith("c2-") for row in rows)
    assert rows[0]["content_fingerprint"] != rows[1]["content_fingerprint"]
    # Retrieval path is provenance, not measurement content.
    assert rows[0]["content_fingerprint"] == rows[2]["content_fingerprint"]


def test_same_batch_conflicts_are_marked_without_driver_collection(spark, silver):
    rows = [
        ("identity-a", "fingerprint-1", True),
        ("identity-a", "fingerprint-2", True),
        ("identity-b", "fingerprint-3", True),
        ("identity-c", "fingerprint-4", False),
    ]
    frame = spark.createDataFrame(
        rows, ["record_id", "content_fingerprint", "_is_valid"]
    )

    marked = silver.mark_same_batch_conflicts(frame)
    result = {
        (row["record_id"], row["content_fingerprint"]): (
            row["_is_valid"],
            row["_conflict_marker"],
        )
        for row in marked.collect()
    }

    assert result[("identity-a", "fingerprint-1")] == (False, True)
    assert result[("identity-a", "fingerprint-2")] == (False, True)
    assert result[("identity-b", "fingerprint-3")] == (True, False)
    assert result[("identity-c", "fingerprint-4")] == (False, False)


@pytest.mark.skip(
    reason="Legacy local Spark Gold aggregation was retired; AQI Gold is now published in Databricks."
)
def test_aqi_enriched_records_do_not_duplicate_existing_pollutant_gold_metrics(
    spark, gold
):
    ts = datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)
    row = {
        "record_id": "open_meteo_air_quality:Cairo:2026-11-27T10:00:00Z:aqi_v1",
        "source": "open_meteo_air_quality",
        "governorate": "Cairo",
        "latitude": 30.04,
        "longitude": 31.23,
        "event_time": ts,
        "data": {"pm2_5": "10.0", "us_aqi": "35", "us_aqi_pm2_5": "35"},
        "metadata": {"aqi_payload_version": "1"},
    }
    result = gold.aggregate_silver(spark.createDataFrame([row], gold.SILVER_SCHEMA))
    assert {item["metric"] for item in result.select("metric").collect()} == {
        "AQI",
        "AQI_PM25",
    }


def test_quarantine_reason_is_reported_for_non_finite_values(spark, silver):
    from pyspark.sql.functions import col

    frame = silver.parse_bronze_records(
        _bronze(spark, silver, [_openaq("NaN"), _weather("Infinity")])
    ).withColumn("reason", silver.validation_errors())
    reasons = {
        r["offset"]: r["reason"] for r in frame.select("offset", "reason").collect()
    }
    assert "invalid OpenAQ measurement" in reasons[0]
    assert "non-numeric meteorological measurement" in reasons[1]
    assert frame.filter(col("_is_valid")).count() == 0


@pytest.mark.skip(
    reason="Legacy local Spark Gold aggregation was retired; AQI Gold is now published in Databricks."
)
def test_gold_aggregation_drops_non_finite_values_from_existing_silver(spark, gold):
    ts = datetime(2026, 11, 27, 10, 15, tzinfo=timezone.utc)

    def row(value):
        return {
            "record_id": f"openaq:1:pm25:{value}",
            "source": "openaq",
            "governorate": "Cairo",
            "latitude": 30.04,
            "longitude": 31.23,
            "event_time": ts,
            "data": {"pollutant": "pm25", "unit": "ug/m3", "value": value},
        }

    silver_df = spark.createDataFrame(
        [row("10"), row("20"), row("NaN"), row("Infinity")], gold.SILVER_SCHEMA
    )
    (result,) = gold.aggregate_silver(silver_df).collect()
    assert result["measurement_count"] == 2
    assert result["average_value"] == pytest.approx(15.0)
    assert result["maximum_value"] == pytest.approx(20.0)


@pytest.mark.skip(
    reason="Legacy local Spark Gold aggregation was retired; source lineage is validated in the Databricks Gold pipeline."
)
def test_gold_source_lineage_manifest_preserves_distinct_batches_and_gaps(spark, gold):
    retrieved = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
    complete = {
        "source": "openaq",
        "source_batch_ref": "sbr1-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "extraction_run_ref": "eaqi_local_ingestion:scheduled__2026-12-08T10:00:00+00:00",
        "source_envelope_version": "1.0",
        "source_dataset": "openaq_measurements",
        "source_type": "station",
        "source_endpoint": "/locations/100/latest",
        "retrieved_at_utc": retrieved,
        "response_content_sha256": "a" * 64,
        "retrieval_mode": "latest",
    }
    rows = [
        dict(complete),
        dict(complete),
        {
            "source": "open_meteo_weather",
            "source_batch_ref": None,
            "extraction_run_ref": None,
            "source_envelope_version": None,
            "source_dataset": None,
            "source_type": None,
            "source_endpoint": None,
            "retrieved_at_utc": None,
            "response_content_sha256": None,
            "retrieval_mode": None,
        },
    ]
    frame = spark.createDataFrame(rows)

    manifest = gold.build_source_lineage_manifest(
        frame,
        dataset="openaq_measurements",
        silver_batch_id=42,
        gold_batch_id=2_000_000_042,
        total_rows=3,
    )

    assert manifest["manifest_version"] == "1.0"
    assert manifest["total_silver_rows"] == 3
    assert manifest["rows_with_complete_source_lineage"] == 2
    assert manifest["rows_missing_source_lineage"] == 1
    assert manifest["distinct_source_lineage_entries"] == 1
    assert (
        manifest["source_lineage"][0]["source_batch_ref"]
        == complete["source_batch_ref"]
    )
    assert manifest["source_lineage"][0]["response_content_sha256"] == "a" * 64


def test_openaq_envelope_survives_bronze_silver_and_registry_adapter(spark, silver):
    from datetime import datetime, timezone

    from ingestion.utils.registry_observation import build_registry_observation
    from ingestion.utils.source_envelope import build_source_envelope
    from spark.silver.registry_capture import _spark_row_to_registry_mapping

    extraction_run_ref = "eaqi-test-run-2026-12-08"
    source_batch_ref = "sbr1-" + "b" * 32
    envelope = build_source_envelope(
        source_code="openaq",
        dataset="openaq_measurements",
        source_batch_ref=source_batch_ref,
        extraction_run_ref=extraction_run_ref,
        retrieved_at_utc="2026-12-08T10:00:00Z",
        retrieval_mode="latest",
        endpoint="/locations/123/latest",
        request_parameters={"location_id": 123, "pagination": "all_pages"},
        response_payload={"measurements": [{"value": 12.3}]},
    )
    metadata = {
        "sensor_id": "42",
        "location_id": "123",
        "sensor_parameter_id": "2",
        "interval": "1 hour",
        "datetime_to": "2026-12-08T10:00:00Z",
        "coverage_percent": "100",
        "has_flags": "false",
        "source_batch_ref": envelope["source_batch_ref"],
        "extraction_run_ref": envelope["extraction_run_ref"],
        "source_envelope_version": envelope["envelope_version"],
        "retrieved_at_utc": envelope["retrieved_at_utc"],
        "response_content_sha256": envelope["response_content_sha256"],
        "retrieval_mode": envelope["retrieval_mode"],
        "source_envelope_json": json.dumps(
            envelope, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ),
    }
    raw, topic = _record(
        "openaq",
        {"pollutant": "pm25", "unit": "ug/m3", "value": "12.3"},
        "openaq-measurements",
        **metadata,
    )

    silver_row = silver.parse_bronze_records(
        _bronze(spark, silver, [(raw, topic)])
    ).first()

    assert silver_row["_is_valid"] is True
    assert silver_row["source_batch_ref"] == source_batch_ref
    assert silver_row["source_dataset"] == "openaq_measurements"
    assert silver_row["source_type"] == "ground_observation"

    registry_mapping = _spark_row_to_registry_mapping(silver_row)
    observation = build_registry_observation(
        registry_mapping,
        observed_at_utc=datetime(2026, 12, 8, 10, 5, tzinfo=timezone.utc),
    )

    assert observation["dataset"] == "openaq_measurements"
    assert observation["batch_ref"] == source_batch_ref
    assert observation["source_code"] == "openaq"
    assert observation["content_fingerprint"] == silver_row["content_fingerprint"][3:]
    assert observation["event_time_utc"].isoformat() == "2026-11-27T10:00:00+00:00"


def test_spark_registry_capture_uses_executor_partitions_and_filters_scope(
    spark, monkeypatch
):
    from datetime import datetime, timezone

    import spark.silver.registry_capture as capture_module
    from ingestion.utils.source_envelope import build_source_envelope

    captured = []

    class FakeRegistry:
        def __init__(self, dsn, *, connect_timeout, lock_timeout_ms):
            assert dsn == "postgresql://registry-test"
            assert connect_timeout == 3
            assert lock_timeout_ms == 4000

        def register_batch(self, records):
            captured.extend(records)
            return [{"status": "NEW_IDENTITY"} for _ in records]

    monkeypatch.setattr(
        capture_module, "PostgresCrossBatchIdentityRegistry", FakeRegistry
    )
    # Execute the partition callback locally so this contract test does not
    # require a PostgreSQL driver or network connection in Spark worker Python.
    from pyspark.sql import DataFrame

    monkeypatch.setattr(
        DataFrame,
        "foreachPartition",
        lambda self, writer: writer(self.toLocalIterator()),
    )
    batch_ref = "sbr1-" + "c" * 32
    run_ref = "eaqi_local_ingestion:scheduled__2026-12-08T08:00:00+00:00"

    def row(source, dataset, index):
        envelope = build_source_envelope(
            source_code="openaq",
            dataset="openaq_measurements",
            source_batch_ref=batch_ref,
            extraction_run_ref=run_ref,
            retrieved_at_utc="2026-12-08T09:00:00Z",
            retrieval_mode="latest",
            endpoint="/locations/100/latest",
            request_parameters={"location_id": 100},
            response_payload={"index": index},
        )
        return {
            "source": source,
            "source_dataset": dataset,
            "record_id": f"m1-{index:064x}",
            "content_fingerprint": f"c2-{index + 100:064x}",
            "source_batch_ref": batch_ref,
            "extraction_run_ref": run_ref,
            "source_envelope_json": json.dumps(envelope),
            "event_time": datetime(2026, 12, 8, 8, index, tzinfo=timezone.utc),
        }

    frame = spark.createDataFrame(
        [
            row("openaq", "openaq_measurements", 1),
            row("openaq", "openaq_measurements", 2),
            row("open_meteo_weather", "weather", 3),
            row("openaq", "unapproved_dataset", 4),
        ]
    ).repartition(2)

    capture_module.capture_openaq_registry_observations(
        frame,
        dsn="postgresql://registry-test",
        chunk_size=1,
        connect_timeout=3,
        lock_timeout_ms=4000,
    )

    assert len(captured) == 2
    assert {item["record_id"] for item in captured} == {
        f"m1-{1:064x}",
        f"m1-{2:064x}",
    }
    assert all(item["dataset"] == "openaq_measurements" for item in captured)
    assert all(item["batch_ref"] == batch_ref for item in captured)
    assert all(
        item["content_fingerprint"] in {f"{101:064x}", f"{102:064x}"}
        for item in captured
    )


def test_spark_registry_capture_fails_closed_when_session_timezone_is_not_utc(spark):
    import spark.silver.registry_capture as capture_module

    spark.conf.set("spark.sql.session.timeZone", "Africa/Cairo")
    try:
        frame = spark.createDataFrame(
            [],
            "source string, source_dataset string, record_id string, "
            "content_fingerprint string, source_batch_ref string, "
            "extraction_run_ref string, source_envelope_json string, event_time timestamp",
        )
        with pytest.raises(ValueError, match="timezone UTC"):
            capture_module.capture_openaq_registry_observations(
                frame, dsn="postgresql://registry-test"
            )
    finally:
        spark.conf.set("spark.sql.session.timeZone", "UTC")


def test_postgres_driver_is_importable_inside_spark_python_worker(spark):
    versions = (
        spark.sparkContext.parallelize([1], 1)
        .mapPartitions(lambda _: [__import__("psycopg").__version__])
        .collect()
    )
    assert len(versions) == 1
    assert versions[0].startswith("3.2.")


def test_spark_registry_capture_against_disposable_postgres(spark):
    import os

    dsn = os.getenv("EAQI_SPARK_REGISTRY_TEST_DSN")
    if not dsn:
        pytest.skip("requires disposable PostgreSQL Spark registry integration DSN")

    import psycopg

    with psycopg.connect(dsn) as connection:
        database = connection.execute("SELECT current_database()").fetchone()[0]
        if database != "eaqi_identity_registry_test":
            pytest.fail(
                "refusing Spark registry integration outside disposable test database"
            )
        schema_exists = connection.execute(
            "SELECT EXISTS (SELECT 1 FROM information_schema.schemata "
            "WHERE schema_name='identity_registry')"
        ).fetchone()[0]
        if not schema_exists:
            pytest.fail("disposable identity_registry schema is not installed")
        connection.execute(
            "TRUNCATE identity_registry.batch_observation, "
            "identity_registry.fingerprint, identity_registry.identity"
        )

    try:
        from datetime import datetime, timezone

        import spark.silver.registry_capture as capture_module
        from ingestion.utils.source_envelope import build_source_envelope

        batch_ref = "sbr1-" + "d" * 32
        run_ref = "eaqi_local_ingestion:scheduled__2026-12-08T08:00:00+00:00"
        envelope = build_source_envelope(
            source_code="openaq",
            dataset="openaq_measurements",
            source_batch_ref=batch_ref,
            extraction_run_ref=run_ref,
            retrieved_at_utc="2026-12-08T09:00:00Z",
            retrieval_mode="latest",
            endpoint="/locations/100/latest",
            request_parameters={"location_id": 100},
            response_payload={"measurements": ["same-source-batch"]},
        )
        envelope_json = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
        record_id = "m1-" + "e" * 64
        rows = [
            {
                "source": "openaq",
                "source_dataset": "openaq_measurements",
                "record_id": record_id,
                "content_fingerprint": "c2-" + f"{index + 200:064x}",
                "source_batch_ref": batch_ref,
                "extraction_run_ref": run_ref,
                "source_envelope_json": envelope_json,
                "event_time": datetime(2026, 12, 8, 8, tzinfo=timezone.utc),
            }
            for index in range(2)
        ]
        frame = spark.createDataFrame(spark.sparkContext.parallelize(rows, 2))
        partition_sizes = frame.rdd.mapPartitions(
            lambda partition: [sum(1 for _ in partition)]
        ).collect()
        assert sorted(partition_sizes) == [1, 1]

        capture_module.capture_openaq_registry_observations(
            frame, dsn=dsn, chunk_size=1
        )

        with psycopg.connect(dsn) as connection:
            identity_count = connection.execute(
                "SELECT count(*) FROM identity_registry.identity "
                "WHERE dataset_code=%s AND source_record_id=%s",
                ("openaq_measurements", record_id),
            ).fetchone()[0]
            fingerprint_count = connection.execute(
                "SELECT count(*) FROM identity_registry.fingerprint "
                "WHERE dataset_code=%s AND source_record_id=%s",
                ("openaq_measurements", record_id),
            ).fetchone()[0]
            observation_count = connection.execute(
                "SELECT count(*) FROM identity_registry.batch_observation "
                "WHERE dataset_code=%s AND source_record_id=%s AND source_batch_ref=%s",
                ("openaq_measurements", record_id, batch_ref),
            ).fetchone()[0]

        assert identity_count == 1
        assert fingerprint_count == 2
        assert observation_count == 2

        # Replay the same source observations as if Spark retried a committed
        # partition; the registry must not create duplicate fingerprints or
        # batch observations.
        capture_module.capture_openaq_registry_observations(
            frame, dsn=dsn, chunk_size=1
        )
        with psycopg.connect(dsn) as connection:
            replay_counts = (
                connection.execute(
                    "SELECT count(*) FROM identity_registry.identity "
                    "WHERE dataset_code=%s AND source_record_id=%s",
                    ("openaq_measurements", record_id),
                ).fetchone()[0],
                connection.execute(
                    "SELECT count(*) FROM identity_registry.fingerprint "
                    "WHERE dataset_code=%s AND source_record_id=%s",
                    ("openaq_measurements", record_id),
                ).fetchone()[0],
                connection.execute(
                    "SELECT count(*) FROM identity_registry.batch_observation "
                    "WHERE dataset_code=%s AND source_record_id=%s "
                    "AND source_batch_ref=%s",
                    ("openaq_measurements", record_id, batch_ref),
                ).fetchone()[0],
            )
        assert replay_counts == (1, 2, 2)
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute(
                "TRUNCATE identity_registry.batch_observation, "
                "identity_registry.fingerprint, identity_registry.identity"
            )


def test_spark_registry_partition_partial_commit_and_retry(spark):
    import os

    dsn = os.getenv("EAQI_SPARK_REGISTRY_TEST_DSN")
    if not dsn:
        pytest.skip("requires disposable PostgreSQL Spark registry integration DSN")

    import psycopg

    from datetime import datetime, timezone

    import spark.silver.registry_capture as capture_module
    from ingestion.utils.source_envelope import build_source_envelope

    with psycopg.connect(dsn) as connection:
        database = connection.execute("SELECT current_database()").fetchone()[0]
        if database != "eaqi_identity_registry_test":
            pytest.fail(
                "refusing Spark failure-injection outside disposable test database"
            )
        connection.execute(
            "TRUNCATE identity_registry.batch_observation, "
            "identity_registry.fingerprint, identity_registry.identity"
        )

    trigger_name = "test_fail_registry_fingerprint_insert"
    function_name = "identity_registry.test_fail_registry_fingerprint_insert"
    batch_ref = "sbr1-" + "f" * 32
    run_ref = "eaqi_local_ingestion:scheduled__2026-12-08T09:00:00+00:00"
    envelope = build_source_envelope(
        source_code="openaq",
        dataset="openaq_measurements",
        source_batch_ref=batch_ref,
        extraction_run_ref=run_ref,
        retrieved_at_utc="2026-12-08T10:00:00Z",
        retrieval_mode="latest",
        endpoint="/locations/200/latest",
        request_parameters={"location_id": 200},
        response_payload={"measurements": ["partial-commit-test"]},
    )
    envelope_json = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    record_id = "m1-" + "f" * 64
    fingerprints = ["c2-" + f"{value:064x}" for value in (301, 302)]
    rows = [
        {
            "source": "openaq",
            "source_dataset": "openaq_measurements",
            "record_id": record_id,
            "content_fingerprint": fingerprint,
            "source_batch_ref": batch_ref,
            "extraction_run_ref": run_ref,
            "source_envelope_json": envelope_json,
            "event_time": datetime(2026, 12, 8, 9, tzinfo=timezone.utc),
        }
        for fingerprint in fingerprints
    ]
    frame = spark.createDataFrame(spark.sparkContext.parallelize(rows, 1))
    assert frame.rdd.getNumPartitions() == 1

    try:
        with psycopg.connect(dsn) as connection:
            connection.execute(
                f"""
                CREATE FUNCTION {function_name}()
                RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF NEW.content_sha256 = '{fingerprints[1][3:]}' THEN
                        RAISE EXCEPTION 'injected registry failure for retry test';
                    END IF;
                    RETURN NEW;
                END;
                $$
                """
            )
            connection.execute(
                f"CREATE TRIGGER {trigger_name} BEFORE INSERT "
                "ON identity_registry.fingerprint "
                f"FOR EACH ROW EXECUTE FUNCTION {function_name}()"
            )

        with pytest.raises(Exception):
            capture_module.capture_openaq_registry_observations(
                frame, dsn=dsn, chunk_size=1
            )

        with psycopg.connect(dsn) as connection:
            partial_counts = (
                connection.execute(
                    "SELECT count(*) FROM identity_registry.identity "
                    "WHERE dataset_code=%s AND source_record_id=%s",
                    ("openaq_measurements", record_id),
                ).fetchone()[0],
                connection.execute(
                    "SELECT count(*) FROM identity_registry.fingerprint "
                    "WHERE dataset_code=%s AND source_record_id=%s",
                    ("openaq_measurements", record_id),
                ).fetchone()[0],
                connection.execute(
                    "SELECT count(*) FROM identity_registry.batch_observation "
                    "WHERE dataset_code=%s AND source_record_id=%s AND source_batch_ref=%s",
                    ("openaq_measurements", record_id, batch_ref),
                ).fetchone()[0],
            )
        assert partial_counts == (1, 1, 1)

        with psycopg.connect(dsn) as connection:
            connection.execute(
                f"DROP TRIGGER IF EXISTS {trigger_name} "
                "ON identity_registry.fingerprint"
            )
            connection.execute(f"DROP FUNCTION IF EXISTS {function_name}()")

        # Replay the complete Spark partition. The first chunk is an exact
        # replay; the previously failed second chunk is inserted now.
        capture_module.capture_openaq_registry_observations(
            frame, dsn=dsn, chunk_size=1
        )

        with psycopg.connect(dsn) as connection:
            recovered_counts = (
                connection.execute(
                    "SELECT count(*) FROM identity_registry.identity "
                    "WHERE dataset_code=%s AND source_record_id=%s",
                    ("openaq_measurements", record_id),
                ).fetchone()[0],
                connection.execute(
                    "SELECT count(*) FROM identity_registry.fingerprint "
                    "WHERE dataset_code=%s AND source_record_id=%s",
                    ("openaq_measurements", record_id),
                ).fetchone()[0],
                connection.execute(
                    "SELECT count(*) FROM identity_registry.batch_observation "
                    "WHERE dataset_code=%s AND source_record_id=%s AND source_batch_ref=%s",
                    ("openaq_measurements", record_id, batch_ref),
                ).fetchone()[0],
            )
        assert recovered_counts == (1, 2, 2)
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute(
                f"DROP TRIGGER IF EXISTS {trigger_name} "
                "ON identity_registry.fingerprint"
            )
            connection.execute(f"DROP FUNCTION IF EXISTS {function_name}()")
            connection.execute(
                "TRUNCATE identity_registry.batch_observation, "
                "identity_registry.fingerprint, identity_registry.identity"
            )


def test_meteo_fingerprint_includes_authoritative_provider_run_metadata(spark, silver):
    first = _weather(
        "12.5",
        provider_model="cams_global",
        provider_model_metadata_status="available",
        provider_run_initialisation_utc="2026-12-08T00:00:00Z",
        provider_run_available_at_utc="2026-12-08T10:00:00Z",
        native_model_interval_seconds="10800",
        provider_update_interval_seconds="43200",
        provider_data_end_time_utc="2026-12-13T00:00:00Z",
    )
    next_run = _weather(
        "12.5",
        provider_model="cams_global",
        provider_model_metadata_status="available",
        provider_run_initialisation_utc="2026-12-08T12:00:00Z",
        provider_run_available_at_utc="2026-12-08T22:00:00Z",
        native_model_interval_seconds="10800",
        provider_update_interval_seconds="43200",
        provider_data_end_time_utc="2026-12-13T12:00:00Z",
    )
    frame = silver.parse_bronze_records(_bronze(spark, silver, [first, next_run]))
    rows = frame.select("record_id", "content_fingerprint").collect()

    assert rows[0]["record_id"] == rows[1]["record_id"]
    assert rows[0]["content_fingerprint"].startswith("p2-")
    assert rows[1]["content_fingerprint"].startswith("p2-")
    assert rows[0]["content_fingerprint"] != rows[1]["content_fingerprint"]


def test_silver_dedupe_state_key_preserves_distinct_retrieval_batches(spark):
    module = _load("silver_ingestion_batch_identity", SILVER_INGESTION_PATH)
    rows = [
        ("aqi:governorate:2026-12-09T00:00:00Z", "p2-hash", "sbr1-batch-a"),
        ("aqi:governorate:2026-12-09T00:00:00Z", "p2-hash", "sbr1-batch-b"),
    ]
    frame = spark.createDataFrame(
        rows, ["record_id", "content_fingerprint", "source_batch_ref"]
    )
    keys = [
        row.record_id
        for row in module.prepare_payload_aware_dedupe(frame)
        .select("record_id")
        .collect()
    ]
    assert len(set(keys)) == 2
