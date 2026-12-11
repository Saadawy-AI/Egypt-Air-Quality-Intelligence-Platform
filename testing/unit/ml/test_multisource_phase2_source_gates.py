from __future__ import annotations

import pandas as pd

from scripts.run_multisource_phase2_source_gates import station_qa


def _station_rows() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "station_id": "2003558",
                "valid_time_utc": "2023-01-01T00:00:00Z",
                "value_standardized": 25.0,
                "coverage_percent": 100.0,
                "dedup_status": "canonical_event",
                "latitude": 30.0,
                "longitude": 31.0,
                "interval": "01:00:00",
            },
            {
                "station_id": "17538372",
                "valid_time_utc": "2026-01-01T00:00:00Z",
                "value_standardized": 25.0,
                "coverage_percent": 100.0,
                "dedup_status": "canonical_event",
                "latitude": 30.0,
                "longitude": 31.0,
                "interval": "01:00:00",
            },
            {
                "station_id": "7041505",
                "valid_time_utc": "2024-01-01T00:00:00Z",
                "value_standardized": 25.0,
                "coverage_percent": 100.0,
                "dedup_status": "duplicate_variant",
                "latitude": 30.0,
                "longitude": 31.0,
                "interval": "01:00:00",
            },
        ]
    )


def test_known_coordinate_conflict_sensor_is_excluded() -> None:
    profile, summary = station_qa(_station_rows())
    conflicted = profile.loc[profile["station_id"] == "2003558"].iloc[0]
    assert conflicted["known_spatial_conflict"]
    assert conflicted["record_qa_pass_rows"] == 0
    assert conflicted["decision"] == "EXCLUDE_KNOWN_COORDINATE_AXIS_CONFLICT"
    assert summary["training_eligible_rows"] == 0


def test_candidate_sensor_rows_are_not_automatically_training_eligible() -> None:
    profile, summary = station_qa(_station_rows())
    candidates = profile.loc[profile["candidate_for_manual_review"]]
    assert set(candidates["station_id"]) == {"17538372", "7041505"}
    assert candidates["training_eligible_rows"].sum() == 0
    assert summary["national_validation_eligible"] is False
