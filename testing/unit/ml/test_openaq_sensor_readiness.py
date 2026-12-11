from __future__ import annotations

import pandas as pd

from ml.evaluation.openaq_sensor_readiness import (
    build_sensor_readiness_ledger,
    classify_sensor,
    temporal_profile,
)


def test_temporal_profile_uses_distinct_event_times_and_detects_value_conflicts():
    frame = pd.DataFrame(
        [
            {
                "valid_time_utc": "2026-12-10T10:00:00Z",
                "value_standardized": 10,
                "unit": "µg/m³",
            },
            {
                "valid_time_utc": "2026-12-10T10:00:00Z",
                "value_standardized": 11,
                "unit": "ug/m3",
            },
            {
                "valid_time_utc": "2026-12-10T12:00:00Z",
                "value_standardized": 12,
                "unit": "µg/m³",
            },
            {
                "valid_time_utc": "2026-12-12T12:00:00Z",
                "value_standardized": 13,
                "unit": "µg/m³",
            },
        ]
    )

    profile = temporal_profile(frame)

    assert profile["source_rows"] == 4
    assert profile["unique_event_timestamps"] == 3
    assert profile["median_observed_gap_hours"] == 25
    assert profile["max_observed_gap_hours"] == 48
    assert profile["gaps_over_24h"] == 1
    assert profile["station_time_conflict_groups"] == 1


def test_sensor_classification_never_approves_even_monitor_flagged_sensor():
    result = classify_sensor(
        pollutant_code="pm25",
        is_monitor=True,
        has_observations=True,
        coordinate_axis_review_required=False,
        provider_availability_verified=True,
        sensor_quality_approved=False,
        calibration_evidence_present=False,
        independent_owner_approval=False,
    )

    assert result["decision"] == "BLOCKED_SENSOR_QUALITY_AND_CALIBRATION_APPROVAL"
    assert "sensor_quality_approved" in result["blocking_requirements"]
    assert "calibration_evidence_present" in result["blocking_requirements"]
    assert not result["candidate_label_eligible"]
    assert not result["operational_pit_predictor_eligible"]


def test_coordinate_review_precedes_any_label_readiness():
    result = classify_sensor(
        pollutant_code="PM25",
        is_monitor=True,
        has_observations=True,
        coordinate_axis_review_required=True,
    )

    assert result["decision"] == "HOLD_COORDINATE_AXIS_REVIEW"
    assert not result["candidate_label_eligible"]


def test_non_pm_sensors_are_excluded_from_pm_target_use():
    result = classify_sensor(
        pollutant_code="temperature",
        is_monitor=False,
        has_observations=True,
        coordinate_axis_review_required=False,
    )

    assert result["decision"] == "EXCLUDE_NON_PM_TARGET_SENSOR"
    assert not result["candidate_label_eligible"]


def test_sensor_ledger_keeps_low_cost_site_reference_only_and_reports_retrieval_age():
    locations = [
        {
            "id": 6528506,
            "name": "Walkthru Earth Main",
            "isMonitor": False,
            "isMobile": False,
            "provider": {"name": "AirGradient"},
            "owner": {"name": "Walkthru Earth"},
            "instruments": [{"name": "AirGradient Open Air Generation 1"}],
            "licenses": [{"name": "CC BY 4.0"}],
        }
    ]
    sensors = [
        {
            "location_id": 6528506,
            "sensor_id": 17538372,
            "parameter_name": "pm25",
            "parameter_display_name": "PM2.5",
            "units": "µg/m³",
            "datetime_first": {"utc": "2026-09-07T17:00:00Z"},
            "datetime_last": {"utc": "2026-12-10T09:00:00Z"},
            "latest": {"value": 46.6},
            "coverage": {
                "expectedInterval": "01:00:00",
                "expectedCount": 1,
                "observedCount": 2185,
                "percentCoverage": 218500.0,
            },
        }
    ]
    historical = pd.DataFrame(
        [
            {
                "station_id": "17538372",
                "valid_time_utc": "2026-12-10T09:00:00Z",
                "value_standardized": 46.6,
                "unit": "µg/m³",
            }
        ]
    )
    reference = pd.DataFrame(
        [
            {
                "station_id": "17538372",
                "bronze_variable_rows": 1,
                "decision": "REFERENCE_ONLY_SENSOR_QA_AND_LABEL_APPROVAL_PENDING",
            }
        ]
    )
    live = [
        {
            "timestamp": "2026-12-10T13:00:00Z",
            "data": {"pollutant": "pm25", "value": 39.1, "unit": "µg/m³"},
            "metadata": {
                "sensor_id": 17538372,
                "http_response_received_at_utc": "2026-12-10T14:04:04Z",
            },
        }
    ]
    coordinate = pd.DataFrame(
        [
            {
                "station_id": "17538372",
                "location_id": "6528506",
                "axis_order_diagnostic": "ORIGINAL_AXIS_ORDER_MATCHES_METADATA",
                "spatial_decision": "REFERENCE_SPATIAL_MATCH_ONLY_REQUIRES_STATION_QA",
            }
        ]
    )

    ledger, summary = build_sensor_readiness_ledger(
        inventory_locations=locations,
        inventory_sensors=sensors,
        historical_panel=historical,
        reference_view=reference,
        live_records=live,
        coordinate_audit=coordinate,
        inventory_observed_at_utc="2026-12-10T09:50:46Z",
    )

    row = ledger.iloc[0]
    assert row["provider"] == "AirGradient"
    assert not bool(row["is_monitor"])
    assert row["historical_unique_event_timestamps"] == 1
    assert row["live_pm25_pm10_records"] == 1
    assert row["live_pm_event_age_hours_max"] == 1.068
    assert row["inventory_latest_event_age_hours"] == 0.846
    assert row["catalogue_percent_coverage_raw"] == 218500.0
    assert bool(row["catalogue_percent_coverage_over_100"])
    assert row["decision"] == "REFERENCE_ONLY_NON_MONITOR_SENSOR_QA_REQUIRED"
    assert not row["candidate_label_eligible"]
    assert summary["provider_availability_verified"] == 0
    assert summary["candidate_labels_promoted"] == 0
