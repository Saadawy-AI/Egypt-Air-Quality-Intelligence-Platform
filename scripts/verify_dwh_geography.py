"""Offline point-in-polygon and governorate code checks for the DWH reference data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

import sys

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
BOUNDARY_PATH = ROOT / "data/reference/geography/capmas_governorates_2017.geojson"
CROSSWALK_PATH = (
    ROOT / "docs/architecture/dwh/contracts/governorate_crosswalk_v0.1.yaml"
)
OPENAQ_SNAPSHOT_PATH = (
    ROOT
    / "docs/architecture/dwh/reference/openaq_location_sensor_snapshot_2026-12-06.json"
)

EXPECTED_LOCATION_GOVERNORATES = {
    352828: "Alexandria",
    1621200: "Cairo",
    6528506: "Cairo",
}


def point_on_segment(
    point: tuple[float, float],
    start: list[float],
    end: list[float],
    epsilon: float = 1e-10,
) -> bool:
    x, y = point
    x1, y1 = start[0], start[1]
    x2, y2 = end[0], end[1]
    cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
    if abs(cross) > epsilon:
        return False
    return (
        min(x1, x2) - epsilon <= x <= max(x1, x2) + epsilon
        and min(y1, y2) - epsilon <= y <= max(y1, y2) + epsilon
    )


def point_in_ring(point: tuple[float, float], ring: list[list[float]]) -> bool:
    x, y = point
    inside = False
    for index in range(len(ring) - 1):
        start = ring[index]
        end = ring[index + 1]
        if point_on_segment(point, start, end):
            return True
        x1, y1 = start[0], start[1]
        x2, y2 = end[0], end[1]
        if (y1 > y) != (y2 > y):
            crossing_x = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < crossing_x:
                inside = not inside
    return inside


def point_in_polygon(
    point: tuple[float, float], rings: list[list[list[float]]]
) -> bool:
    if not rings or not point_in_ring(point, rings[0]):
        return False
    return not any(point_in_ring(point, hole) for hole in rings[1:])


def point_in_geometry(point: tuple[float, float], geometry: dict[str, Any]) -> bool:
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates", [])
    if geometry_type == "Polygon":
        return point_in_polygon(point, coordinates)
    if geometry_type == "MultiPolygon":
        return any(point_in_polygon(point, polygon) for polygon in coordinates)
    raise ValueError(f"Unsupported GeoJSON geometry type: {geometry_type}")


def main() -> int:
    boundary = json.loads(BOUNDARY_PATH.read_text(encoding="utf-8"))
    crosswalk_doc = yaml.safe_load(CROSSWALK_PATH.read_text(encoding="utf-8"))
    crosswalk = crosswalk_doc["contract"]
    snapshot = json.loads(OPENAQ_SNAPSHOT_PATH.read_text(encoding="utf-8"))

    features = boundary.get("features", [])
    if len(features) != 27:
        raise ValueError(f"Expected 27 governorate polygons, found {len(features)}")

    feature_codes = {}
    for feature in features:
        props = feature["properties"]
        code = str(props.get("كود_المحافظه") or props.get("Gov_Code")).strip().zfill(2)
        name = str(props.get("Gov_name") or "").strip()
        feature_codes[code] = name

    crosswalk_codes = {
        str(item["capmas_2017_code"]).zfill(2): item["name_en"]
        for item in crosswalk["governorates"]
    }
    if len(crosswalk_codes) != 27:
        raise ValueError("Crosswalk does not contain 27 unique seed candidate codes")
    if set(crosswalk_codes) != set(feature_codes):
        raise ValueError(
            "Crosswalk codes do not match the CAPMAS 2017 polygon code set"
        )

    # The CAPMAS crosswalk is the canonical reference; no PostgreSQL DWH seed is used.

    boundary_aliases = crosswalk.get("boundary_name_aliases", {})
    by_id = {item["id"]: item for item in crosswalk["governorates"]}
    for code, name in feature_codes.items():
        if name in boundary_aliases:
            matched_item = by_id[boundary_aliases[name]]
        else:
            matched_item = next(
                (
                    item
                    for item in crosswalk["governorates"]
                    if item["name_en"].casefold() == name.casefold()
                ),
                None,
            )
        if (
            matched_item is None
            or str(matched_item["capmas_2017_code"]).zfill(2) != code
        ):
            raise ValueError(
                f"Boundary name/code does not match crosswalk: {name!r}/{code}"
            )

    locations = snapshot["locations"]
    if {int(item["location_id"]) for item in locations} != set(
        EXPECTED_LOCATION_GOVERNORATES
    ):
        raise ValueError(
            "OpenAQ snapshot location IDs differ from the audited location set"
        )

    for location in locations:
        coordinates = location["coordinates"]
        point = (float(coordinates["longitude"]), float(coordinates["latitude"]))
        matches = []
        for feature in features:
            if point_in_geometry(point, feature["geometry"]):
                props = feature["properties"]
                matches.append(
                    (
                        str(props.get("Gov_name", "")).strip(),
                        str(props.get("كود_المحافظه") or props.get("Gov_Code"))
                        .strip()
                        .zfill(2),
                    )
                )
        location_id = int(location["location_id"])
        expected = EXPECTED_LOCATION_GOVERNORATES[location_id]
        if len(matches) != 1:
            raise ValueError(
                f"Location {location_id} matched {len(matches)} governorate polygons: {matches}"
            )
        actual_name, actual_code = matches[0]
        if actual_name != expected:
            raise ValueError(
                f"Location {location_id} expected {expected}, found {actual_name} ({actual_code})"
            )
        print(
            f"PASS location_id={location_id} polygon_governorate={actual_name} "
            f"CAPMAS_ADMIN1_2017_code={actual_code}"
        )

    print("PASS 27/27 CAPMAS 2017 codes/names match the canonical crosswalk")
    print(
        "PASS all three current OpenAQ locations resolve to exactly one governorate polygon"
    )
    print("GEOGRAPHY_REFERENCE_VALID=YES")
    print(
        "Boundary vintage is 2017; confirm a current official release before production cutover."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
