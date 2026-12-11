import json

import pytest

from ml.evaluation.openaq_spatial_qa import (
    normalize_governorate_name,
    parse_capmas_geometry,
    point_in_capmas_governorates,
)


def _square(name="Cairo", code="01", west=31.0, south=29.0):
    return {
        "governorate_name": name,
        "governorate_code": code,
        "geometry": json.dumps(
            {
                "type": "Polygon",
                "coordinates": [
                    [
                        [west, south],
                        [west + 1, south],
                        [west + 1, south + 1],
                        [west, south + 1],
                        [west, south],
                    ]
                ],
            }
        ),
    }


def _invalid_square():
    return {
        "governorate_name": "Bad",
        "governorate_code": "00",
        "geometry": json.dumps(
            {
                "type": "Polygon",
                "coordinates": [
                    [
                        [0, 0],
                        [1, 1],
                        [1, 0],
                        [0, 1],
                        [0, 0],
                    ]
                ],
            }
        ),
    }


def test_point_is_matched_using_longitude_latitude_order():
    result = point_in_capmas_governorates(31.5, 30.0, [_square()])
    assert result["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
    assert result["matches"] == [
        {"governorate_code": "01", "governorate_name": "Cairo"}
    ]


def test_polygon_boundary_is_included_by_covers():
    result = point_in_capmas_governorates(31.0, 30.0, [_square()])
    assert result["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
    assert result["match_count"] == 1


def test_outside_point_is_not_assigned_by_nearest_centroid():
    result = point_in_capmas_governorates(33.0, 30.0, [_square()])
    assert result["match_status"] == "NO_POLYGON_MATCH"
    assert result["matches"] == []


def test_overlapping_governorate_polygons_are_not_arbitrarily_resolved():
    result = point_in_capmas_governorates(
        31.5, 30.0, [_square("Cairo", "01"), _square("Giza", "02")]
    )
    assert result["match_status"] == "MULTIPLE_POLYGON_MATCHES"
    assert result["match_count"] == 2


def test_invalid_geometry_blocks_point_inside_its_bounding_box():
    result = point_in_capmas_governorates(0.5, 0.5, [_invalid_square()])
    assert result["match_status"] == "BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP"
    assert result["invalid_reference_geometry_count"] == 1
    assert result["invalid_reference_geometry_bbox_overlap_count"] == 1


def test_invalid_geometry_far_from_point_does_not_block_valid_match():
    result = point_in_capmas_governorates(31.5, 30.0, [_square(), _invalid_square()])
    assert result["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
    assert result["invalid_reference_geometry_count"] == 1
    assert result["invalid_reference_geometry_bbox_overlap_count"] == 0


def test_potential_lat_lon_axis_swap_is_detectable_without_changing_source_values():
    cairo = _square("Cairo", "01", west=31.0, south=30.0)
    original = point_in_capmas_governorates(30.04102, 31.23378, [cairo])
    swapped = point_in_capmas_governorates(31.23378, 30.04102, [cairo])

    assert original["match_status"] == "NO_POLYGON_MATCH"
    assert swapped["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
    assert swapped["matches"][0]["governorate_name"] == "Cairo"


def test_invalid_coordinate_is_rejected():
    with pytest.raises(ValueError):
        point_in_capmas_governorates(float("nan"), 30.0, [_square()])


def test_name_normalization_does_not_change_semantics():
    assert normalize_governorate_name("  CAIRO  ") == "cairo"


def test_non_polygon_geometry_is_rejected():
    with pytest.raises(ValueError):
        parse_capmas_geometry({"type": "Point", "coordinates": [31, 30]})
