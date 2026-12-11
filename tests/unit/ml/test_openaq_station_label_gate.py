from __future__ import annotations


from ml.evaluation.openaq_station_label_gate import (
    evaluate_openaq_station_label_evidence,
)


def approved_evidence() -> dict:
    return {
        "sensor_id": "sensor-1",
        "station_id": "sensor-1",
        "location_id": "loc-1",
        "pollutant_code": "PM25",
        "value": 21.4,
        "unit": "ug/m3",
        "valid_time_utc": "2026-12-10T13:00:00Z",
        "source_record_id": "openaq-event-1",
        "raw_response_body_sha256": "a" * 64,
        "http_response_binding_status": "bound_to_exact_http_response",
        "response_received_at_utc": "2026-12-10T14:04:00Z",
        "sensor_catalogue_response_descriptors": [
            {
                "binding_status": "bound_to_exact_http_response",
                "response_body_sha256": "c" * 64,
                "http_status": 200,
                "response_received_at_utc": "2026-12-10T14:03:59Z",
            }
        ],
        "location_catalogue_response_descriptors": [
            {
                "binding_status": "bound_to_exact_http_response",
                "response_body_sha256": "d" * 64,
                "http_status": 200,
                "response_received_at_utc": "2026-12-10T14:03:58Z",
            }
        ],
        "averaging_period_seconds": 3600,
        "averaging_period_reviewed": True,
        "quality_flags_reviewed": True,
        "quality_flags_clear": True,
        "sensor_quality_approved": True,
        "sensor_quality_approval_reference": "QA-APPROVAL-001",
        "calibration_certificate_sha256": "b" * 64,
        "calibration_valid_from_utc": "2026-01-01T00:00:00Z",
        "calibration_valid_to_utc": "2027-01-01T00:00:00Z",
        "calibration_independently_verified": True,
        "temporal_coverage_reviewed": True,
        "temporal_coverage_passed": True,
        "distinct_value_unit_variants": 1,
        "historical_conflict_variants": 1,
        "event_conflict_quarantined": False,
        "coordinate_match_status": "UNIQUE_POINT_IN_POLYGON_MATCH",
        "coordinate_axis_swap_suspected": False,
        "coordinate_order_independently_verified": True,
        "is_mobile_station": False,
        "comparison_target_support": "station_point",
        "license_reuse_reviewed": True,
        "license_reuse_approved": True,
        "license_review_reference": "LIC-REVIEW-001",
        "data_owner_approved_for_research": True,
        "data_owner_approval_reference": "OWNER-APPROVAL-001",
        "reviewer_id": "qa-reviewer-1",
        "reviewed_at_utc": "2026-12-10T15:00:00Z",
    }


def test_missing_evidence_fails_closed_and_never_promotes_label():
    result = evaluate_openaq_station_label_evidence(
        {
            "pollutant_code": "PM25",
            "value": 20,
            "unit": "ug/m3",
        }
    )

    assert result["decision"] == "BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE"
    assert "sensor_quality_independently_approved" in result["blocking_requirements"]
    assert "calibration_certificate_valid_for_event" in result["blocking_requirements"]
    assert "data_owner_approval_present" in result["blocking_requirements"]
    assert not result["candidate_label_eligible"]
    assert not result["operational_pit_predictor_eligible"]


def test_complete_approved_station_point_evidence_can_pass_research_gate_only():
    result = evaluate_openaq_station_label_evidence(approved_evidence())

    assert (
        result["decision"] == "ELIGIBLE_FOR_APPROVED_STATION_POINT_RESEARCH_VALIDATION"
    )
    assert result["candidate_label_eligible"]
    assert not result["operational_pit_predictor_eligible"]
    assert result["approval_scope"] == "research_station_point_validation_only"
    assert not result["governorate_area_label_eligible"]


def test_coordinate_axis_swap_blocks_even_with_other_approvals():
    evidence = approved_evidence()
    evidence["coordinate_axis_swap_suspected"] = True

    result = evaluate_openaq_station_label_evidence(evidence)

    assert not result["candidate_label_eligible"]
    assert "original_axis_coordinate_verified" in result["blocking_requirements"]


def test_value_conflict_quarantine_blocks_label():
    evidence = approved_evidence()
    evidence["distinct_value_unit_variants"] = 2
    evidence["event_conflict_quarantined"] = True

    result = evaluate_openaq_station_label_evidence(evidence)

    assert not result["candidate_label_eligible"]
    assert "event_value_conflict_cleared" in result["blocking_requirements"]


def test_governorate_aggregate_support_is_not_promoted_from_one_station_point():
    evidence = approved_evidence()
    evidence["comparison_target_support"] = "governorate_aggregate"
    evidence["station_to_area_representativeness_approved"] = True
    evidence["station_to_area_approval_reference"] = "AREA-REVIEW-001"

    result = evaluate_openaq_station_label_evidence(evidence)

    assert not result["candidate_label_eligible"]
    assert "spatial_support_compatible" in result["blocking_requirements"]
    assert not result["governorate_area_label_eligible"]


def test_license_calibration_and_averaging_evidence_are_independent_gates():
    evidence = approved_evidence()
    evidence["calibration_valid_to_utc"] = "2026-10-01T00:00:00Z"
    evidence["license_reuse_approved"] = False
    evidence["averaging_period_reviewed"] = False

    result = evaluate_openaq_station_label_evidence(evidence)

    assert not result["candidate_label_eligible"]
    assert "calibration_certificate_valid_for_event" in result["blocking_requirements"]
    assert "license_reuse_review_passed" in result["blocking_requirements"]
    assert "averaging_period_explicit_and_reviewed" in result["blocking_requirements"]


def test_sensor_and_location_catalogue_responses_must_be_exactly_bound():
    evidence = approved_evidence()
    evidence["sensor_catalogue_response_descriptors"] = []

    result = evaluate_openaq_station_label_evidence(evidence)

    assert not result["candidate_label_eligible"]
    assert "sensor_catalogue_exact_response_lineage" in result["blocking_requirements"]


def test_retrieval_cannot_precede_event_time():
    evidence = approved_evidence()
    evidence["response_received_at_utc"] = "2026-12-10T12:59:59Z"

    result = evaluate_openaq_station_label_evidence(evidence)

    assert not result["candidate_label_eligible"]
    assert "retrieval_not_before_event" in result["blocking_requirements"]
