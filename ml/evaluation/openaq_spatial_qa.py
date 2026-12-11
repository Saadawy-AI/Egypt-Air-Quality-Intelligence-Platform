"""Strict point-in-polygon checks for OpenAQ station coordinates against CAPMAS 2017 geometry."""

from __future__ import annotations

import json
import math
import unicodedata
from collections.abc import Iterable, Mapping
from typing import Any

from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry


def normalize_governorate_name(value: Any) -> str:
    """Normalize Unicode, case and spacing only; do not translate or fuzzy-match."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).strip().casefold()
    return " ".join(text.split())


def parse_capmas_geometry(raw: Any) -> BaseGeometry:
    """Parse GeoJSON and reject invalid polygons without automatically repairing them."""
    if isinstance(raw, str):
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ValueError("CAPMAS geometry is not valid JSON") from error
    elif isinstance(raw, Mapping):
        payload = dict(raw)
    else:
        raise ValueError("CAPMAS geometry must be a GeoJSON object or JSON string")

    try:
        geometry = shape(payload)
    except Exception as error:
        raise ValueError(
            f"CAPMAS GeoJSON geometry could not be parsed: {error}"
        ) from error
    if geometry.is_empty:
        raise ValueError("CAPMAS geometry is empty")
    if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError(f"Unsupported CAPMAS geometry type: {geometry.geom_type}")
    return geometry


def point_in_capmas_governorates(
    longitude: Any,
    latitude: Any,
    governorates: Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return exact polygon matches using (longitude, latitude) and boundary-inclusive covers.

    Invalid source polygons are never repaired. They block a point only if the
    invalid geometry's bounding box overlaps that point, because exact membership
    cannot safely be certified for that reference geometry.
    """
    try:
        lon = float(longitude)
        lat = float(latitude)
    except (TypeError, ValueError) as error:
        raise ValueError("longitude and latitude must be numeric") from error
    if not math.isfinite(lon) or not math.isfinite(lat):
        raise ValueError("longitude and latitude must be finite")
    if not -180 <= lon <= 180:
        raise ValueError("longitude is outside [-180, 180]")
    if not -90 <= lat <= 90:
        raise ValueError("latitude is outside [-90, 90]")

    point = Point(lon, lat)
    matches: list[dict[str, str]] = []
    invalid_reference_geometries: list[dict[str, str]] = []
    invalid_reference_geometry_count = 0

    for row in governorates:
        name = str(row.get("governorate_name") or "").strip()
        code = str(row.get("governorate_code") or "").strip()
        try:
            polygon = parse_capmas_geometry(row.get("geometry"))
        except ValueError as error:
            invalid_reference_geometry_count += 1
            invalid_reference_geometries.append(
                {
                    "governorate_code": code,
                    "governorate_name": name,
                    "error": str(error),
                    "blocks_point": True,
                }
            )
            continue

        if not polygon.is_valid:
            invalid_reference_geometry_count += 1
            min_x, min_y, max_x, max_y = polygon.bounds
            bbox_overlaps_point = min_x <= lon <= max_x and min_y <= lat <= max_y
            if bbox_overlaps_point:
                invalid_reference_geometries.append(
                    {
                        "governorate_code": code,
                        "governorate_name": name,
                        "error": "invalid geometry bounding box overlaps point; exact membership cannot be certified",
                        "blocks_point": True,
                    }
                )
            continue

        if polygon.covers(point):
            matches.append(
                {
                    "governorate_code": code,
                    "governorate_name": name,
                }
            )

    if invalid_reference_geometries:
        status = "BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP"
    elif len(matches) == 1:
        status = "UNIQUE_POINT_IN_POLYGON_MATCH"
    elif len(matches) == 0:
        status = "NO_POLYGON_MATCH"
    else:
        status = "MULTIPLE_POLYGON_MATCHES"

    return {
        "longitude": lon,
        "latitude": lat,
        "match_status": status,
        "match_count": len(matches),
        "matches": matches,
        "invalid_reference_geometry_count": invalid_reference_geometry_count,
        "invalid_reference_geometries": invalid_reference_geometries,
        "invalid_reference_geometry_bbox_overlap_count": len(
            invalid_reference_geometries
        ),
        "spatial_predicate": "covers",
        "coordinate_order": "longitude_latitude",
    }
