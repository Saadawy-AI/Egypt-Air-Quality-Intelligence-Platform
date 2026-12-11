"""Extract conservative OpenAQ station-response vintage evidence."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _utc(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return (
        parsed.astimezone(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _valid_response_descriptor(item: Any) -> bool:
    if not isinstance(item, Mapping):
        return False
    digest = item.get("response_body_sha256")
    status = item.get("http_status")
    return bool(
        item.get("binding_status") == "bound_to_exact_http_response"
        and isinstance(digest, str)
        and _SHA256.fullmatch(digest)
        and _utc(item.get("response_received_at_utc"))
        and isinstance(status, int)
        and not isinstance(status, bool)
        and 200 <= status < 300
    )


def extract_openaq_response_vintage(
    metadata: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Read response-bound retrieval evidence; never infer provider availability."""
    source_metadata = metadata if isinstance(metadata, Mapping) else {}
    raw_lineage = source_metadata.get("source_response_lineage_json")
    try:
        lineage = json.loads(raw_lineage) if isinstance(raw_lineage, str) else {}
    except (TypeError, json.JSONDecodeError):
        lineage = {}
    if not isinstance(lineage, Mapping):
        lineage = {}

    measurement = lineage.get("measurement_response")
    if not isinstance(measurement, Mapping):
        measurement = {}
    headers = measurement.get("response_headers_allowlisted")
    if not isinstance(headers, Mapping):
        headers = {}

    digest = measurement.get("response_body_sha256")
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        digest = None
    received_at = _utc(measurement.get("response_received_at_utc"))
    measurement_valid = _valid_response_descriptor(measurement)
    binding = "bound_to_exact_http_response" if measurement_valid else "not_available"

    raw_bytes = measurement.get("response_body_bytes")
    if isinstance(raw_bytes, bool) or not isinstance(raw_bytes, int) or raw_bytes < 0:
        raw_bytes = None
    status = measurement.get("http_status")
    if isinstance(status, bool) or not isinstance(status, int):
        status = None

    sensor_responses = lineage.get("sensor_metadata_responses")
    if not isinstance(sensor_responses, list):
        sensor_responses = []
    sensor_hashes = [
        item["response_body_sha256"]
        for item in sensor_responses
        if _valid_response_descriptor(item)
    ]

    location_responses = lineage.get("location_metadata_responses")
    if not isinstance(location_responses, list):
        location_responses = []
    location_hashes = [
        item["response_body_sha256"]
        for item in location_responses
        if _valid_response_descriptor(item)
    ]

    sensors_complete = bool(sensor_responses) and len(sensor_hashes) == len(
        sensor_responses
    )
    locations_complete = bool(location_responses) and len(location_hashes) == len(
        location_responses
    )
    lineage_complete = bool(
        measurement_valid and sensors_complete and locations_complete
    )

    return {
        "retrieved_at_utc": received_at if measurement_valid else None,
        "available_at_utc": None,
        "availability_verified": False,
        "provider_availability_status": "unverified_provider_publication_time",
        "provider_metadata_binding_status": "not_applicable_station_observation",
        "http_response_binding_status": binding,
        "http_status": status,
        "response_received_at_utc": received_at if measurement_valid else None,
        "response_date_header": headers.get("date"),
        "response_etag": headers.get("etag"),
        "raw_sha256": digest if measurement_valid else None,
        "raw_response_bytes": raw_bytes if measurement_valid else None,
        "sensor_metadata_response_count": len(sensor_responses),
        "sensor_metadata_response_sha256": sensor_hashes,
        "location_metadata_response_count": len(location_responses),
        "location_metadata_response_sha256": location_hashes,
        "lineage_complete": lineage_complete,
    }
