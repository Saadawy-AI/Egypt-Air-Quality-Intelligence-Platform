import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from datetime import datetime, timedelta, timezone

from ml.training.train_pm25 import (
    FEATURE_COLUMNS,
    build_series_features,
    chronological_split,
    evaluate_data_freshness,
    load_measurements,
)


def test_features_use_only_prior_observations():
    times = pd.date_range("2026-01-01", periods=220, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "window_start": times,
            "governorate": "Cairo",
            "average_value": np.arange(220, dtype=float),
            "measurement_count": 1,
        }
    )

    result = build_series_features(frame, series_code=0)
    row = result.loc[result["window_start"] == times[168]].iloc[0]

    assert row["lag_1"] == 167.0
    assert row["lag_24"] == 144.0
    assert row["rolling_mean_24"] == np.mean(np.arange(144, 168))
    assert row["target"] == 168.0
    assert list(FEATURE_COLUMNS) == [
        "lag_1",
        "lag_2",
        "lag_3",
        "lag_6",
        "lag_12",
        "lag_24",
        "lag_48",
        "lag_168",
        "rolling_mean_24",
        "rolling_std_24",
        "rolling_mean_168",
        "hour_sin",
        "hour_cos",
        "weekday_sin",
        "weekday_cos",
        "month_sin",
        "month_cos",
    ]
    assert "series_code" not in result.columns


def test_missing_hours_are_not_interpolated_into_lags():
    times = pd.date_range("2026-01-01", periods=220, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "window_start": times.delete(100),
            "governorate": "Cairo",
            "average_value": np.delete(np.arange(220, dtype=float), 100),
            "measurement_count": 1,
        }
    )

    result = build_series_features(frame, series_code=0).set_index("window_start")

    assert times[101] not in result.index
    assert times[102] not in result.index


def test_train_test_split_is_global_and_strictly_chronological():
    times = pd.date_range("2026-01-01", periods=200, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "window_start": list(times) + list(times),
            "series": ["Cairo"] * len(times) + ["Giza"] * len(times),
        }
    )

    train, test = chronological_split(frame, train_fraction=0.8)

    assert train["window_start"].max() < test["window_start"].min()


def test_sparse_governorate_without_holdout_rows_is_kept_out_of_evaluation():
    times = pd.date_range("2026-01-01", periods=200, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "window_start": list(times) + list(times[:150]),
            "series": ["Cairo"] * len(times) + ["South Sinai"] * 150,
        }
    )

    train, test = chronological_split(frame, train_fraction=0.8)

    assert train["window_start"].max() < test["window_start"].min()
    assert "South Sinai" in set(train["series"])
    assert set(test["series"]) == {"Cairo"}


def test_candidate_freshness_gate_rejects_stale_and_future_feature_data():
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    fresh = evaluate_data_freshness(now - timedelta(days=10), max_age_days=30, now=now)
    stale = evaluate_data_freshness(now - timedelta(days=31), max_age_days=30, now=now)
    future = evaluate_data_freshness(now + timedelta(hours=1), max_age_days=30, now=now)

    assert fresh["data_freshness_gate_passed"] is True
    assert stale["data_freshness_gate_passed"] is False
    assert future["data_freshness_gate_passed"] is False


def test_load_measurements_is_lake_backed_and_filters_openaq_pm25(tmp_path):
    table = pa.table(
        {
            "window_start": [
                datetime(2026, 1, 1, tzinfo=timezone.utc),
                datetime(2026, 1, 2, tzinfo=timezone.utc),
            ],
            "source": ["openaq", "open_meteo_air_quality"],
            "governorate": ["Cairo", "Cairo"],
            "metric": ["PM25", "pm2_5"],
            "average_value": [18.5, 20.0],
            "measurement_count": [3, 4],
        }
    )
    pq.write_table(table, tmp_path / "part-00000.parquet")

    frame = load_measurements(tmp_path)

    assert len(frame) == 1
    assert frame.iloc[0]["governorate"] == "Cairo"
    assert frame.iloc[0]["average_value"] == 18.5
