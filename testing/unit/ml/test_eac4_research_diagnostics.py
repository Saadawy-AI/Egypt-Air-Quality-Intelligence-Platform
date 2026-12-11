from __future__ import annotations

import pandas as pd
import pytest

from ml.evaluation import evaluate_eac4_reanalysis_research as diagnostics


def test_metric_bundle_reports_error_direction_and_tail():
    result = diagnostics.metric_bundle([10.0, 20.0, 30.0], [12.0, 18.0, 35.0])

    assert result["n"] == 3
    assert result["mae"] == pytest.approx(3.0)
    assert result["bias_pred_minus_actual"] == pytest.approx(5.0 / 3.0)
    assert result["p90_absolute_error"] > result["median_absolute_error"]


def test_metric_bundle_handles_no_finite_pairs():
    result = diagnostics.metric_bundle([float("nan")], [3.0])

    assert result["n"] == 0
    assert result["mae"] is None


def test_seasonal_climatology_uses_governorate_season_period_mean():
    train = pd.DataFrame(
        [
            {
                "governorate_code": "01",
                "period": "morning",
                "period_start_date": "2024-01-01",
                "value": 10.0,
            },
            {
                "governorate_code": "01",
                "period": "morning",
                "period_start_date": "2024-02-01",
                "value": 20.0,
            },
            {
                "governorate_code": "01",
                "period": "morning",
                "period_start_date": "2024-04-01",
                "value": 50.0,
            },
        ]
    )
    evaluation = pd.DataFrame(
        [
            {
                "governorate_code": "01",
                "period": "morning",
                "period_start_date": "2025-01-15",
            },
            {
                "governorate_code": "01",
                "period": "morning",
                "period_start_date": "2025-04-15",
            },
        ]
    )

    predictions = diagnostics.seasonal_climatology_baseline(train, evaluation)

    assert predictions.tolist() == pytest.approx([15.0, 50.0])


def test_persistence_uses_previous_timestamp_and_rejects_stale_gap():
    cohort = pd.DataFrame(
        [
            {
                "governorate_code": "01",
                "period_start_utc": "2025-01-01T00:00:00Z",
                "dataset_split": "train",
                "value": 10.0,
            },
            {
                "governorate_code": "01",
                "period_start_utc": "2025-01-01T08:00:00Z",
                "dataset_split": "validation",
                "value": 12.0,
            },
            {
                "governorate_code": "01",
                "period_start_utc": "2025-01-01T16:00:00Z",
                "dataset_split": "test",
                "value": 14.0,
            },
            {
                "governorate_code": "01",
                "period_start_utc": "2025-01-03T00:00:00Z",
                "dataset_split": "test",
                "value": 16.0,
            },
        ]
    )

    result = diagnostics.persistence_baseline(cohort)

    assert result.loc[0, "persistence_prediction"] == pytest.approx(12.0)
    assert result.loc[0, "persistence_gap_hours"] == pytest.approx(8.0)
    assert pd.isna(result.loc[1, "persistence_prediction"])


def test_feature_family_classification():
    assert diagnostics.feature_family("lag3_t2m") == "lagged_meteorology"
    assert diagnostics.feature_family("governorate_01") == "governorate_indicator"
    assert diagnostics.feature_family("day_of_year_sin") == "calendar_period"


def test_release_binding_rejects_non_reanalysis_semantics(tmp_path):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="modeled EAC4 reanalysis"):
        diagnostics.validate_release_binding(
            manifest_path,
            {
                "data_snapshot_id": "snapshot",
                "target_semantics": "observed_ground_truth",
            },
            tmp_path,
        )
