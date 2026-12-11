from __future__ import annotations

import json

import pandas as pd

from ml.evaluation.openaq_reference_view import build_openaq_reference_view


def bronze_row(**overrides):
    row = {
        "station_id": "17538372",
        "location_id": "6528506",
        "pollutant_code": "PM25",
        "valid_time_utc": "2026-12-10T13:00:00Z",
        "value_standardized": 39.1,
        "unit": "µg/m³",
        "source_record_id": "openaq-measurements:0:100",
        "kafka_partition": 0,
        "kafka_offset": 100,
        "raw_sha256": "a" * 64,
        "retrieved_at_utc": "2026-12-10T14:04:00Z",
        "lineage_complete": True,
        "availability_verified": False,
        "location_coordinate_qa_status": "CENTROID_COMPATIBLE",
        "location_coordinate_axis_swap_suspected": False,
    }
    row.update(overrides)
    return row


def station_row(**overrides):
    row = {
        "station_id": "17538372",
        "location_id": "6528506",
        "pollutant_code": "PM25",
        "valid_time_utc": "2026-12-10T13:00:00Z",
        "value_standardized": 39.1,
        "unit": "ug/m3",
    }
    row.update(overrides)
    return row


def build(rows, historical=None, spatial=None):
    bronze = pd.DataFrame(rows)
    station = pd.DataFrame(
        historical or [],
        columns=[
            "station_id",
            "location_id",
            "pollutant_code",
            "valid_time_utc",
            "value_standardized",
            "unit",
        ],
    )
    spatial_frame = pd.DataFrame(spatial) if spatial is not None else None
    return build_openaq_reference_view(bronze, station, spatial_frame)


def test_repeated_kafka_copies_group_without_losing_offsets_or_hashes():
    rows = [
        bronze_row(
            source_record_id="openaq-measurements:0:100",
            kafka_partition=0,
            kafka_offset=100,
            raw_sha256="a" * 64,
        ),
        bronze_row(
            source_record_id="openaq-measurements:2:100",
            kafka_partition=2,
            kafka_offset=100,
            raw_sha256="b" * 64,
        ),
    ]
    view, summary = build(rows, [station_row()], spatial=[capmas_spatial_row()])

    assert len(view) == 1
    item = view.iloc[0]
    assert item["bronze_variable_rows"] == 2
    assert item["distinct_value_unit_variants"] == 1
    assert item["distinct_kafka_partition_offset_positions"] == 2
    assert json.loads(item["kafka_partition_offsets_json"]) == [
        {"partition": 0, "offset": 100},
        {"partition": 2, "offset": 100},
    ]
    assert item["distinct_raw_response_hashes"] == 2
    assert item["has_exact_historical_variant_match"]
    assert item["decision"] == "REFERENCE_ONLY_SENSOR_QA_AND_LABEL_APPROVAL_PENDING"
    assert not item["candidate_label_eligible"]
    assert not item["operational_pit_eligible"]
    assert summary["bronze_duplicate_transport_copies_beyond_one_per_variant"] == 1
    assert summary["source_rows_deleted"] == 0


def test_distinct_values_at_same_station_time_are_quarantined():
    rows = [
        bronze_row(value_standardized=48.6, kafka_offset=1),
        bronze_row(value_standardized=50.3, kafka_offset=2),
    ]
    view, summary = build(rows)

    assert len(view) == 1
    assert view.iloc[0]["distinct_value_unit_variants"] == 2
    assert view.iloc[0]["has_bronze_internal_conflict"]
    assert view.iloc[0]["decision"] == "QUARANTINE_STATION_TIME_VALUE_CONFLICT"
    assert summary["event_groups_with_bronze_value_conflicts"] == 1
    assert summary["conflicts_resolved"] == 0


def test_historical_partial_value_set_conflict_is_preserved_and_quarantined():
    rows = [bronze_row(value_standardized=50.3)]
    historical = [
        station_row(value_standardized=48.6),
        station_row(value_standardized=50.3),
    ]
    view, summary = build(rows, historical)

    item = view.iloc[0]
    assert item["has_exact_historical_variant_match"]
    assert item["has_historical_only_variants"]
    assert item["has_partial_historical_value_set_conflict"]
    assert json.loads(item["historical_only_variants_json"]) == [
        {"value": 48.6, "unit": "ug/m3"}
    ]
    assert item["decision"] == "QUARANTINE_STATION_TIME_VALUE_CONFLICT"
    assert summary["event_groups_with_partial_historical_value_set_conflicts"] == 1


def test_coordinate_axis_swap_flag_blocks_reference_promotion():
    view, _ = build(
        [
            bronze_row(
                location_coordinate_qa_status="POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP",
                location_coordinate_axis_swap_suspected=True,
            )
        ]
    )

    item = view.iloc[0]
    assert item["coordinate_axis_swap_suspected"]
    assert item["decision"] == "HOLD_COORDINATE_AXIS_REVIEW"
    assert not item["candidate_label_eligible"]


def test_non_pm_variables_are_not_included_as_particulate_reference_rows():
    rows = [
        bronze_row(),
        bronze_row(
            pollutant_code="TEMPERATURE",
            unit="c",
            value_standardized=20.1,
            source_record_id="openaq-measurements:0:101",
            kafka_offset=101,
        ),
    ]
    view, summary = build(rows)

    assert len(view) == 1
    assert view.iloc[0]["pollutant_code"] == "PM25"
    assert summary["bronze_pm25_pm10_variable_rows"] == 1


def test_invalid_event_identity_is_retained_in_explicit_quarantine():
    view, summary = build([bronze_row(valid_time_utc=None)])

    assert len(view) == 1
    assert view.iloc[0]["decision"] == "QUARANTINE_INVALID_EVENT_IDENTITY"
    assert summary["invalid_event_identity_rows"] == 1


def test_provider_availability_is_never_inferred_from_retrieval_lineage():
    view, summary = build(
        [
            bronze_row(
                lineage_complete=True,
                retrieved_at_utc="2026-12-10T14:04:00Z",
                availability_verified=False,
            )
        ]
    )

    item = view.iloc[0]
    assert item["lineage_complete_rows"] == 1
    assert item["retrieval_timestamp_rows"] == 1
    assert item["provider_availability_verified_rows"] == 0
    assert not item["operational_pit_eligible"]
    assert summary["operational_pit_eligible_groups"] == 0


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
        [
            bronze_row(
                location_coordinate_qa_status="MISSING_OR_UNKNOWN_GOVERNORATE_LABEL"
            )
        ],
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
        spatial=[
            capmas_spatial_row(
                original_axis_match_status="BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP",
                original_axis_name_agreement=False,
                axis_order_diagnostic="POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP_WITH_METADATA_GAPS",
                invalid_geometry_bbox_overlap=True,
                original_axis_capmas_governorates="",
                spatial_decision="QUARANTINE_COORDINATE_ASSIGNMENT_PENDING_SOURCE_VERIFICATION",
            )
        ],
    )

    item = view.iloc[0]
    assert item["coordinate_axis_swap_suspected"]
    assert item["decision"] == "HOLD_COORDINATE_AXIS_REVIEW"
