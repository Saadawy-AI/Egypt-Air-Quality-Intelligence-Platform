"""Conservative OpenAQ station coordinate sanity checks.

This helper compares provider coordinates with the declared governorate centroid
and the reversed-axis diagnostic. It never rewrites coordinates or assigns a
governorate. Centroid distance is an anomaly screen, not a point-in-polygon test.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from ingestion.config.governorates import GOVERNORATES

MAX_GOVERNORATE_CENTROID_DISTANCE_KM = 80.0
_EARTH_RADIUS_KM = 6371.0


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _distance_km(
    latitude: float,
    longitude: float,
    target_latitude: float,
    target_longitude: float,
) -> float:
    lat1 = math.radians(latitude)
    lat2 = math.radians(target_latitude)
    delta_lat = lat2 - lat1
    delta_lon = math.radians(target_longitude - longitude)
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return _EARTH_RADIUS_KM * 2 * math.asin(math.sqrt(min(1.0, haversine)))


def _nearest_governorate(latitude: float, longitude: float) -> tuple[str, float]:
    distances = [
        (
            name,
            _distance_km(
                latitude,
                longitude,
                float(details["latitude"]),
                float(details["longitude"]),
            ),
        )
        for name, details in GOVERNORATES.items()
    ]
    return min(distances, key=lambda item: item[1])


def assess_openaq_location_coordinates(
    location: Mapping[str, Any] | None,
    governorate_label: str | None,
    *,
    max_centroid_distance_km: float = MAX_GOVERNORATE_CENTROID_DISTANCE_KM,
) -> dict[str, Any]:
    """Return a non-mutating coordinate anomaly assessment for one OpenAQ location."""
    source_location = location if isinstance(location, Mapping) else {}
    coordinates = source_location.get("coordinates")
    coordinates = coordinates if isinstance(coordinates, Mapping) else {}

    latitude = _number(coordinates.get("latitude"))
    longitude = _number(coordinates.get("longitude"))
    label = governorate_label.strip() if isinstance(governorate_label, str) else ""

    result: dict[str, Any] = {
        "status": None,
        "coordinate_order": "OpenAQ latitude/longitude fields; no axis correction applied",
        "reported_latitude": latitude,
        "reported_longitude": longitude,
        "governorate_label": label or None,
        "declared_governorate_centroid_distance_km": None,
        "reversed_axis_declared_centroid_distance_km": None,
        "nearest_governorate_original_axis": None,
        "nearest_governorate_original_axis_distance_km": None,
        "nearest_governorate_reversed_axis": None,
        "nearest_governorate_reversed_axis_distance_km": None,
        "max_centroid_distance_km": float(max_centroid_distance_km),
        "is_coordinate_assignment_authorized": False,
        "is_coordinate_axis_correction_authorized": False,
        "assessment_method": "governorate_centroid_distance_anomaly_screen_only",
    }

    if latitude is None or longitude is None:
        result["status"] = "MISSING_OR_NON_NUMERIC_COORDINATES"
        return result
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        result["status"] = "COORDINATES_OUT_OF_GLOBAL_RANGE"
        return result
    if not label or label not in GOVERNORATES:
        result["status"] = "MISSING_OR_UNKNOWN_GOVERNORATE_LABEL"
        return result
    if (
        isinstance(max_centroid_distance_km, bool)
        or not isinstance(max_centroid_distance_km, (int, float))
        or not math.isfinite(float(max_centroid_distance_km))
        or max_centroid_distance_km <= 0
    ):
        raise ValueError("max_centroid_distance_km must be a positive finite number")

    label_details = GOVERNORATES[label]
    label_latitude = float(label_details["latitude"])
    label_longitude = float(label_details["longitude"])
    original_distance = _distance_km(
        latitude, longitude, label_latitude, label_longitude
    )
    reversed_distance = _distance_km(
        longitude, latitude, label_latitude, label_longitude
    )
    original_nearest, original_nearest_distance = _nearest_governorate(
        latitude, longitude
    )
    reversed_nearest, reversed_nearest_distance = _nearest_governorate(
        longitude, latitude
    )
    limit = float(max_centroid_distance_km)

    result.update(
        {
            "declared_governorate_centroid_distance_km": round(original_distance, 3),
            "reversed_axis_declared_centroid_distance_km": round(reversed_distance, 3),
            "nearest_governorate_original_axis": original_nearest,
            "nearest_governorate_original_axis_distance_km": round(
                original_nearest_distance, 3
            ),
            "nearest_governorate_reversed_axis": reversed_nearest,
            "nearest_governorate_reversed_axis_distance_km": round(
                reversed_nearest_distance, 3
            ),
        }
    )

    if original_distance <= limit:
        result["status"] = "DECLARED_GOVERNORATE_CENTROID_COMPATIBLE"
    elif reversed_distance <= limit and reversed_nearest == label:
        result["status"] = "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
    elif reversed_distance <= limit:
        result["status"] = "REVERSED_AXIS_NEAR_CENTROID_BUT_LABEL_CONFLICT"
    else:
        result["status"] = "DECLARED_GOVERNORATE_COORDINATE_MISMATCH"

    # This assessment is deliberately diagnostic only. Even a compatible
    # centroid distance does not prove polygon membership or sensor quality.
    return result
