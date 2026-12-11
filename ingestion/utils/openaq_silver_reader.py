"""Canonical read-time projection for OpenAQ Silver Parquet schema variants.

This module never rewrites source Parquet files. It is a DWH-consumer boundary.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq


CANONICAL_SCHEMA = pa.schema(
    [
        pa.field("record_id", pa.string(), nullable=False),
        pa.field("source_code", pa.string(), nullable=False),
        pa.field("source_location_id", pa.string()),
        pa.field("source_location_name", pa.string()),
        pa.field("source_locality", pa.string()),
        pa.field("source_sensor_id", pa.string()),
        pa.field("source_sensor_name", pa.string()),
        pa.field("source_sensor_parameter_name", pa.string()),
        pa.field("source_sensor_parameter_unit", pa.string()),
        pa.field("source_metric", pa.string()),
        pa.field("source_value", pa.float64()),
        pa.field("source_unit", pa.string()),
        pa.field("event_time_utc", pa.timestamp("ns", tz="UTC"), nullable=False),
        pa.field("source_timestamp", pa.string()),
        pa.field("source_governorate_label", pa.string()),
        pa.field("latitude", pa.float64()),
        pa.field("longitude", pa.float64()),
        pa.field("provider_name", pa.string()),
        pa.field("owner_name", pa.string()),
        pa.field("source_timezone", pa.string()),
        pa.field("is_monitor", pa.bool_()),
        pa.field("is_mobile", pa.bool_()),
        pa.field("license_name", pa.string()),
        pa.field("license_attribution", pa.string()),
        pa.field("provider_metadata_json", pa.string()),
        pa.field("owner_metadata_json", pa.string()),
        pa.field("license_metadata_json", pa.string()),
        pa.field("ingestion_date", pa.date32()),
        pa.field("batch_id", pa.string()),
    ]
)


def _map_value(value: object) -> dict:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        return dict(value)
    raise TypeError(f"Unsupported Arrow map representation: {type(value).__name__}")


def _json_payload(value: object, expected_type: type, field: str):
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in OpenAQ metadata field {field}") from exc
    if not isinstance(value, expected_type):
        raise ValueError(
            f"OpenAQ metadata field {field} must decode to "
            f"{expected_type.__name__}, got {type(value).__name__}"
        )
    return value


def _json_text(value: object) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def read_openaq_silver_projection(paths: Iterable[str | Path]) -> pa.Table:
    """Read, union and explicitly project OpenAQ Silver files into a stable schema."""
    files = [Path(path) for path in paths]
    if not files:
        raise ValueError("At least one OpenAQ Silver Parquet file is required.")
    for path in files:
        if not path.is_file() or path.suffix.lower() != ".parquet":
            raise ValueError(f"Not a Parquet file: {path}")

    schemas = [pq.ParquetFile(path).schema_arrow for path in files]
    unified = pa.unify_schemas(schemas, promote_options="permissive")
    required = {
        "record_id",
        "timestamp",
        "event_time",
        "data",
        "metadata",
        "governorate",
        "latitude",
        "longitude",
    }
    missing = sorted(required - set(unified.names))
    if missing:
        raise ValueError(f"OpenAQ Silver schema is missing required fields: {missing}")

    table = ds.dataset(
        [str(path) for path in files],
        format="parquet",
        schema=unified,
    ).to_table()
    rows = []
    for row in table.to_pylist():
        data = _map_value(row.get("data"))
        metadata = _map_value(row.get("metadata"))
        event_time = row.get("event_time")
        record_id = row.get("record_id")
        if not record_id or event_time is None:
            raise ValueError("OpenAQ Silver row has null record_id or event_time.")

        raw_value = data.get("value")
        try:
            numeric_value = None if raw_value is None else float(raw_value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Non-numeric OpenAQ value for record_id={record_id}"
            ) from exc

        provider = _json_payload(
            metadata.get("location_provider_json"), dict, "location_provider_json"
        )
        owner = _json_payload(
            metadata.get("location_owner_json"), dict, "location_owner_json"
        )
        licenses = _json_payload(
            metadata.get("location_licenses_json"), list, "location_licenses_json"
        )
        first_license = licenses[0] if licenses else None
        if first_license is not None and not isinstance(first_license, dict):
            raise ValueError("Each entry in location_licenses_json must be an object.")
        attribution = first_license.get("attribution") if first_license else None
        if isinstance(attribution, dict):
            attribution_name = attribution.get("name")
        else:
            attribution_name = attribution

        # Prefer the current normalized OpenAQ field names; retain fallbacks
        # for older/alternate Silver schemas that flattened these attributes.
        provider_name = (provider or {}).get("name") or metadata.get("provider_name")
        owner_name = (owner or {}).get("name") or metadata.get("owner_name")
        source_timezone = metadata.get("location_timezone") or metadata.get("timezone")
        monitor_value = (
            metadata.get("location_is_monitor")
            if metadata.get("location_is_monitor") is not None
            else metadata.get("is_monitor")
        )
        mobile_value = (
            metadata.get("location_is_mobile")
            if metadata.get("location_is_mobile") is not None
            else metadata.get("is_mobile")
        )

        rows.append(
            {
                "record_id": str(record_id),
                "source_code": "openaq",
                "source_location_id": _string(metadata.get("location_id")),
                "source_location_name": _string(metadata.get("location_name")),
                "source_locality": _string(metadata.get("locality")),
                "source_sensor_id": _string(metadata.get("sensor_id")),
                "source_sensor_name": _string(metadata.get("sensor_name")),
                "source_sensor_parameter_name": _string(
                    metadata.get("sensor_parameter_display_name")
                ),
                "source_sensor_parameter_unit": _string(
                    metadata.get("sensor_parameter_units")
                ),
                "source_metric": _string(data.get("pollutant")),
                "source_value": numeric_value,
                "source_unit": _string(data.get("unit")),
                "event_time_utc": _utc(event_time),
                "source_timestamp": _string(row.get("timestamp")),
                "source_governorate_label": _string(row.get("governorate")),
                "latitude": row.get("latitude"),
                "longitude": row.get("longitude"),
                "provider_name": _string(provider_name),
                "owner_name": _string(owner_name),
                "source_timezone": _string(source_timezone),
                "is_monitor": _boolean(monitor_value),
                "is_mobile": _boolean(mobile_value),
                "license_name": _string(first_license.get("name"))
                if first_license
                else _string(metadata.get("license_name")),
                "license_attribution": _string(attribution_name)
                if attribution_name is not None
                else _string(metadata.get("license_attribution")),
                "provider_metadata_json": _json_text(provider),
                "owner_metadata_json": _json_text(owner),
                "license_metadata_json": _json_text(licenses),
                "ingestion_date": row.get("ingestion_date"),
                "batch_id": _string(row.get("batch_id")),
            }
        )

    record_ids = [row["record_id"] for row in rows]
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Duplicate OpenAQ record_id found across input files.")
    return pa.Table.from_pylist(rows, schema=CANONICAL_SCHEMA)


def _string(value: object) -> str | None:
    return None if value is None else str(value)


def _boolean(value: object) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1"}:
            return True
        if normalized in {"false", "0"}:
            return False
    raise ValueError(f"Invalid boolean metadata value: {value!r}")
