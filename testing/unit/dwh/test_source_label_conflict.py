from __future__ import annotations

import os

import pytest

pytest.importorskip("pyspark")

from pyspark.sql import SparkSession, functions as F

from spark.dwh.openaq_observation import _normalize_governorate_column


@pytest.mark.spark
@pytest.mark.skipif(
    os.name == "nt",
    reason="Spark Python-worker integration is validated in the containerized Spark runtime on Windows.",
)
def test_source_governorate_conflict_detects_real_mismatch_and_respects_aliases():
    spark = (
        SparkSession.builder.master("local[2]")
        .appName("EAQI-Source-Label-Conflict-Unit-Test")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .getOrCreate()
    )
    try:
        rows = [
            ("Cairo", "Alexandria", 1),
            ("Cairo", "Cairo", 0),
            ("Sharkia", "Sharqia", 0),
            ("North Sinia", "North Sinai", 0),
            ("South Sinia", "South Sinai", 0),
            ("New-Valley", "New Valley", 0),
            (None, "Cairo", 0),
            ("   ", "Cairo", 0),
        ]
        source = spark.createDataFrame(
            rows, ["source_label", "polygon_name", "expected_conflict"]
        )
        result = (
            source.withColumn(
                "_source_norm",
                _normalize_governorate_column(F.col("source_label")),
            )
            .withColumn(
                "_polygon_norm",
                _normalize_governorate_column(F.col("polygon_name")),
            )
            .withColumn(
                "actual_conflict",
                F.when(
                    F.col("_source_norm").isNotNull()
                    & F.col("_polygon_norm").isNotNull()
                    & (F.col("_source_norm") != F.col("_polygon_norm")),
                    1,
                ).otherwise(0),
            )
            .select(
                "source_label", "polygon_name", "expected_conflict", "actual_conflict"
            )
            .collect()
        )
        assert all(row.expected_conflict == row.actual_conflict for row in result)
    finally:
        spark.stop()
