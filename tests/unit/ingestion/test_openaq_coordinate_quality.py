import pytest

from ingestion.utils.openaq_coordinate_quality import (
    assess_openaq_location_coordinates,
)


def _location(latitude, longitude):
    return {
        "id": 352828,
        "coordinates": {"latitude": latitude, "longitude": longitude},
    }


def test_cairo_coordinates_are_compatible_with_declared_label():
    result = assess_openaq_location_coordinates(_location(30.04147, 31.23289), "Cairo")
    assert result["status"] == "DECLARED_GOVERNORATE_CENTROID_COMPATIBLE"
    assert result["declared_governorate_centroid_distance_km"] < 2
    assert result["is_coordinate_assignment_authorized"] is False
    assert result["is_coordinate_axis_correction_authorized"] is False


def test_suspect_sensor_coordinate_is_flagged_as_potential_axis_swap():
    result = assess_openaq_location_coordinates(_location(31.23378, 30.04102), "Cairo")
    assert result["status"] == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
    assert result["declared_governorate_centroid_distance_km"] > 80
    assert result["reversed_axis_declared_centroid_distance_km"] < 2
    assert result["nearest_governorate_reversed_axis"] == "Cairo"
    assert result["reported_latitude"] == 31.23378
    assert result["reported_longitude"] == 30.04102
    assert result["is_coordinate_axis_correction_authorized"] is False


def test_missing_or_non_numeric_coordinates_fail_closed():
    for location in (
        {},
        {"coordinates": {"latitude": "bad", "longitude": 31.2}},
        {"coordinates": {"latitude": None, "longitude": 31.2}},
    ):
        result = assess_openaq_location_coordinates(location, "Cairo")
        assert result["status"] == "MISSING_OR_NON_NUMERIC_COORDINATES"


def test_out_of_range_coordinates_are_rejected():
    result = assess_openaq_location_coordinates(_location(91, 31.2), "Cairo")
    assert result["status"] == "COORDINATES_OUT_OF_GLOBAL_RANGE"


def test_unknown_label_is_not_guessed():
    result = assess_openaq_location_coordinates(
        _location(30.04, 31.23), "Greater Cairo"
    )
    assert result["status"] == "MISSING_OR_UNKNOWN_GOVERNORATE_LABEL"


def test_invalid_centroid_threshold_is_rejected():
    with pytest.raises(ValueError):
        assess_openaq_location_coordinates(
            _location(30.04, 31.23),
            "Cairo",
            max_centroid_distance_km=0,
        )
