"""Contract-only OpenAQ metadata snapshot builder.

This module creates deterministic, source-scoped metadata snapshot records.
It does not publish to Kafka, write to a lake, or mutate a database.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping


SNAPSHOT_SCHEMA_VERSION = "1.0"


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _utc_instant(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("observed_at_utc must be a non-empty ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("observed_at_utc must be a valid ISO-8601 instant") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("observed_at_utc must include an explicit zero UTC offset")
    return (
        parsed.astimezone(timezone.utc)
        .isoformat(timespec="auto")
        .replace("+00:00", "Z")
    )


def _snapshot(
    *,
    entity_type: str,
    entity_natural_key: str,
    attributes: Mapping[str, Any],
    observed_at_utc: str,
) -> dict[str, Any]:
    canonical_attributes = json.loads(_canonical_json(dict(attributes)))
    fingerprint_input = {
        "source_code": "openaq",
        "entity_type": entity_type,
        "entity_natural_key": entity_natural_key,
        "attributes": canonical_attributes,
    }
    fingerprint = hashlib.sha256(
        _canonical_json(fingerprint_input).encode("utf-8")
    ).hexdigest()
    return {
        "snapshot_schema_version": SNAPSHOT_SCHEMA_VERSION,
        "source_code": "openaq",
        "entity_type": entity_type,
        "entity_natural_key": entity_natural_key,
        "observed_at_utc": _utc_instant(observed_at_utc),
        # OpenAQ's current metadata response does not establish historical
        # effective-from/effective-to instants. Never substitute observed_at.
        "source_effective_from_utc": None,
        "source_effective_to_utc": None,
        "snapshot_id": f"opaq-meta-v1-{fingerprint[:24]}",
        "snapshot_sha256": fingerprint,
        "attributes": canonical_attributes,
    }


def build_openaq_metadata_snapshots(
    location: Mapping[str, Any],
    sensors: list[Mapping[str, Any]],
    *,
    observed_at_utc: str,
) -> list[dict[str, Any]]:
    """Build one location snapshot and one snapshot per location-scoped sensor."""
    if not isinstance(location, Mapping) or location.get("id") is None:
        raise ValueError("location must be a mapping with an id")
    if not isinstance(sensors, list):
        raise TypeError("sensors must be a list")

    location_id = str(location["id"])
    coordinates = location.get("coordinates") or {}
    location_attributes = {
        key: location.get(key)
        for key in (
            "name",
            "locality",
            "timezone",
            "isMonitor",
            "isMobile",
            "provider",
            "owner",
            "licenses",
            "country",
            "city",
            "isAnalysis",
        )
        if key in location
    }
    location_attributes["coordinates"] = coordinates
    snapshots = [
        _snapshot(
            entity_type="location",
            entity_natural_key=f"openaq:location:{location_id}",
            attributes=location_attributes,
            observed_at_utc=observed_at_utc,
        )
    ]

    for sensor in sensors:
        if not isinstance(sensor, Mapping) or sensor.get("id") is None:
            raise ValueError("each sensor must be a mapping with an id")
        sensor_id = str(sensor["id"])
        sensor_attributes = {
            key: sensor.get(key)
            for key in (
                "name",
                "parameter",
                "datetimeFirst",
                "datetimeLast",
                "coverage",
                "summary",
            )
            if key in sensor
        }
        snapshots.append(
            _snapshot(
                entity_type="sensor",
                entity_natural_key=(
                    f"openaq:location:{location_id}:sensor:{sensor_id}"
                ),
                attributes=sensor_attributes,
                observed_at_utc=observed_at_utc,
            )
        )
    return snapshots
