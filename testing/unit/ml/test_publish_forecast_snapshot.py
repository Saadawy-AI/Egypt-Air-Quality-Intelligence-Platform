from __future__ import annotations

import json

import pytest

from ml.inference.publish_forecast_snapshot import (
    build_publishable_snapshot,
    publish_forecast_snapshot,
)

GOVERNORATES = [
    f"{code:02d}"
    for code in (
        1,
        2,
        3,
        4,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        21,
        22,
        23,
        24,
        25,
        26,
        27,
        28,
        29,
        31,
        32,
        33,
        34,
        35,
    )
]
BATCH_METADATA = {
    "forecast_batch_id": "batch-2026-12-10-01",
    "forecast_origin_utc": "2026-12-10T00:00:00Z",
    "generated_at_utc": "2026-12-10T04:00:00Z",
    "model_version": "eaqi-candidate-v1",
    "data_snapshot_id": "snapshot-abc123",
    "target_semantics": "provider_forecast_output",
}


def _records(
    forecast_date: str = "2026-12-11",
    *,
    native_coverage: bool = True,
    freshness: float = 45,
) -> list[dict]:
    rows = []
    for governorate in GOVERNORATES:
        for period in ("MORNING", "MIDDAY", "EVENING_NIGHT"):
            for pollutant in ("PM25", "PM10"):
                rows.append(
                    {
                        **BATCH_METADATA,
                        "governorate_code": governorate,
                        "forecast_date": forecast_date,
                        "period_code": period,
                        "pollutant": pollutant,
                        "prediction": 22.5,
                        "lower_bound": 20.0,
                        "upper_bound": 25.0,
                        "unit": "ug/m3",
                        "quality_status": "PASS",
                        "source_cohorts": ["open_meteo_cams_global"],
                        "source_model_run_ids": [],
                        "source_response_hashes": ["a" * 64],
                        "source_freshness_minutes": freshness,
                        "native_period_coverage_verified": native_coverage,
                    }
                )
    return rows


def _candidate(**overrides) -> dict:
    return {
        "schema_version": "1.0",
        **BATCH_METADATA,
        "max_source_age_minutes": 360,
        "governorate_codes": GOVERNORATES,
        "records": _records(),
        "prediction_intervals_calibrated": False,
        **overrides,
    }


def _approval(candidate: dict) -> dict:
    return {
        "status": "APPROVED",
        "approval_id": "PROD-RELEASE-001",
        "approval_sha256": "b" * 64,
        "approved_scope": {
            field: candidate[field]
            for field in (
                "forecast_batch_id",
                "forecast_origin_utc",
                "generated_at_utc",
                "model_version",
                "data_snapshot_id",
                "target_semantics",
            )
        },
    }


def test_build_published_snapshot_only_exposes_complete_dates():
    candidate = _candidate()
    snapshot = build_publishable_snapshot(
        candidate,
        _approval(candidate),
        local_now="2026-12-10",
    )

    assert snapshot["validation_status"] == "passed"
    assert snapshot["publication_status"] == "PUBLISHED"
    assert snapshot["production_release_status"] == "APPROVED"
    assert snapshot["production_release_approval_id"] == "PROD-RELEASE-001"
    assert snapshot["production_release_approval_sha256"] == "b" * 64
    assert (
        snapshot["production_release_approval_scope"]["data_snapshot_id"]
        == "snapshot-abc123"
    )
    assert snapshot["available_dates"] == ["2026-12-11"]
    assert snapshot["incomplete_dates"] == [
        "2026-12-12",
        "2026-12-13",
        "2026-12-14",
        "2026-12-15",
    ]
    assert snapshot["coverage_report"]["valid_unique_rows"] == 162
    assert len(snapshot["records"]) == 162
    assert snapshot["quarantined_records"] == []
    assert all(
        row["lower_bound"] is None and row["upper_bound"] is None
        for row in snapshot["records"]
    )


def test_missing_production_approval_blocks_snapshot():
    candidate = _candidate()
    with pytest.raises(ValueError, match="approved production release"):
        build_publishable_snapshot(
            candidate,
            {"status": "PENDING", "approval_id": ""},
            local_now="2026-12-10",
        )


def test_approval_must_bind_exact_model_and_snapshot():
    candidate = _candidate()
    approval = _approval(candidate)
    approval["approved_scope"]["data_snapshot_id"] = "another-snapshot"

    with pytest.raises(ValueError, match="does not match candidate metadata"):
        build_publishable_snapshot(candidate, approval, local_now="2026-12-10")


def test_eac4_reanalysis_emulation_cannot_be_published_operationally():
    candidate = _candidate(target_semantics="modeled_reanalysis_emulation")
    approval = _approval(candidate)

    with pytest.raises(
        ValueError, match="cannot be published as an operational forecast"
    ):
        build_publishable_snapshot(candidate, approval, local_now="2026-12-10")


def test_stale_source_prevents_a_date_from_being_published():
    candidate = _candidate(records=_records(freshness=500))
    with pytest.raises(ValueError, match="No complete forecast date"):
        build_publishable_snapshot(
            candidate, _approval(candidate), local_now="2026-12-10"
        )


def test_unverified_native_period_coverage_prevents_publishing_date():
    candidate = _candidate(records=_records(native_coverage=False))
    with pytest.raises(ValueError, match="No complete forecast date"):
        build_publishable_snapshot(
            candidate, _approval(candidate), local_now="2026-12-10"
        )


def test_missing_source_response_hash_and_model_run_blocks_date():
    rows = _records()
    rows[0]["source_response_hashes"] = []
    rows[0]["source_model_run_ids"] = []
    candidate = _candidate(records=rows)

    with pytest.raises(ValueError, match="No complete forecast date"):
        build_publishable_snapshot(
            candidate, _approval(candidate), local_now="2026-12-10"
        )


def test_duplicate_business_key_blocks_entire_publication():
    rows = _records()
    rows.append(dict(rows[0]))
    candidate = _candidate(records=rows)

    with pytest.raises(ValueError, match="Duplicate forecast business keys"):
        build_publishable_snapshot(
            candidate, _approval(candidate), local_now="2026-12-10"
        )


def test_calibrated_intervals_require_report_and_valid_nested_bounds():
    candidate = _candidate(
        prediction_intervals_calibrated=True,
        calibration_report_id="conformal-calibration-v1",
    )
    candidate["records"][0]["lower_bound"] = 23.0
    candidate["records"][0]["upper_bound"] = 21.0
    with pytest.raises(ValueError, match="invalid calibrated bounds"):
        build_publishable_snapshot(
            candidate, _approval(candidate), local_now="2026-12-10"
        )


def test_atomic_publisher_writes_approved_validated_snapshot(tmp_path):
    candidate = _candidate()
    destination = tmp_path / "gold" / "forecast_snapshot.json"
    snapshot = publish_forecast_snapshot(
        candidate,
        _approval(candidate),
        destination,
        local_now="2026-12-10",
    )

    written = json.loads(destination.read_text(encoding="utf-8"))
    assert written["production_release_approval_id"] == "PROD-RELEASE-001"
    assert written["available_dates"] == ["2026-12-11"]
    assert json.loads(json.dumps(snapshot)) == written
    archive = destination.parent / "forecast_batches" / "batch-2026-12-10-01.json"
    assert json.loads(archive.read_text(encoding="utf-8")) == written
    assert list(destination.parent.glob("*.tmp")) == []


def test_batch_archive_is_immutable_and_prevents_same_id_rewrite(tmp_path):
    candidate = _candidate()
    destination = tmp_path / "gold" / "forecast_snapshot.json"
    publish_forecast_snapshot(
        candidate, _approval(candidate), destination, local_now="2026-12-10"
    )
    original_snapshot = json.loads(destination.read_text(encoding="utf-8"))

    changed = _candidate()
    changed["records"][0]["prediction"] = 23.5
    with pytest.raises(
        FileExistsError, match="archive already exists with different content"
    ):
        publish_forecast_snapshot(
            changed, _approval(changed), destination, local_now="2026-12-10"
        )
    assert json.loads(destination.read_text(encoding="utf-8")) == original_snapshot


def test_partial_candidate_only_publishes_complete_dates_and_quarantines_partial_rows():
    candidate = _candidate(records=_records("2026-12-11") + _records("2026-12-12")[:-1])
    snapshot = build_publishable_snapshot(
        candidate,
        _approval(candidate),
        local_now="2026-12-10",
    )

    assert snapshot["available_dates"] == ["2026-12-11"]
    assert len(snapshot["records"]) == 162
    assert len(snapshot["quarantined_records"]) == 161
    assert {row["forecast_date"] for row in snapshot["records"]} == {"2026-12-11"}
