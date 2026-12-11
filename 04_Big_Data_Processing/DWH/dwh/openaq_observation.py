"""Local-first Spark prototype for the OpenAQ physical-observation Silver DWH.

This deliberately builds only the currently supportable physical-observation slice.
It does not publish a production manifest: Gate 0 and the DWH contract remain open.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
)

APPROVED_METRICS = {
    "pm25": ("PM25", "µg/m³", "µg/m³", "air_quality"),
    "pm1": ("PM1", "µg/m³", "µg/m³", "air_quality"),
    "temperature": ("TEMP", "c", "°C", "weather"),
    "relativehumidity": ("RH", "%", "%", "weather"),
}
BOUNDARY_VERSION = "CAPMAS_ADMIN1_2017"
SOURCE_CODE = "openaq"
SOURCE_TYPE = "ground_observation"
MAX_DOUBLE = 1.7976931348623157e308

RECORD_SCHEMA = StructType(
    [
        StructField("schema_version", StringType()),
        StructField("source", StringType()),
        StructField("country_code", StringType()),
        StructField("governorate", StringType()),
        StructField("governorate_ar", StringType()),
        StructField("latitude", DoubleType()),
        StructField("longitude", DoubleType()),
        StructField("timestamp", StringType()),
        StructField("ingested_at", StringType()),
        StructField(
            "data",
            StructType(
                [
                    StructField("pollutant", StringType()),
                    StructField("value", StringType()),
                    StructField("unit", StringType()),
                ]
            ),
        ),
        StructField(
            "metadata",
            StructType(
                [
                    StructField("location_id", StringType()),
                    StructField("location_name", StringType()),
                    StructField("locality", StringType()),
                    StructField("location_timezone", StringType()),
                    StructField("location_is_monitor", StringType()),
                    StructField("location_provider_json", StringType()),
                    StructField("location_owner_json", StringType()),
                    StructField("location_licenses_json", StringType()),
                    StructField("sensor_id", StringType()),
                    StructField("sensor_name", StringType()),
                    StructField("sensor_parameter_display_name", StringType()),
                    StructField("sensor_parameter_units", StringType()),
                ]
            ),
        ),
    ]
)

GEO_RETURN = StructType(
    [
        StructField("governorate_id", StringType()),
        StructField("governorate_name", StringType()),
        StructField("external_code", StringType()),
        StructField("match_count", IntegerType()),
    ]
)


LABEL_ALIASES = {
    "SHARKIA": "SHARQIA",
    "NORTH_SINIA": "NORTH_SINAI",
    "SOUTH_SINIA": "SOUTH_SINAI",
}


def _slug(name: str) -> str:
    token = re.sub(r"[^A-Z0-9]+", "_", (name or "").strip().upper()).strip("_")
    return LABEL_ALIASES.get(token, token)


def _normalize_governorate_column(column):
    """Normalize provider/polygon labels using the same canonical aliases."""
    token = F.upper(F.regexp_replace(F.trim(column), r"[^A-Za-z0-9]+", "_"))
    token = F.regexp_replace(token, r"^_+|_+$", "")
    aliases = F.create_map(
        *[
            item
            for alias, canonical in LABEL_ALIASES.items()
            for item in (F.lit(alias), F.lit(canonical))
        ]
    )
    normalized = F.coalesce(F.element_at(aliases, token), token)
    return F.when(
        token.isNull() | (token == ""),
        F.lit(None).cast("string"),
    ).otherwise(normalized)


def _point_on_segment(x: float, y: float, a: list, b: list) -> bool:
    eps = 1e-10
    cross = (x - a[0]) * (b[1] - a[1]) - (y - a[1]) * (b[0] - a[0])
    return (
        abs(cross) <= eps
        and min(a[0], b[0]) - eps <= x <= max(a[0], b[0]) + eps
        and min(a[1], b[1]) - eps <= y <= max(a[1], b[1]) + eps
    )


def _in_ring(x: float, y: float, ring: list[list[float]]) -> bool:
    inside = False
    for i in range(len(ring) - 1):
        a, b = ring[i], ring[i + 1]
        if _point_on_segment(x, y, a, b):
            return True
        if (a[1] > y) != (b[1] > y):
            cross_x = a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if x < cross_x:
                inside = not inside
    return inside


def _in_polygon(x: float, y: float, rings: list) -> bool:
    return (
        bool(rings)
        and _in_ring(x, y, rings[0])
        and not any(_in_ring(x, y, hole) for hole in rings[1:])
    )


def load_governorate_features(path: str) -> list[dict[str, Any]]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    features = doc.get("features", [])
    if len(features) != 27:
        raise ValueError(
            f"Expected 27 CAPMAS governorate polygons; found {len(features)}"
        )
    result = []
    for feature in features:
        props = feature["properties"]
        name = str(props.get("Gov_name") or "").strip()
        code = (
            str(props.get("كود_المحافظه") or props.get("Gov_Code") or "")
            .strip()
            .zfill(2)
        )
        if not name or not code:
            raise ValueError("Boundary feature is missing governorate name/code")
        geometry = feature["geometry"]
        kind, coordinates = geometry.get("type"), geometry.get("coordinates", [])
        polygon_rings = (
            [coordinates]
            if kind == "Polygon"
            else coordinates
            if kind == "MultiPolygon"
            else None
        )
        if polygon_rings is None:
            raise ValueError(f"Unsupported boundary geometry: {kind}")
        points = [point for rings in polygon_rings for ring in rings for point in ring]
        bounds = (
            min(point[0] for point in points),
            min(point[1] for point in points),
            max(point[0] for point in points),
            max(point[1] for point in points),
        )
        result.append(
            {
                "id": f"EG-GOV-{_slug(name)}",
                "name": name,
                "code": code,
                "geometry": geometry,
                "bounds": bounds,
            }
        )
    return result


def assign_governorate(features: list[dict[str, Any]]):
    def _assign(longitude, latitude):
        if longitude is None or latitude is None:
            return (None, None, None, 0)
        matches = []
        x, y = float(longitude), float(latitude)
        for item in features:
            min_x, min_y, max_x, max_y = item["bounds"]
            if x < min_x or x > max_x or y < min_y or y > max_y:
                continue
            geometry = item["geometry"]
            kind, coords = geometry.get("type"), geometry.get("coordinates", [])
            if kind == "Polygon":
                matched = _in_polygon(x, y, coords)
            elif kind == "MultiPolygon":
                matched = any(_in_polygon(x, y, polygon) for polygon in coords)
            else:
                raise ValueError(f"Unsupported boundary geometry: {kind}")
            if matched:
                matches.append(item)
        if len(matches) != 1:
            return (None, None, None, len(matches))
        item = matches[0]
        return (item["id"], item["name"], item["code"], 1)

    return F.udf(_assign, GEO_RETURN)


def _sha_key(*columns):
    return F.sha2(
        F.concat_ws(
            "|", *[F.coalesce(c.cast("string"), F.lit("<NULL>")) for c in columns]
        ),
        256,
    )


def _write_parquet(
    df: DataFrame, path: str, partition_by: tuple[str, ...] = ()
) -> None:
    writer = df.write.mode("errorifexists").option("compression", "snappy")
    if partition_by:
        writer = writer.partitionBy(*partition_by)
    writer.parquet(path)


def build(args) -> dict[str, Any]:
    spark = (
        SparkSession.builder.appName("EAQI-Silver-DWH-OpenAQ-Prototype")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.parquet.compression.codec", "snappy")
        .config("spark.sql.adaptive.enabled", "true")
        .getOrCreate()
    )
    try:
        boundary_features = load_governorate_features(args.boundary_geojson)
        assign_geo = assign_governorate(boundary_features)
        raw = spark.read.parquet(f"{args.bronze_root.rstrip('/')}/openaq_measurements")
        parsed = raw.withColumn("_r", F.from_json("raw_value", RECORD_SCHEMA)).select(
            "raw_value", "topic", "partition", "offset", "ingestion_timestamp", "_r.*"
        )
        data = (
            parsed.select(
                "raw_value",
                "topic",
                "partition",
                "offset",
                "ingestion_timestamp",
                F.col("schema_version"),
                F.col("source").alias("source_code"),
                "country_code",
                F.col("governorate").alias("source_governorate_label"),
                "governorate_ar",
                "latitude",
                "longitude",
                F.col("timestamp").alias("source_timestamp"),
                F.to_timestamp("timestamp").alias("event_time_utc"),
                F.to_timestamp("ingested_at").alias("source_ingested_at_utc"),
                F.lower(F.col("data.pollutant")).alias("source_metric_code"),
                F.col("data.value").cast("double").alias("source_value"),
                F.col("data.unit").alias("source_unit"),
                F.expr("try_cast(metadata.location_id as BIGINT)").alias("location_id"),
                F.expr("try_cast(metadata.sensor_id as BIGINT)").alias("sensor_id"),
                F.col("metadata.location_name").alias("location_name"),
                F.col("metadata.location_timezone").alias("location_timezone"),
                F.col("metadata.location_is_monitor").alias("location_is_monitor"),
                F.col("metadata.location_provider_json").alias("provider_json"),
                F.col("metadata.location_owner_json").alias("owner_json"),
                F.col("metadata.location_licenses_json").alias("licenses_json"),
                F.col("metadata.sensor_name").alias("sensor_name"),
                F.col("metadata.sensor_parameter_display_name").alias(
                    "sensor_parameter_name"
                ),
                F.col("metadata.sensor_parameter_units").alias("sensor_parameter_unit"),
            )
            .withColumn("canonical_metric", F.lit(None).cast("string"))
            .withColumn("canonical_unit", F.lit(None).cast("string"))
            .withColumn("metric_domain", F.lit(None).cast("string"))
        )

        metric_expr = F.create_map(
            *[
                item
                for code, values in APPROVED_METRICS.items()
                for item in (
                    F.lit(code),
                    F.struct(
                        F.lit(values[0]).alias("metric_code"),
                        F.lit(values[2]).alias("canonical_unit"),
                        F.lit(values[3]).alias("metric_domain"),
                        F.lit(values[1]).alias("required_source_unit"),
                    ),
                )
            ]
        )
        data = (
            data.withColumn(
                "_metric", F.element_at(metric_expr, F.col("source_metric_code"))
            )
            .withColumn("canonical_metric", F.col("_metric.metric_code"))
            .withColumn("canonical_unit", F.col("_metric.canonical_unit"))
            .withColumn("metric_domain", F.col("_metric.metric_domain"))
            .withColumn("required_source_unit", F.col("_metric.required_source_unit"))
            .withColumn("geo", assign_geo("longitude", "latitude"))
        )

        explicit_tz = F.col("source_timestamp").rlike(r"(Z|[+-][0-9]{2}:[0-9]{2})$")
        finite_value = (
            F.col("source_value").isNotNull()
            & ~F.isnan("source_value")
            & F.abs("source_value").between(0.0, MAX_DOUBLE)
        )
        nonnegative_required = F.col("source_metric_code").isin(
            "pm25", "pm1", "relativehumidity"
        )
        reasons = [
            F.when(F.col("raw_value").isNull(), "missing_raw_payload"),
            F.when(F.col("source_code") != SOURCE_CODE, "unexpected_source"),
            F.when(
                ~explicit_tz | F.col("event_time_utc").isNull(),
                "invalid_or_timezone_naive_timestamp",
            ),
            F.when(F.col("location_id").isNull(), "missing_location_id"),
            F.when(F.col("sensor_id").isNull(), "missing_sensor_id"),
            F.when(
                ~F.col("latitude").between(21.5, 32.2)
                | ~F.col("longitude").between(24.5, 37.0),
                "coordinates_out_of_egypt_bounds",
            ),
            F.when(~finite_value, "invalid_numeric_value"),
            F.when(
                nonnegative_required & (F.col("source_value") < 0),
                "negative_value_not_allowed",
            ),
            F.when(F.col("_metric").isNull(), "unmapped_metric_quarantined"),
            F.when(
                F.col("_metric").isNotNull()
                & (F.col("source_unit") != F.col("required_source_unit")),
                "source_unit_mismatch",
            ),
            F.when(F.col("geo.match_count") == 0, "governorate_polygon_not_found"),
            F.when(F.col("geo.match_count") > 1, "governorate_polygon_ambiguous"),
            F.when(F.col("topic") != "openaq-measurements", "topic_source_mismatch"),
        ]
        data = data.withColumn("reject_reason", F.concat_ws("|", *reasons))
        accepted = (
            data.filter(F.col("reject_reason") == "")
            .withColumn("event_hour_utc", F.date_trunc("hour", "event_time_utc"))
            .withColumn("source_key", _sha_key(F.col("source_code")))
            .withColumn(
                "location_key", _sha_key(F.col("source_code"), F.col("location_id"))
            )
            .withColumn(
                "sensor_key",
                _sha_key(
                    F.col("source_code"), F.col("location_id"), F.col("sensor_id")
                ),
            )
            .withColumn("metric_key", _sha_key(F.col("canonical_metric")))
            .withColumn(
                "_label_norm",
                _normalize_governorate_column(F.col("source_governorate_label")),
            )
            .withColumn(
                "_geo_norm",
                _normalize_governorate_column(F.col("geo.governorate_name")),
            )
            .withColumn(
                "_label_conflict",
                F.when(
                    F.col("_label_norm").isNotNull()
                    & F.col("_geo_norm").isNotNull()
                    & (F.col("_label_norm") != F.col("_geo_norm")),
                    1,
                ).otherwise(0),
            )
        )

        # Aggregate source measurements to the declared UTC-hour fact grain.
        fact = (
            accepted.groupBy(
                "event_hour_utc",
                "source_key",
                "location_key",
                "sensor_key",
                "metric_key",
                "source_code",
                "source_metric_code",
                "canonical_metric",
                "source_unit",
                "canonical_unit",
                F.col("geo.governorate_id").alias("governorate_key"),
                F.col("geo.governorate_name").alias("governorate_name"),
                F.col("geo.external_code").alias("governorate_external_code"),
            )
            .agg(
                F.first("sensor_id").cast("string").alias("source_sensor_id"),
                F.max("source_governorate_label").alias("source_governorate_label"),
                F.avg("source_value").alias("average_value"),
                F.count(F.lit(1)).cast("long").alias("sample_count"),
                F.min("event_time_utc").alias("source_event_time_min_utc"),
                F.max("event_time_utc").alias("source_event_time_max_utc"),
                F.min("source_ingested_at_utc").alias("first_ingested_at_utc"),
                F.max("source_ingested_at_utc").alias("last_ingested_at_utc"),
                F.max("_label_conflict").alias("_conflict"),
            )
            .withColumnRenamed("event_hour_utc", "event_time_utc")
            .withColumn("event_year", F.year("event_time_utc"))
            .withColumn("event_month", F.month("event_time_utc"))
            .withColumn(
                "date_key", F.date_format("event_time_utc", "yyyyMMdd").cast("int")
            )
            .withColumn(
                "time_key", F.date_format("event_time_utc", "HHmmss").cast("int")
            )
            .withColumn("source_label_conflict", F.col("_conflict").cast("boolean"))
            .drop("_conflict")
        )

        # Compact, deterministic dimensions. Hash keys remain stable across re-runs.
        dim_source = (
            accepted.select("source_key", "source_code")
            .distinct()
            .withColumn("source_type", F.lit(SOURCE_TYPE))
        )
        dim_metric = accepted.select(
            "metric_key",
            F.col("canonical_metric").alias("metric_code"),
            F.col("metric_domain"),
            F.col("canonical_unit"),
        ).distinct()
        dim_governorate = (
            accepted.select(
                F.col("geo.governorate_id").alias("governorate_key"),
                F.col("geo.governorate_name").alias("governorate_name"),
                F.col("geo.external_code").alias("external_code"),
            )
            .distinct()
            .withColumn("code_system", F.lit(BOUNDARY_VERSION))
            .withColumn("boundary_version", F.lit(BOUNDARY_VERSION))
        )
        # date_key is derived from the canonical UTC instant. Cairo local date is
        # hour-dependent and therefore cannot be a single-valued attribute of a
        # UTC date row; derive it from event_time_utc at query time instead.
        dim_date = (
            fact.select("date_key", F.to_date("event_time_utc").alias("calendar_date"))
            .distinct()
            .withColumn("year_number", F.year("calendar_date"))
            .withColumn("month_number", F.month("calendar_date"))
            .withColumn("day_number", F.dayofmonth("calendar_date"))
        )
        dim_time = (
            fact.select(
                "time_key",
                F.date_format("event_time_utc", "HH:mm:ss").alias("time_value"),
            )
            .distinct()
            .withColumn("hour_number", F.hour("time_value"))
            .withColumn("minute_number", F.minute("time_value"))
        )
        dim_sensor = (
            accepted.groupBy("source_key", "location_key", "sensor_key", "sensor_id")
            .agg(
                F.max("sensor_name").alias("sensor_name"),
                F.max("sensor_parameter_name").alias("sensor_parameter_name"),
                F.max("sensor_parameter_unit").alias("sensor_parameter_unit"),
                F.max("canonical_metric").alias("canonical_metric"),
                F.max("canonical_unit").alias("canonical_unit"),
                F.max("metric_domain").alias("metric_domain"),
            )
            .withColumnRenamed("sensor_id", "source_sensor_id")
        )
        dim_location = (
            accepted.groupBy("source_key", "location_key", "location_id")
            .agg(
                F.max("location_name").alias("location_name"),
                F.max("latitude").alias("latitude"),
                F.max("longitude").alias("longitude"),
                F.countDistinct(F.struct("latitude", "longitude")).alias(
                    "coordinate_variants"
                ),
                F.max("location_timezone").alias("source_timezone"),
                F.max("location_is_monitor").alias("is_monitor"),
                F.max("source_governorate_label").alias("source_governorate_label"),
                F.max("_label_conflict").alias("source_label_conflict"),
                F.max(F.col("geo.governorate_id")).alias("governorate_key"),
                F.max(F.col("geo.governorate_name")).alias("governorate_name"),
                F.max("provider_json").alias("provider_metadata_json"),
                F.max("owner_json").alias("owner_metadata_json"),
                F.max("licenses_json").alias("license_metadata_json"),
            )
            .withColumn("external_location_id", F.col("location_id").cast("string"))
            .withColumn(
                "metadata_completeness_status",
                F.when(
                    F.col("provider_metadata_json").isNotNull()
                    & F.col("owner_metadata_json").isNotNull()
                    & F.col("license_metadata_json").isNotNull()
                    & F.col("source_timezone").isNotNull()
                    & F.col("is_monitor").isNotNull(),
                    "COMPLETE",
                ).otherwise("INCOMPLETE"),
            )
            .withColumn("boundary_version", F.lit(BOUNDARY_VERSION))
            .withColumn("assignment_method", F.lit("point_in_polygon"))
        )
        lineage = (
            accepted.groupBy("topic", "partition")
            .agg(
                F.min("offset").alias("offset_start"),
                F.max("offset").alias("offset_end"),
                F.count(F.lit(1)).alias("accepted_source_rows"),
            )
            .withColumn("source_code", F.lit(SOURCE_CODE))
            .withColumn(
                "source_batch_id",
                F.concat_ws(":", "topic", "partition", "offset_start", "offset_end"),
            )
        )

        input_rows = data.count()
        accepted_rows = accepted.count()
        quarantined = data.filter(F.col("reject_reason") != "")
        quarantined_rows = quarantined.count()
        fact_rows = fact.count()
        incomplete_locations = dim_location.filter(
            F.col("metadata_completeness_status") != "COMPLETE"
        ).count()
        conflicting_facts = fact.filter(F.col("source_label_conflict")).count()
        coordinate_conflicts = dim_location.filter(
            F.col("coordinate_variants") != 1
        ).count()
        report = {
            "prototype_version": "0.1",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "execution_environment": "local_spark_docker",
            "input": {"bronze_dataset": "openaq_measurements", "rows": input_rows},
            "scope": {
                "built_fact": "fact_air_quality_observation_hourly",
                "built_dimensions": [
                    "dim_date",
                    "dim_time",
                    "dim_governorate",
                    "dim_data_source",
                    "dim_metric",
                    "dim_monitoring_location",
                    "dim_sensor",
                ],
                "held_back_sources": {
                    "open_meteo_air_quality": "model run/grid provenance and native cadence unresolved",
                    "open_meteo_weather": "provider model/grid provenance and unit/interval contract unresolved",
                },
            },
            "quality": {
                "accepted_source_rows": accepted_rows,
                "quarantined_source_rows": quarantined_rows,
                "fact_rows": fact_rows,
                "incomplete_location_metadata": incomplete_locations,
                "source_label_conflict_fact_rows": conflicting_facts,
                "locations_with_coordinate_variants": coordinate_conflicts,
                "quarantine_reason_counts": {
                    row["reject_reason"]: row["count"]
                    for row in quarantined.groupBy("reject_reason").count().collect()
                },
            },
            "publication": {
                "status": "LOCAL_PROTOTYPE_ONLY",
                "committed_manifest_written": False,
                "reason": "Gate 0 is not passed; contract v0.2 remains draft and production writes are prohibited.",
                "output_root": args.output_root,
            },
            "open_blockers": [
                "D1/D5: source-label conflict policy owner sign-off and boundary vintage/license",
                "D2: UM003 semantic validation; quarantined",
                "D3/D14: complete effective-dated provider/owner/license/timezone/monitor metadata",
                "D6/D12/D13: model/grid/run provenance, native cadence and AQI-field persistence",
                "D7: source-specific timezone fallback policy",
                "D8: deterministic batch identity owner review",
                "D10: Azure identity/private networking verification",
            ],
        }
        if not accepted_rows:
            raise RuntimeError(
                f"No OpenAQ rows passed the prototype gates; report={report}"
            )

        # New, unique prototype path only. Existing Silver/Gold/checkpoints are untouched.
        _write_parquet(dim_source, f"{args.output_root}/dimensions/dim_data_source")
        _write_parquet(dim_metric, f"{args.output_root}/dimensions/dim_metric")
        _write_parquet(
            dim_governorate, f"{args.output_root}/dimensions/dim_governorate"
        )
        _write_parquet(dim_date, f"{args.output_root}/dimensions/dim_date")
        _write_parquet(dim_time, f"{args.output_root}/dimensions/dim_time")
        _write_parquet(
            dim_location, f"{args.output_root}/dimensions/dim_monitoring_location"
        )
        _write_parquet(dim_sensor, f"{args.output_root}/dimensions/dim_sensor")
        _write_parquet(
            fact,
            f"{args.output_root}/facts/fact_air_quality_observation_hourly",
            ("event_year", "event_month"),
        )
        _write_parquet(
            quarantined, f"{args.output_root}/quarantine/openaq_measurements"
        )
        _write_parquet(lineage, f"{args.output_root}/lineage/source_batch_registry")
        report_path = f"{args.output_root}/prototype_quality_report.json"
        Path(report_path).parent.mkdir(parents=True, exist_ok=True)
        Path(report_path).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report
    finally:
        spark.stop()


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bronze-root", default="/opt/project-data/bronze")
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--boundary-geojson", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(build(parse_args()), ensure_ascii=False, indent=2))
