import numpy as np
import pandas as pd

from ml.training.train_pm25 import FEATURE_COLUMNS
from ml.training.evaluate_pm25_horizons import (
    build_horizon_frame,
    evaluate_horizon,
)


def _features(periods=420):
    times = pd.date_range("2026-01-01", periods=periods, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "window_start": times,
            "series": "Cairo",
            "target": np.arange(periods, dtype=float),
            "naive_prediction": np.arange(periods, dtype=float) - 1,
        }
    )
    for column in FEATURE_COLUMNS:
        frame[column] = np.arange(periods, dtype=float)
    return frame


def test_horizon_alignment_uses_exact_timestamp_not_row_offset():
    frame = _features(220)
    aligned = build_horizon_frame(frame, 24)
    row = aligned.iloc[10]
    assert row["target_time_utc"] - row["forecast_origin_utc"] == np.timedelta64(24, "h")
    assert row["future_target"] == row["target"] + 23


def test_horizon_alignment_does_not_bridge_missing_hours():
    frame = _features(220).drop(index=100).reset_index(drop=True)
    aligned = build_horizon_frame(frame, 24)
    assert not (
        aligned["forecast_origin_utc"] == pd.Timestamp("2026-01-05T03:00:00Z")
    ).any()


def test_horizon_evaluation_keeps_training_labels_before_test_cutoff():
    result = evaluate_horizon(_features(), 24, min_train_rows=50, min_test_rows=20)
    assert result["status"] == "evaluated"
    assert pd.Timestamp(result["train_target_end_utc"]) < pd.Timestamp(
        result["cutoff_utc"]
    )
    assert pd.Timestamp(result["test_origin_start_utc"]) >= pd.Timestamp(
        result["cutoff_utc"]
    )


def test_horizon_reports_insufficient_data_without_fabricating_metrics():
    result = evaluate_horizon(_features(180), 168, min_train_rows=100, min_test_rows=30)
    assert result["status"] == "insufficient_data"
    assert "model" not in result
