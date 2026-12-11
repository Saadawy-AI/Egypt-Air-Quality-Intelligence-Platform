from pathlib import Path

test_path = Path("testing/unit/ml/test_openaq_reference_view.py")
source = test_path.read_text(encoding="utf-8")
source = source.replace(
    "def build(rows, historical=None):\n"
    "    bronze = pd.DataFrame(rows)\n"
    "    station = pd.DataFrame(historical or [], columns=[\n"
    '        "station_id", "location_id", "pollutant_code",\n'
    '        "valid_time_utc", "value_standardized", "unit",\n'
    "    ])\n"
    "    return build_openaq_reference_view(bronze, station)",
    "def build(rows, historical=None, spatial=None):\n"
    "    bronze = pd.DataFrame(rows)\n"
    "    station = pd.DataFrame(historical or [], columns=[\n"
    '        "station_id", "location_id", "pollutant_code",\n'
    '        "valid_time_utc", "value_standardized", "unit",\n'
    "    ])\n"
    "    spatial_frame = pd.DataFrame(spatial) if spatial is not None else None\n"
    "    return build_openaq_reference_view(bronze, station, spatial_frame)",
)
source += """


def capmas_spatial_row(**overrides):
    row = {
        "station_id": "17538372",
        "location_id": "6528506",
        "original_axis_match_status": "UNIQUE_POINT_IN_POLYGON_MATCH",
        "original_axis_name_agreement": True,
        "axis_order_diagnostic": "ORIGINAL_AXIS_ORDER_MATCHES_METADATA_WITH_METADATA_GAPS",
        "invalid_geometry_bbox_overlap": False,
        "original_axis_capmas_governorates": "Cairo",
        "spatial_decision": "REFERENCE_SPATIAL_MATCH_ONLY_REQUIRES_STATION_QA",
    }
    row.update(overrides)
    return row


def test_verified_capmas_polygon_match_resolves_missing_textual_governorate_flag():
    view, summary = build(
        [bronze_row(location_coordinate_qa_status="MISSING_OR_UNKNOWN_GOVERNORATE_LABEL")],
        spatial=[capmas_spatial_row()],
    )

    item = view.iloc[0]
    assert item["capmas_spatial_evidence_available"]
    assert item["capmas_original_axis_match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
    assert item["capmas_original_axis_governorates"] == "Cairo"
    assert item["decision"] == "REFERENCE_ONLY_SENSOR_QA_AND_LABEL_APPROVAL_PENDING"
    assert not item["candidate_label_eligible"]
    assert summary["event_groups_with_verified_original_axis_capmas_match"] == 1


def test_capmas_invalid_reference_geometry_overlap_remains_spatially_blocked():
    view, _ = build(
        [bronze_row()],
        spatial=[capmas_spatial_row(
            original_axis_match_status="BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP",
            original_axis_name_agreement=False,
            axis_order_diagnostic="POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP_WITH_METADATA_GAPS",
            invalid_geometry_bbox_overlap=True,
            original_axis_capmas_governorates="",
            spatial_decision="QUARANTINE_COORDINATE_ASSIGNMENT_PENDING_SOURCE_VERIFICATION",
        )],
    )

    item = view.iloc[0]
    assert item["coordinate_axis_swap_suspected"]
    assert item["decision"] == "HOLD_COORDINATE_AXIS_REVIEW"
"""
test_path.write_text(source, encoding="utf-8")
print("Updated reference-view tests for CAPMAS exact spatial evidence.")
