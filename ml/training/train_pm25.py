"""Train/evaluate a one-step-ahead model from lake-backed Gold observations."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from ml.training.training_gate import require_training_release

LAGS = (1, 2, 3, 6, 12, 24, 48, 168)
FEATURE_COLUMNS = [
    *(f"lag_{lag}" for lag in LAGS),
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


def load_measurements(gold_root=None):
    """Load PM2.5 observations from lake-backed Gold compatibility products."""
    root = Path(
        gold_root
        or os.getenv("ML_GOLD_DATA_DIR")
        or "/opt/project-data/gold/hourly_measurements_v4"
    )
    if not root.exists():
        raise RuntimeError(
            f"Lake-backed Gold PM2.5 data directory does not exist: {root}"
        )

    parquet_files = sorted(root.rglob("*.parquet"))
    if not parquet_files:
        raise RuntimeError(f"No Gold Parquet files found under: {root}")

    frame = ds.dataset(parquet_files, format="parquet").to_table().to_pandas()
    required = {"window_start", "governorate", "metric", "average_value"}
    missing = required - set(frame.columns)
    if missing:
        raise RuntimeError(f"Gold training data is missing columns: {sorted(missing)}")

    frame = frame[
        (frame["source"].fillna("") == "openaq")
        & (frame["metric"].fillna("").str.upper().isin(["PM25", "PM2.5"]))
        & (frame["governorate"].fillna("Unknown") != "Unknown")
    ].copy()
    frame = frame.rename(columns={"average_value": "average_value"})
    if "measurement_count" not in frame:
        frame["measurement_count"] = 1
    if frame.empty:
        raise RuntimeError("No actual OpenAQ PM2.5 observations are available.")
    frame["window_start"] = pd.to_datetime(frame["window_start"], utc=True)
    frame["average_value"] = pd.to_numeric(frame["average_value"], errors="coerce")
    frame["measurement_count"] = pd.to_numeric(
        frame["measurement_count"], errors="coerce"
    )
    frame["governorate"] = frame["governorate"].fillna("Unknown")
    frame = frame.dropna(subset=["window_start", "average_value", "measurement_count"])
    return frame[frame["average_value"] >= 0].sort_values(
        ["governorate", "window_start"]
    )


def build_series_features(series_frame, series_code=None):
    """Create lags/rolling statistics using only observations before target time."""
    # series_code is accepted for backward compatibility but intentionally not
    # used as a numeric feature: governorate IDs are nominal, not ordinal.
    series_frame = (
        series_frame.sort_values("window_start")
        .drop_duplicates("window_start", keep="last")
        .set_index("window_start")
    )
    index = pd.date_range(
        series_frame.index.min().floor("h"),
        series_frame.index.max().floor("h"),
        freq="h",
        tz="UTC",
    )
    hourly = series_frame.reindex(index)
    target = hourly["average_value"]
    features = pd.DataFrame(index=index)

    for lag in LAGS:
        features[f"lag_{lag}"] = target.shift(lag)

    prior = target.shift(1)
    features["rolling_mean_24"] = prior.rolling(24, min_periods=18).mean()
    features["rolling_std_24"] = prior.rolling(24, min_periods=18).std()
    features["rolling_mean_168"] = prior.rolling(168, min_periods=120).mean()

    hour, weekday, month = index.hour, index.dayofweek, index.month - 1
    features["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    features["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    features["weekday_sin"] = np.sin(2 * np.pi * weekday / 7)
    features["weekday_cos"] = np.cos(2 * np.pi * weekday / 7)
    features["month_sin"] = np.sin(2 * np.pi * month / 12)
    features["month_cos"] = np.cos(2 * np.pi * month / 12)

    result = features.copy()
    result["target"] = target
    result["naive_prediction"] = features["lag_1"]
    result = result.replace([np.inf, -np.inf], np.nan).dropna(
        subset=FEATURE_COLUMNS + ["target", "naive_prediction"]
    )
    result["series"] = str(series_frame["governorate"].iloc[0])
    result.index.name = "window_start"
    return result.reset_index()


def build_feature_frame(measurements):
    names = sorted(measurements["governorate"].unique())
    frames = [
        build_series_features(measurements[measurements["governorate"] == name])
        for name in names
    ]
    frames = [frame for frame in frames if not frame.empty]
    if not frames:
        raise RuntimeError("Insufficient contiguous history for lag features.")
    return pd.concat(frames, ignore_index=True).sort_values(["window_start", "series"])


def chronological_split(frame, train_fraction=0.8):
    if not 0.5 <= train_fraction < 1.0:
        raise ValueError("train_fraction must be between 0.5 and 1.0.")
    ordered = frame.sort_values(["window_start", "series"]).reset_index(drop=True)
    # Choose the cutoff from unique timestamps, not row count, so governorates
    # with denser histories cannot dominate the temporal boundary.
    timestamps = (
        ordered["window_start"].drop_duplicates().sort_values().reset_index(drop=True)
    )
    split = int(len(timestamps) * train_fraction)
    if split < 1 or len(timestamps) - split < 1:
        raise RuntimeError("Not enough unique timestamps for chronological evaluation.")
    cutoff = timestamps.iloc[split]
    train = ordered[ordered["window_start"] < cutoff].copy()
    test = ordered[ordered["window_start"] >= cutoff].copy()
    train_series = set(train["series"].unique())
    test_series = set(test["series"].unique())
    evaluated_series = sorted(train_series.intersection(test_series))
    if not evaluated_series:
        raise RuntimeError(
            "No governorates have observations on both sides of the chronological cutoff."
        )
    # Keep all pre-cutoff observations for model fitting, including sparse
    # governorates that have no recent holdout rows. Evaluate only series with
    # genuine observations on both sides of the global temporal boundary.
    test = test[test["series"].isin(evaluated_series)].copy()
    if len(train) < 100 or len(test) < 30:
        raise RuntimeError(
            "Not enough rows for chronological train/test evaluation after "
            "restricting holdout to governorates with coverage on both sides."
        )
    return train, test


def evaluate_data_freshness(latest_feature_at, max_age_days=30, now=None):
    """Require recent usable feature rows before a model can qualify for review."""
    if latest_feature_at.tzinfo is None:
        latest_feature_at = latest_feature_at.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    age_seconds = (now - latest_feature_at).total_seconds()
    return {
        "latest_feature_at": latest_feature_at.isoformat(),
        "data_age_days": round(age_seconds / 86400, 2),
        "max_data_age_days": int(max_age_days),
        "data_freshness_gate_passed": 0 <= age_seconds <= int(max_age_days) * 86400,
    }


def metrics(actual, predicted):
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(mean_squared_error(actual, predicted) ** 0.5),
        "r2": float(r2_score(actual, predicted)),
    }


def train_and_evaluate(frame):
    train, test = chronological_split(frame)
    model = HistGradientBoostingRegressor(
        max_iter=300,
        learning_rate=0.05,
        max_leaf_nodes=15,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=42,
    )
    model.fit(train[FEATURE_COLUMNS], train["target"])
    predicted = model.predict(test[FEATURE_COLUMNS])
    baseline = test["naive_prediction"].to_numpy()
    model_metrics = metrics(test["target"], predicted)
    baseline_metrics = metrics(test["target"], baseline)
    baseline_gate_passed = (
        model_metrics["mae"] < baseline_metrics["mae"]
        and model_metrics["rmse"] < baseline_metrics["rmse"]
    )
    freshness = evaluate_data_freshness(
        pd.to_datetime(test["window_start"].max(), utc=True).to_pydatetime(),
        max_age_days=int(os.getenv("ML_MAX_DATA_AGE_DAYS", "30")),
    )
    return model, {
        "model": model_metrics,
        "naive_persistence_baseline": baseline_metrics,
        "baseline_gate_passed": baseline_gate_passed,
        "candidate_gate_passed": baseline_gate_passed
        and freshness["data_freshness_gate_passed"],
        **freshness,
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "train_start": train["window_start"].min().isoformat(),
        "train_end": train["window_start"].max().isoformat(),
        "test_start": test["window_start"].min().isoformat(),
        "test_end": test["window_start"].max().isoformat(),
        "training_series": sorted(train["series"].unique().tolist()),
        "evaluated_series": sorted(test["series"].unique().tolist()),
        "holdout_excluded_series": sorted(
            set(frame["series"].unique()) - set(test["series"].unique())
        ),
    }


def main():
    require_training_release("openaq_hourly_observation")
    measurements = load_measurements()
    features = build_feature_frame(measurements)
    model, evaluation = train_and_evaluate(features)

    output = Path(os.getenv("ML_OUTPUT_DIR", "/opt/project-models/pm25"))
    output.mkdir(parents=True, exist_ok=True)
    model_path = output / "pm25_hgb_v2.joblib"
    metadata_path = output / "pm25_hgb_v2.json"
    temp_model = output / ".pm25_hgb_v2.joblib.tmp"
    temp_metadata = output / ".pm25_hgb_v2.json.tmp"

    joblib.dump(model, temp_model)
    metadata = {
        "model_version": "pm25_hgb_v2",
        "model_class": "HistGradientBoostingRegressor",
        "target": "actual OpenAQ hourly PM2.5 average (µg/m³)",
        "source_filter": "source_name='openaq' AND metric_name='pm25' AND governorate_name<>'Unknown'",
        "geographic_scope": {
            "governorates_in_training": evaluation["training_series"],
            "governorates_in_holdout_evaluation": evaluation["evaluated_series"],
            "governorates_excluded_from_holdout": evaluation["holdout_excluded_series"],
            "coverage_note": (
                "Holdout metrics cover only governorates with observations on both "
                "sides of the global chronological cutoff; no nationwide performance claim."
            ),
        },
        "unknown_governorate_rows_excluded": True,
        "forecast_rows_excluded": True,
        "prediction_horizon": "one-hour-ahead rolling evaluation",
        "feature_columns": FEATURE_COLUMNS,
        "raw_rows": int(len(measurements)),
        "feature_rows": int(len(features)),
        "first_observation_at": measurements["window_start"].min().isoformat(),
        "latest_observation_at": measurements["window_start"].max().isoformat(),
        "gaps_reindexed_without_interpolation": True,
        "production_deployed": False,
        "candidate_status": (
            "qualified_for_review"
            if evaluation["candidate_gate_passed"]
            else "not_qualified_review_gate_failed"
        ),
        "evaluation": evaluation,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    temp_metadata.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    temp_model.replace(model_path)
    temp_metadata.replace(metadata_path)
    print(
        json.dumps(
            {
                "raw_rows": int(len(measurements)),
                "feature_rows": int(len(features)),
                "model_path": str(model_path),
                "metadata_path": str(metadata_path),
                "evaluation": evaluation,
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
