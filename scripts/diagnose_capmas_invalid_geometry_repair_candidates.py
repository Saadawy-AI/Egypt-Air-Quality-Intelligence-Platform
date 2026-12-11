"""Diagnostic-only review of invalid CAPMAS polygons using Shapely make_valid.

Repaired geometries are ephemeral comparison artifacts only. No authoritative
geometry file, panel, governorate assignment or source coordinate is changed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow.parquet as pq
from shapely.geometry import Point, shape
from shapely.validation import explain_validity, make_valid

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
CAPMAS = ROOT / "data/processed/ml_multisource_v8/capmas_governorate_dimension.parquet"
PANEL = ROOT / "data/processed/ml_multisource_v8/openaq_station_pm25.parquet"
OUT = (
    ROOT
    / "data/processed/ml_multisource_v8/openaq_spatial_qa/capmas_invalid_geometry_diagnostic.json"
)


def polygon_parts(geometry) -> int:
    if geometry.geom_type == "Polygon":
        return 1
    if geometry.geom_type == "MultiPolygon":
        return len(geometry.geoms)
    if geometry.geom_type == "GeometryCollection":
        return sum(polygon_parts(item) for item in geometry.geoms)
    return 0


def main() -> None:
    reference = pq.read_table(CAPMAS).to_pandas()
    station = pq.read_table(
        PANEL,
        columns=["location_id", "station_id", "latitude", "longitude", "governorate"],
    ).to_pandas()
    invalid = []
    comparison_geometries = []
    for row in reference.to_dict(orient="records"):
        raw_geometry = json.loads(row["geometry"])
        original = shape(raw_geometry)
        if not original.is_valid:
            repaired = make_valid(original)
            invalid.append(
                {
                    "governorate_code": str(row["governorate_code"]),
                    "governorate_name": str(row["governorate_name"]).strip(),
                    "original_geometry_type": original.geom_type,
                    "original_validity": explain_validity(original),
                    "original_bbox": list(original.bounds),
                    "diagnostic_repaired_geometry_type": repaired.geom_type,
                    "diagnostic_repaired_valid": bool(repaired.is_valid),
                    "diagnostic_repaired_polygon_parts": polygon_parts(repaired),
                    "diagnostic_repaired_area": float(repaired.area),
                    "original_coordinate_point_covered": None,
                    "axis_reversed_point_covered": None,
                }
            )
            comparison_geometries.append(
                (str(row["governorate_name"]).strip(), repaired)
            )
        else:
            comparison_geometries.append(
                (str(row["governorate_name"]).strip(), original)
            )

    groups = station.groupby(
        ["location_id", "station_id", "latitude", "longitude"], dropna=False
    )
    point_results = []
    for key, group in groups:
        location_id, sensor_id, latitude, longitude = key
        original_point = Point(float(longitude), float(latitude))
        swapped_point = Point(float(latitude), float(longitude))
        original_matches = [
            name
            for name, geometry in comparison_geometries
            if geometry.is_valid and geometry.covers(original_point)
        ]
        swapped_matches = [
            name
            for name, geometry in comparison_geometries
            if geometry.is_valid and geometry.covers(swapped_point)
        ]
        point_results.append(
            {
                "location_id": str(location_id),
                "sensor_id": str(sensor_id),
                "source_rows": len(group),
                "reported_longitude": float(longitude),
                "reported_latitude": float(latitude),
                "diagnostic_only_original_order_matches": original_matches,
                "diagnostic_only_reversed_order_matches": swapped_matches,
            }
        )

    for item in invalid:
        name = item["governorate_name"]
        geometry = dict((n, g) for n, g in comparison_geometries)[name]
        suspicious = next(
            (
                p
                for p in point_results
                if p["location_id"] == "352828" and p["sensor_id"] == "2003558"
            ),
            None,
        )
        if suspicious:
            original_point = Point(
                suspicious["reported_longitude"], suspicious["reported_latitude"]
            )
            swapped_point = Point(
                suspicious["reported_latitude"], suspicious["reported_longitude"]
            )
            item["original_coordinate_point_covered"] = bool(
                geometry.covers(original_point)
            )
            item["axis_reversed_point_covered"] = bool(geometry.covers(swapped_point))

    result = {
        "status": "DIAGNOSTIC_ONLY_NOT_AUTHORITATIVE_GEOMETRY_REPAIR",
        "method": "Shapely make_valid applied in memory for comparison only",
        "invalid_capmas_geometries": invalid,
        "station_coordinate_comparison": point_results,
        "source_panel_sha256": __import__("hashlib")
        .sha256(PANEL.read_bytes())
        .hexdigest(),
        "capmas_panel_sha256": __import__("hashlib")
        .sha256(CAPMAS.read_bytes())
        .hexdigest(),
        "authoritative_geometry_modified": False,
        "station_coordinates_modified": False,
        "governorate_assignments_modified": False,
        "labels_promoted": 0,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
