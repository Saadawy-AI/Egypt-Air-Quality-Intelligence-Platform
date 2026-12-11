"""Stream-rebuild Bronze event panels with verified response-vintage metadata."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ingestion.utils.provider_vintage_metadata import (  # noqa: E402
    extract_open_meteo_vintage_metadata,
)
from ingestion.utils.openaq_response_vintage import (  # noqa: E402
    extract_openaq_response_vintage,
)
from ingestion.utils.openaq_coordinate_quality import (  # noqa: E402
    assess_openaq_location_coordinates,
)

OUT = ROOT / "data/processed/ml_multisource_v9"
BUILD_WARNINGS: list[dict] = []


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_bronze_event_panels() -> tuple[dict, list[str]]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    bronze = ROOT / "data/bronze"
    outputs = {}
    details = []
    output_schema = pa.schema(
        [
            ("source_name", pa.string()),
            ("source_product", pa.string()),
            ("source_cohort_id", pa.string()),
            ("source_record_id", pa.string()),
            ("target_semantics", pa.string()),
            ("record_role", pa.string()),
            ("model_code", pa.string()),
            ("model_run_id", pa.string()),
            ("pollutant_code", pa.string()),
            ("variable_code", pa.string()),
            ("station_id", pa.string()),
            ("location_id", pa.string()),
            ("governorate", pa.string()),
            ("latitude", pa.float64()),
            ("longitude", pa.float64()),
            ("valid_time_utc", pa.string()),
            ("retrieved_at_utc", pa.string()),
            ("ingestion_observed_at_utc", pa.string()),
            ("available_at_utc", pa.string()),
            ("provider_run_initialisation_utc_observed", pa.string()),
            ("provider_run_available_at_utc_observed", pa.string()),
            ("provider_metadata_binding_status", pa.string()),
            ("http_response_binding_status", pa.string()),
            ("http_status", pa.int32()),
            ("lineage_complete", pa.bool_()),
            ("location_coordinate_qa_status", pa.string()),
            ("location_coordinate_qa_json", pa.string()),
            ("location_coordinate_qa_source", pa.string()),
            ("location_coordinate_axis_swap_suspected", pa.bool_()),
            ("location_coordinate_label_distance_km", pa.float64()),
            ("location_coordinate_reversed_label_distance_km", pa.float64()),
            ("sensor_metadata_response_count", pa.int32()),
            ("sensor_metadata_response_sha256_json", pa.string()),
            ("location_metadata_response_count", pa.int32()),
            ("location_metadata_response_sha256_json", pa.string()),
            ("response_received_at_utc", pa.string()),
            ("response_date_header", pa.string()),
            ("response_etag", pa.string()),
            ("raw_sha256", pa.string()),
            ("raw_response_bytes", pa.int64()),
            ("averaging_period", pa.string()),
            ("prediction_origin_utc", pa.string()),
            ("availability_verified", pa.bool_()),
            ("spatial_support_type", pa.string()),
            ("value_standardized", pa.float64()),
            ("unit", pa.string()),
            ("quality_status", pa.string()),
            ("kafka_topic", pa.string()),
            ("kafka_partition", pa.int32()),
            ("kafka_offset", pa.int64()),
            ("kafka_timestamp", pa.string()),
            ("kafka_ingestion_timestamp", pa.string()),
            ("payload_ingested_at", pa.string()),
            ("availability_eligibility", pa.string()),
        ]
    )

    for folder_name, panel_name, expected_source in (
        ("air_quality", "open_meteo_air_quality_bronze", "open_meteo_air_quality"),
        ("weather", "open_meteo_weather_bronze", "open_meteo_weather"),
        ("openaq_measurements", "openaq_measurements_bronze", "openaq"),
    ):
        folder = bronze / folder_name
        if not folder.exists():
            continue
        parquet_files = sorted(folder.rglob("*.parquet"))
        read_errors = []
        panel_path = OUT / f"{panel_name}.parquet"
        writer = None
        total_rows = 0
        synthetic_rows = 0
        try:
            for parquet_file in parquet_files:
                try:
                    parquet_reader = pq.ParquetFile(parquet_file)
                    batches = parquet_reader.iter_batches(
                        batch_size=5000,
                        columns=[
                            "raw_value",
                            "topic",
                            "partition",
                            "offset",
                            "kafka_timestamp",
                            "ingestion_timestamp",
                        ],
                    )
                    for batch in batches:
                        source_frame = batch.to_pandas()
                        records = []
                        for row in source_frame.itertuples(index=False):
                            try:
                                payload = json.loads(row.raw_value)
                            except (TypeError, json.JSONDecodeError):
                                continue
                            if payload.get("source") != expected_source:
                                continue
                            data = payload.get("data")
                            if not isinstance(data, dict):
                                continue
                            metadata = (
                                payload.get("metadata")
                                if isinstance(payload.get("metadata"), dict)
                                else {}
                            )
                            valid_time = payload.get("timestamp")
                            ingestion_observed = row.ingestion_timestamp
                            ingested = payload.get("ingested_at")
                            if expected_source in {
                                "open_meteo_air_quality",
                                "open_meteo_weather",
                            }:
                                vintage = extract_open_meteo_vintage_metadata(
                                    payload,
                                    ingestion_observed_at_utc=(
                                        str(ingestion_observed)
                                        if pd.notna(ingestion_observed)
                                        else None
                                    ),
                                )
                                hourly_units = vintage["hourly_units"]
                            else:
                                vintage = extract_openaq_response_vintage(metadata)
                                vintage.update(
                                    {
                                        "ingestion_observed_at_utc": (
                                            str(ingestion_observed)
                                            if pd.notna(ingestion_observed)
                                            else None
                                        ),
                                        "model_code": None,
                                        "model_run_id": None,
                                        "provider_run_initialisation_utc_observed": None,
                                        "provider_run_available_at_utc_observed": None,
                                        "hourly_units": {},
                                    }
                                )
                                hourly_units = {}

                            measurement = (
                                payload.get("measurement")
                                if isinstance(payload.get("measurement"), dict)
                                else {}
                            )
                            sensor = (
                                payload.get("sensor")
                                if isinstance(payload.get("sensor"), dict)
                                else {}
                            )
                            location = (
                                payload.get("location")
                                if isinstance(payload.get("location"), dict)
                                else {}
                            )
                            coordinate_quality = None
                            coordinate_quality_source = None
                            if expected_source == "openaq":
                                coordinate_quality = assess_openaq_location_coordinates(
                                    {
                                        "coordinates": {
                                            "latitude": payload.get("latitude"),
                                            "longitude": payload.get("longitude"),
                                        }
                                    },
                                    payload.get("governorate"),
                                )
                                coordinate_quality_source = "panel_build_centroid_sanity_screen_not_polygon_assignment"
                            measurement_period = measurement.get("period") or {}
                            parameter = (
                                measurement.get("parameter")
                                or sensor.get("parameter")
                                or {}
                            )
                            openaq_unit = (
                                (
                                    metadata.get("sensor_parameter_units")
                                    or parameter.get("units")
                                    or data.get("unit")
                                )
                                if expected_source == "openaq"
                                else None
                            )
                            is_test = (
                                bool(metadata.get("test", False))
                                or metadata.get("description")
                                == "Kafka integration test"
                            )
                            partition = row.partition
                            offset = row.offset
                            if pd.notna(partition) and pd.notna(offset):
                                transport_identity = (
                                    f"{row.topic}:{int(partition)}:{int(offset)}"
                                )
                            else:
                                raw_value = str(row.raw_value)
                                raw_digest = hashlib.sha256(
                                    raw_value.encode("utf-8")
                                ).hexdigest()
                                transport_identity = f"{parquet_file.relative_to(ROOT).as_posix()}:{raw_digest}"

                            for variable, value in data.items():
                                if isinstance(value, bool) or not isinstance(
                                    value, (int, float)
                                ):
                                    continue
                                pollutant = {
                                    "pm2_5": "PM25",
                                    "pm25": "PM25",
                                    "pm10": "PM10",
                                    "pm1": "PM1",
                                    "carbon_monoxide": "CO",
                                    "nitrogen_dioxide": "NO2",
                                    "sulphur_dioxide": "SO2",
                                    "ozone": "O3",
                                }.get(str(variable).lower())
                                if expected_source == "openaq":
                                    pollutant = str(
                                        metadata.get("pollutant")
                                        or data.get("pollutant")
                                        or parameter.get("name")
                                        or variable
                                    ).upper()
                                semantics = (
                                    "station_observation"
                                    if expected_source == "openaq"
                                    else "forecast_pollutant_output"
                                    if expected_source == "open_meteo_air_quality"
                                    and pollutant
                                    else "forecast_weather_output"
                                )
                                records.append(
                                    {
                                        "source_name": "OpenAQ"
                                        if expected_source == "openaq"
                                        else "Open-Meteo",
                                        "source_product": "Bronze raw event",
                                        "source_cohort_id": f"bronze_{folder_name}",
                                        "source_record_id": f"{transport_identity}:{variable}",
                                        "target_semantics": semantics,
                                        "record_role": "reference",
                                        "model_code": vintage.get("model_code"),
                                        "model_run_id": vintage.get("model_run_id"),
                                        "pollutant_code": pollutant,
                                        "variable_code": str(variable),
                                        "station_id": str(
                                            metadata.get("sensor_id")
                                            or sensor.get("id")
                                        )
                                        if metadata.get("sensor_id") is not None
                                        or sensor.get("id") is not None
                                        else None,
                                        "location_id": str(
                                            metadata.get("location_id")
                                            or location.get("id")
                                        )
                                        if metadata.get("location_id") is not None
                                        or location.get("id") is not None
                                        else None,
                                        "governorate": str(payload.get("governorate"))
                                        if payload.get("governorate") is not None
                                        else None,
                                        "latitude": float(payload["latitude"])
                                        if payload.get("latitude") is not None
                                        else None,
                                        "longitude": float(payload["longitude"])
                                        if payload.get("longitude") is not None
                                        else None,
                                        "valid_time_utc": str(valid_time)
                                        if valid_time is not None
                                        else None,
                                        "retrieved_at_utc": vintage.get(
                                            "retrieved_at_utc"
                                        ),
                                        "ingestion_observed_at_utc": vintage.get(
                                            "ingestion_observed_at_utc"
                                        ),
                                        "available_at_utc": vintage.get(
                                            "available_at_utc"
                                        ),
                                        "provider_run_initialisation_utc_observed": vintage.get(
                                            "provider_run_initialisation_utc_observed"
                                        ),
                                        "provider_run_available_at_utc_observed": vintage.get(
                                            "provider_run_available_at_utc_observed"
                                        ),
                                        "provider_metadata_binding_status": vintage.get(
                                            "provider_metadata_binding_status"
                                        ),
                                        "http_response_binding_status": vintage.get(
                                            "http_response_binding_status"
                                        ),
                                        "http_status": vintage.get("http_status"),
                                        "lineage_complete": bool(
                                            vintage.get("lineage_complete", False)
                                        ),
                                        "location_coordinate_qa_status": (
                                            coordinate_quality.get("status")
                                            if coordinate_quality
                                            else None
                                        ),
                                        "location_coordinate_qa_json": (
                                            json.dumps(
                                                coordinate_quality,
                                                ensure_ascii=False,
                                                sort_keys=True,
                                            )
                                            if coordinate_quality
                                            else None
                                        ),
                                        "location_coordinate_qa_source": coordinate_quality_source,
                                        "location_coordinate_axis_swap_suspected": (
                                            coordinate_quality.get("status")
                                            == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
                                            if coordinate_quality
                                            else None
                                        ),
                                        "location_coordinate_label_distance_km": (
                                            coordinate_quality.get(
                                                "declared_governorate_centroid_distance_km"
                                            )
                                            if coordinate_quality
                                            else None
                                        ),
                                        "location_coordinate_reversed_label_distance_km": (
                                            coordinate_quality.get(
                                                "reversed_axis_declared_centroid_distance_km"
                                            )
                                            if coordinate_quality
                                            else None
                                        ),
                                        "sensor_metadata_response_count": int(
                                            vintage.get(
                                                "sensor_metadata_response_count", 0
                                            )
                                        ),
                                        "sensor_metadata_response_sha256_json": json.dumps(
                                            vintage.get(
                                                "sensor_metadata_response_sha256", []
                                            ),
                                            separators=(",", ":"),
                                        ),
                                        "location_metadata_response_count": int(
                                            vintage.get(
                                                "location_metadata_response_count", 0
                                            )
                                        ),
                                        "location_metadata_response_sha256_json": json.dumps(
                                            vintage.get(
                                                "location_metadata_response_sha256", []
                                            ),
                                            separators=(",", ":"),
                                        ),
                                        "response_received_at_utc": vintage.get(
                                            "response_received_at_utc"
                                        ),
                                        "response_date_header": vintage.get(
                                            "response_date_header"
                                        ),
                                        "response_etag": vintage.get("response_etag"),
                                        "raw_sha256": vintage.get("raw_sha256"),
                                        "raw_response_bytes": vintage.get(
                                            "raw_response_bytes"
                                        ),
                                        "averaging_period": metadata.get("interval")
                                        or measurement_period.get("interval"),
                                        "prediction_origin_utc": None,
                                        "availability_verified": bool(
                                            vintage.get("availability_verified", False)
                                        ),
                                        "spatial_support_type": "station_point"
                                        if expected_source == "openaq"
                                        else "provider_location_point",
                                        "value_standardized": float(value),
                                        "unit": hourly_units.get(variable)
                                        or openaq_unit
                                        or "unit_unverified",
                                        "quality_status": "synthetic_test"
                                        if is_test
                                        else "raw_event_unqualified",
                                        "kafka_topic": str(row.topic)
                                        if row.topic is not None
                                        else None,
                                        "kafka_partition": int(partition)
                                        if pd.notna(partition)
                                        else None,
                                        "kafka_offset": int(offset)
                                        if pd.notna(offset)
                                        else None,
                                        "kafka_timestamp": str(row.kafka_timestamp)
                                        if pd.notna(row.kafka_timestamp)
                                        else None,
                                        "kafka_ingestion_timestamp": str(
                                            ingestion_observed
                                        )
                                        if pd.notna(ingestion_observed)
                                        else None,
                                        "payload_ingested_at": str(ingested)
                                        if ingested is not None
                                        else None,
                                        "availability_eligibility": (
                                            "PIT_ELIGIBLE"
                                            if vintage.get("availability_verified")
                                            else "BLOCKED_STATION_SENSOR_QA_AND_SPATIAL_TEMPORAL_QUALIFICATION"
                                            if expected_source == "openaq"
                                            and vintage.get("lineage_complete")
                                            else "BLOCKED_STATION_SENSOR_QA_AND_RETRIEVAL_LINEAGE"
                                            if expected_source == "openaq"
                                            else "BLOCKED_PROVIDER_AVAILABILITY_OR_RUN_ID_UNVERIFIED"
                                        ),
                                    }
                                )
                        if records:
                            part = pd.DataFrame.from_records(records)
                            table = pa.Table.from_pandas(
                                part,
                                schema=output_schema,
                                preserve_index=False,
                                safe=False,
                            )
                            if writer is None:
                                writer = pq.ParquetWriter(
                                    panel_path, output_schema, compression="zstd"
                                )
                            writer.write_table(table)
                            total_rows += len(part)
                            synthetic_rows += int(
                                part["quality_status"].eq("synthetic_test").sum()
                            )
                except Exception as exc:
                    read_errors.append(
                        {
                            "file": parquet_file.relative_to(ROOT).as_posix(),
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
                    BUILD_WARNINGS.append(
                        {
                            "source_panel": panel_name,
                            "file": parquet_file.relative_to(ROOT).as_posix(),
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
        finally:
            if writer is not None:
                writer.close()

        if not total_rows:
            details.append(
                f"{panel_name}: no valid rows; unreadable Parquet files={len(read_errors)}"
            )
            continue
        outputs[panel_name] = {
            "file": panel_path.relative_to(ROOT).as_posix(),
            "rows": int(total_rows),
            "columns": output_schema.names,
            "sha256": sha256(panel_path),
            "bytes": panel_path.stat().st_size,
        }
        details.append(
            f"{panel_name}: {total_rows} variable-level raw events; "
            f"{synthetic_rows} synthetic/test events; "
            f"{len(read_errors)} unreadable Parquet files"
        )
    return outputs, details
