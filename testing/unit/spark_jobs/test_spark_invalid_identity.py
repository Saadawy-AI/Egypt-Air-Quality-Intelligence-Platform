"""Rejected rows without Kafka coordinates must stay distinct in quarantine."""

from datetime import datetime
import os

import pytest

if os.name == "nt" and os.getenv("EAQI_RUN_SPARK_TESTS_ON_WINDOWS") != "1":
    pytest.skip(
        "Spark Python-worker integration is executed in the Linux Docker Spark runtime.",
        allow_module_level=True,
    )

pyspark = pytest.importorskip("pyspark")

from spark.silver.ingestion import BRONZE_SCHEMA, parse_bronze_records  # noqa: E402

pytestmark = pytest.mark.spark


@pytest.fixture(scope="module")
def spark():
    session = (
        pyspark.sql.SparkSession.builder.master("local[1]")
        .appName("invalid-identity")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield session
    session.stop()


def test_invalid_rows_without_offsets_get_distinct_ids(spark):
    def row(raw, partition=None, offset=None):
        return (
            None,
            raw,
            "weather",
            partition,
            offset,
            None,
            datetime(2026, 12, 8),
            None,
        )

    frame = spark.createDataFrame(
        [row("bad-one"), row("bad-two"), row("bad-three", 1, 7)],
        BRONZE_SCHEMA,
    )

    rows = parse_bronze_records(frame).collect()
    assert all(r["dedupe_time"] is not None for r in rows)
    ids = {r["raw_value"]: r["record_id"] for r in rows}

    assert len(set(ids.values())) == 3
    assert ids["bad-three"] == "invalid:weather:1:7"
