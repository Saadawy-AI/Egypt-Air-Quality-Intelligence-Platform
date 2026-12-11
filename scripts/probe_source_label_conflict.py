"""Regression probe for source-label vs point-in-polygon conflict semantics."""

from __future__ import annotations

import sys
from pathlib import Path

from pyspark.sql import SparkSession, functions as F

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
sys.path.insert(0, str(ROOT / "04_Big_Data_Processing" / "Shared_Components"))

from dwh.openaq_observation import _normalize_governorate_column  # noqa: E402


def main() -> int:
    spark = (
        SparkSession.builder.appName("EAQI-Source-Label-Conflict-Probe")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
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
                "source_normalized",
                _normalize_governorate_column(F.col("source_label")),
            )
            .withColumn(
                "polygon_normalized",
                _normalize_governorate_column(F.col("polygon_name")),
            )
            .withColumn(
                "actual_conflict",
                F.when(
                    F.col("source_normalized").isNotNull()
                    & F.col("polygon_normalized").isNotNull()
                    & (F.col("source_normalized") != F.col("polygon_normalized")),
                    1,
                ).otherwise(0),
            )
        )
        mismatches = result.filter(
            F.col("actual_conflict") != F.col("expected_conflict")
        ).count()
        if mismatches:
            result.show(truncate=False)
            raise AssertionError(f"source-label conflict mismatches={mismatches}")
        result.show(truncate=False)
        print("SOURCE_LABEL_CONFLICT_PROBE=PASS cases=8")
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
