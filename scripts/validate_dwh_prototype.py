"""Read-only reconciliation audit for an isolated Silver DWH prototype."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spark"))
from dwh.openaq_observation import _normalize_governorate_column


DIMENSIONS = {
    "dim_data_source": "source_key",
    "dim_metric": "metric_key",
    "dim_governorate": "governorate_key",
    "dim_date": "date_key",
    "dim_time": "time_key",
    "dim_monitoring_location": "location_key",
    "dim_sensor": "sensor_key",
}
FACT_GRAIN = [
    "event_time_utc",
    "source_key",
    "location_key",
    "sensor_key",
    "metric_key",
]
FACT_FKS = {
    "source_key": ("dim_data_source", "source_key"),
    "metric_key": ("dim_metric", "metric_key"),
    "governorate_key": ("dim_governorate", "governorate_key"),
    "date_key": ("dim_date", "date_key"),
    "time_key": ("dim_time", "time_key"),
    "location_key": ("dim_monitoring_location", "location_key"),
    "sensor_key": ("dim_sensor", "sensor_key"),
}


def _orphan_count(child, child_key: str, parent, parent_key: str) -> int:
    child_keys = child.select(child_key).distinct()
    parent_keys = parent.select(parent_key).distinct()
    return child_keys.join(
        parent_keys,
        child_keys[child_key] == parent_keys[parent_key],
        "left_anti",
    ).count()


def audit(root: str) -> dict:
    base = Path(root)
    report_path = base / "prototype_quality_report.json"
    if not report_path.is_file():
        raise FileNotFoundError(report_path)
    report = json.loads(report_path.read_text(encoding="utf-8"))

    spark = (
        SparkSession.builder.appName("EAQI-DWH-Prototype-ReadOnly-Reconciliation")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    try:
        fact_path = base / "facts" / "fact_air_quality_observation_hourly"
        quarantine_path = base / "quarantine" / "openaq_measurements"
        fact = spark.read.parquet(str(fact_path))
        quarantine = spark.read.parquet(str(quarantine_path))
        dimensions = {
            name: spark.read.parquet(str(base / "dimensions" / name))
            for name in DIMENSIONS
        }

        actual_fact_rows = fact.count()
        actual_quarantine_rows = quarantine.count()
        sample_count_sum = fact.agg(F.sum("sample_count")).first()[0] or 0
        input_rows = report["input"]["rows"]
        accepted_rows = report["quality"]["accepted_source_rows"]
        report_quarantine = report["quality"]["quarantined_source_rows"]

        source_label_normalized = _normalize_governorate_column(
            F.col("source_governorate_label")
        )
        polygon_label_normalized = _normalize_governorate_column(
            F.col("governorate_name")
        )
        expected_label_conflict = (
            source_label_normalized.isNotNull()
            & polygon_label_normalized.isNotNull()
            & (source_label_normalized != polygon_label_normalized)
        )
        label_conflict_mismatch_rows = fact.filter(
            F.col("source_label_conflict") != expected_label_conflict
        ).count()
        label_conflict_fact_rows = fact.filter(
            F.col("source_label_conflict") == F.lit(True)
        ).count()
        label_conflict_location_rows = (
            dimensions["dim_monitoring_location"]
            .filter(F.col("source_label_conflict") == F.lit(True))
            .count()
        )
        label_conflict_rows_missing_labels = fact.filter(
            (F.col("source_label_conflict") == F.lit(True))
            & (
                F.col("source_governorate_label").isNull()
                | F.col("governorate_name").isNull()
            )
        ).count()

        checks = {
            "fact_rows_match_report": actual_fact_rows
            == report["quality"]["fact_rows"],
            "quarantine_rows_match_report": actual_quarantine_rows == report_quarantine,
            "input_rows_reconcile": input_rows == accepted_rows + report_quarantine,
            "fact_sample_counts_reconcile": sample_count_sum == accepted_rows,
            "fact_grain_unique": fact.groupBy(*FACT_GRAIN)
            .count()
            .filter("count > 1")
            .limit(1)
            .count()
            == 0,
            "fact_keys_non_null": fact.filter(
                " OR ".join(f"{column} IS NULL" for column in FACT_FKS)
            )
            .limit(1)
            .count()
            == 0,
            "fact_samples_positive": fact.filter(
                "sample_count IS NULL OR sample_count <= 0"
            )
            .limit(1)
            .count()
            == 0,
            "fact_values_finite": fact.filter(
                "average_value IS NULL OR isnan(average_value) OR abs(average_value) = CAST('Infinity' AS DOUBLE)"
            )
            .limit(1)
            .count()
            == 0,
            "fact_event_time_non_null": fact.filter("event_time_utc IS NULL")
            .limit(1)
            .count()
            == 0,
            "source_label_conflict_flag_matches_normalized_labels": label_conflict_mismatch_rows
            == 0,
            "source_label_conflict_flag_non_null": fact.filter(
                F.col("source_label_conflict").isNull()
            )
            .limit(1)
            .count()
            == 0,
            "source_label_conflict_rows_have_both_labels": label_conflict_rows_missing_labels
            == 0,
        }

        dimension_key_counts = {}
        for name, key in DIMENSIONS.items():
            dim = dimensions[name]
            dimension_key_counts[name] = {
                "rows": dim.count(),
                "distinct_keys": dim.select(key).distinct().count(),
                "null_keys": dim.filter(F.col(key).isNull()).count(),
            }
            checks[f"{name}_key_unique_non_null"] = (
                dimension_key_counts[name]["rows"]
                == dimension_key_counts[name]["distinct_keys"]
                and dimension_key_counts[name]["null_keys"] == 0
            )

        fact_orphans = {}
        for fact_key, (dimension_name, dimension_key) in FACT_FKS.items():
            fact_orphans[fact_key] = _orphan_count(
                fact, fact_key, dimensions[dimension_name], dimension_key
            )
            checks[f"fk_{fact_key}_resolved"] = fact_orphans[fact_key] == 0

        dimension_relationships = [
            (
                "dim_monitoring_location.source_key",
                dimensions["dim_monitoring_location"],
                "source_key",
                dimensions["dim_data_source"],
                "source_key",
            ),
            (
                "dim_monitoring_location.governorate_key",
                dimensions["dim_monitoring_location"],
                "governorate_key",
                dimensions["dim_governorate"],
                "governorate_key",
            ),
            (
                "dim_sensor.source_key",
                dimensions["dim_sensor"],
                "source_key",
                dimensions["dim_data_source"],
                "source_key",
            ),
            (
                "dim_sensor.location_key",
                dimensions["dim_sensor"],
                "location_key",
                dimensions["dim_monitoring_location"],
                "location_key",
            ),
        ]
        dimension_orphans = {}
        for label, child, child_key, parent, parent_key in dimension_relationships:
            count = _orphan_count(child, child_key, parent, parent_key)
            dimension_orphans[label] = count
            checks[f"fk_{label}_resolved"] = count == 0

        # The sensor dimension is source- and location-scoped. Its source/location
        # identity must agree with the referenced monitoring-location row.
        sensor_location_mismatch = (
            dimensions["dim_sensor"]
            .alias("s")
            .join(
                dimensions["dim_monitoring_location"].alias("l"),
                F.col("s.location_key") == F.col("l.location_key"),
                "inner",
            )
            .filter(F.col("s.source_key") != F.col("l.source_key"))
            .limit(1)
            .count()
        )
        checks["sensor_location_source_consistent"] = sensor_location_mismatch == 0

        # Reconcile the fact's denormalized governorate and source attributes
        # with its canonical location/source dimensions.
        fact_location_mismatch = (
            fact.alias("f")
            .join(
                dimensions["dim_monitoring_location"].alias("l"),
                F.col("f.location_key") == F.col("l.location_key"),
                "inner",
            )
            .filter(
                (F.col("f.governorate_key") != F.col("l.governorate_key"))
                | (F.col("f.source_key") != F.col("l.source_key"))
            )
            .limit(1)
            .count()
        )
        checks["fact_location_attributes_consistent"] = fact_location_mismatch == 0

        # Canonical date/time surrogate keys must be derived from the UTC event
        # instant, not from a local wall-clock timestamp.
        temporal_mismatch = (
            fact.filter(
                (
                    F.col("date_key")
                    != F.date_format("event_time_utc", "yyyyMMdd").cast("int")
                )
                | (
                    F.col("time_key")
                    != (
                        F.hour("event_time_utc") * F.lit(10000)
                        + F.minute("event_time_utc") * F.lit(100)
                        + F.second("event_time_utc")
                    )
                )
            )
            .limit(1)
            .count()
        )
        checks["fact_date_time_keys_match_utc_event_time"] = temporal_mismatch == 0

        date_dim_mismatch = (
            dimensions["dim_date"]
            .filter(
                F.col("date_key")
                != F.date_format("calendar_date", "yyyyMMdd").cast("int")
            )
            .limit(1)
            .count()
        )
        checks["dim_date_key_matches_utc_calendar_date"] = date_dim_mismatch == 0

        time_dim_mismatch = (
            dimensions["dim_time"]
            .filter(
                F.col("time_key")
                != (
                    F.col("hour_number") * F.lit(10000)
                    + F.col("minute_number") * F.lit(100)
                    + F.split("time_value", ":").getItem(2).cast("int")
                )
            )
            .limit(1)
            .count()
        )
        checks["dim_time_key_matches_time_attributes"] = time_dim_mismatch == 0

        result = {
            "audit_type": "READ_ONLY_LOCAL_PROTOTYPE_RECONCILIATION",
            "publication_status": report.get("publication", {}).get("status"),
            "root": str(base),
            "counts": {
                "input_rows": input_rows,
                "accepted_source_rows": accepted_rows,
                "quarantined_source_rows_report": report_quarantine,
                "quarantined_source_rows_actual": actual_quarantine_rows,
                "fact_rows_report": report["quality"]["fact_rows"],
                "fact_rows_actual": actual_fact_rows,
                "fact_sample_count_sum": sample_count_sum,
            },
            "dimension_key_counts": dimension_key_counts,
            "source_label_conflicts": {
                "fact_rows": label_conflict_fact_rows,
                "location_dimension_rows": label_conflict_location_rows,
                "flag_mismatch_rows": label_conflict_mismatch_rows,
                "rows_missing_source_or_polygon_label": label_conflict_rows_missing_labels,
            },
            "fact_foreign_key_orphans": fact_orphans,
            "dimension_foreign_key_orphans": dimension_orphans,
            "checks": checks,
            "passed": all(checks.values()),
        }
        return result
    finally:
        spark.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        default="/opt/project-data/silver/dwh_prototype/run_20261208_02",
    )
    args = parser.parse_args()
    result = audit(args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
