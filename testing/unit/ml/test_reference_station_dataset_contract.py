from __future__ import annotations

from ml.evaluation.reference_station_dataset_contract import (
    validate_reference_station_dataset,
    validate_station_inventory,
)


def station() -> dict:
    return {
        "station_id": "AQ-TEST-01",
        "latitude": 28.1,
        "longitude": 30.7,
        "governorate_code": "MIN",
        "station_class": "urban",
        "status": "active",
        "active_from_utc": "2023-01-01T00:00:00Z",
        "active_to_utc": None,
        "supported_pollutants": ["PM25", "PM10"],
        "measurement_method": "reference_method_unspecified_pending_metadata",
        "is_mobile": False,
    }


def manifest() -> dict:
    return {
        "dataset_id": "chmesr-release-test",
        "source_authority": "CHMESR",
        "source_program": "National Ambient Air Quality Monitoring Network",
        "release_version": "sample-1",
        "source_release_reference": "official-release-001",
        "inventory_as_of_date": "2026-12-10",
        "timezone": "Africa/Cairo",
        "timestamp_semantics": "interval_end",
        "manifest_created_at_utc": "2026-12-10T15:00:00Z",
        "data_period_start_utc": "2026-12-09T00:00:00Z",
        "data_period_end_utc": "2026-12-11T00:00:00Z",
        "files": [{"path": "measurements.csv", "sha256": "a" * 64, "row_count": 1}],
        "reuse_permission_status": "approved",
        "reuse_approval_reference": "PERMISSION-REF-01",
        "qa_package_reference": "QA-PACKAGE-01",
        "calibration_package_reference": "CAL-PACKAGE-01",
        "data_dictionary_reference": "DICTIONARY-01",
        "published_station_count_claims": [116, 120, 121],
    }


def measurement() -> dict:
    return {
        "source_record_id": "record-001",
        "station_id": "AQ-TEST-01",
        "pollutant_code": "PM25",
        "observed_at_utc": "2026-12-10T00:15:00Z",
        "averaging_period_seconds": 900,
        "concentration_value": 18.2,
        "unit": "µg/m³",
        "quality_status": "valid",
    }


def test_complete_package_passes_intake_but_never_authorizes_training():
    result = validate_reference_station_dataset(
        manifest(), [station()], [measurement()]
    )

    assert result["decision"] == "INTAKE_INTEGRITY_PASS"
    assert result["intake_integrity_pass"]
    assert result["research_package_ready_for_independent_review"]
    assert result["metrics"]["station_inventory_count"] == 1
    assert result["metrics"]["measurement_rows"] == 1
    assert result["eligible_for_training"] is False
    assert result["eligible_for_operational_use"] is False
    assert result["eligible_for_governorate_area_labels"] is False


def test_inventory_count_claims_do_not_override_delivered_station_inventory():
    result = validate_reference_station_dataset(
        manifest(), [station()], [measurement()]
    )

    assert result["metrics"]["station_inventory_count"] == 1
    assert any("source assertions only" in item for item in result["warnings"])


def test_unknown_station_is_blocked():
    row = measurement()
    row["station_id"] = "NOT-IN-INVENTORY"

    result = validate_reference_station_dataset(manifest(), [station()], [row])

    assert not result["intake_integrity_pass"]
    assert any("unknown station_id" in item for item in result["errors"])


def test_measurement_outside_station_deployment_is_blocked():
    row = measurement()
    row["observed_at_utc"] = "2022-12-31T23:45:00Z"

    result = validate_reference_station_dataset(manifest(), [station()], [row])

    assert not result["intake_integrity_pass"]
    assert any(
        "outside the declared dataset period" in item for item in result["errors"]
    )


def test_future_of_station_active_interval_is_blocked():
    item = station()
    item["active_to_utc"] = "2026-12-10T00:10:00Z"

    result = validate_reference_station_dataset(manifest(), [item], [measurement()])

    assert not result["intake_integrity_pass"]
    assert any(
        "outside station deployment interval" in value for value in result["errors"]
    )


def test_timezone_naive_event_is_blocked():
    row = measurement()
    row["observed_at_utc"] = "2026-12-10T00:15:00"

    result = validate_reference_station_dataset(manifest(), [station()], [row])

    assert not result["intake_integrity_pass"]
    assert any("include a timezone offset" in value for value in result["errors"])


def test_implicit_unit_conversion_is_blocked():
    row = measurement()
    row["unit"] = "mg/m3"

    result = validate_reference_station_dataset(manifest(), [station()], [row])

    assert not result["intake_integrity_pass"]
    assert any("no implicit conversion" in value for value in result["errors"])


def test_conflicting_duplicate_events_are_blocked_and_counted():
    row_a = measurement()
    row_b = measurement()
    row_b["source_record_id"] = "record-002"
    row_b["concentration_value"] = 20.0

    result = validate_reference_station_dataset(manifest(), [station()], [row_a, row_b])

    assert not result["intake_integrity_pass"]
    assert result["metrics"]["duplicate_event_groups"] == 1
    assert result["metrics"]["conflicting_event_groups"] == 1


def test_research_permission_pending_blocks_research_package_readiness():
    item = manifest()
    item["reuse_permission_status"] = "pending"
    item["reuse_approval_reference"] = None

    result = validate_reference_station_dataset(item, [station()], [measurement()])

    assert result["intake_integrity_pass"]
    assert not result["research_package_ready_for_independent_review"]
    assert result["eligible_for_training"] is False


def test_missing_qa_and_data_dictionary_blocks_review_readiness():
    item = manifest()
    item["qa_package_reference"] = None
    item["data_dictionary_reference"] = None

    result = validate_reference_station_dataset(item, [station()], [measurement()])

    assert result["intake_integrity_pass"]
    assert not result["research_package_ready_for_independent_review"]
    assert result["eligible_for_operational_use"] is False


def test_duplicate_station_ids_are_rejected():
    inventory = validate_station_inventory(
        [station(), station()], inventory_as_of_date="2026-12-10"
    )

    assert not inventory["valid"]
    assert any("duplicate station_id" in value for value in inventory["errors"])


def test_invalid_wgs84_coordinates_are_rejected():
    item = station()
    item["latitude"] = 105

    inventory = validate_station_inventory([item], inventory_as_of_date="2026-12-10")

    assert not inventory["valid"]
    assert any("latitude" in value for value in inventory["errors"])
