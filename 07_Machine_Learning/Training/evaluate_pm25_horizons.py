"""Research-only direct multi-horizon PM2.5 qualification; never publishes models or forecasts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from ml.training.train_pm25 import (
    FEATURE_COLUMNS,
    build_feature_frame,
    load_measurements,
    metrics,
)
from ml.training.training_gate import require_training_release

DEFAULT_HORIZONS = (1, 6, 12, 24, 48, 72, 120, 168)


def build_horizon_frame(features: pd.DataFrame, horizon_hours: int) -> pd.DataFrame:
    """Align each feature row with the exact future UTC target, never by row offset."""
    if horizon_hours < 1:
        raise ValueError("horizon_hours must be >= 1")
    required = {"window_start", "series", "target", "naive_prediction"}
    missing = required - set(features.columns)
    if missing:
        raise ValueError(f"Feature frame missing columns: {sorted(missing)}")

    actuals = features[["series", "window_start", "target"]].rename(
        columns={"window_start": "target_time_utc", "target": "future_target"}
    )
    origins = features.copy()
    origins["forecast_origin_utc"] = origins["window_start"] - np.timedelta64(1, "h")
    origins["target_time_utc"] = origins["forecast_origin_utc"] + np.timedelta64(horizon_hours, "h")
    aligned = origins.merge(
        actuals,
        on=["series", "target_time_utc"],
        how="inner",
        validate="many_to_one",
    )
    # The persistence baseline is the last actual observation available at origin.
    aligned["persistence_prediction"] = aligned["naive_prediction"]
    return aligned.sort_values(["forecast_origin_utc", "series"]).reset_index(drop=True)


def _chronological_horizon_split(frame: pd.DataFrame, train_fraction: float = 0.8):
    times = (
        frame["forecast_origin_utc"]
        .drop_duplicates()
        .sort_values()
        .reset_index(drop=True)
    )
    if len(times) < 2:
        return frame.iloc[0:0].copy(), frame.iloc[0:0].copy(), None
    cutoff = times.iloc[int(len(times) * train_fraction)]
    train = frame[
        (frame["forecast_origin_utc"] < cutoff) & (frame["target_time_utc"] < cutoff)
    ].copy()
    test = frame[frame["forecast_origin_utc"] >= cutoff].copy()
    return train, test, cutoff


def evaluate_horizon(
    features: pd.DataFrame,
    horizon_hours: int,
    *,
    min_train_rows: int = 100,
    min_test_rows: int = 30,
) -> dict:
    aligned = build_horizon_frame(features, horizon_hours)
    train, test, cutoff = _chronological_horizon_split(aligned)
    base = {
        "horizon_hours": int(horizon_hours),
        "aligned_rows": int(len(aligned)),
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "cutoff_utc": cutoff.isoformat() if cutoff is not None else None,
        "status": "insufficient_data",
    }
    if len(train) < min_train_rows or len(test) < min_test_rows:
        return base

    model = HistGradientBoostingRegressor(
        max_iter=300,
        learning_rate=0.05,
        max_leaf_nodes=15,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=42,
    )
    model.fit(train[FEATURE_COLUMNS], train["future_target"])
    predicted = model.predict(test[FEATURE_COLUMNS])
    actual = test["future_target"].to_numpy()
    persistence = test["persistence_prediction"].to_numpy()
    model_metrics = metrics(actual, predicted)
    baseline_metrics = metrics(actual, persistence)
    by_governorate = {}
    for name, group in test.assign(prediction=predicted).groupby("series"):
        by_governorate[str(name)] = {
            "rows": int(len(group)),
            "model": metrics(group["future_target"], group["prediction"]),
            "persistence": metrics(
                group["future_target"], group["persistence_prediction"]
            ),
        }
    base.update(
        {
            "status": "evaluated",
            "model": model_metrics,
            "persistence_baseline": baseline_metrics,
            "beats_persistence_mae_and_rmse": (
                model_metrics["mae"] < baseline_metrics["mae"]
                and model_metrics["rmse"] < baseline_metrics["rmse"]
            ),
            "evaluated_governorates": sorted(by_governorate),
            "by_governorate": by_governorate,
            "train_target_end_utc": train["target_time_utc"].max().isoformat(),
            "test_origin_start_utc": test["forecast_origin_utc"].min().isoformat(),
            "test_target_end_utc": test["target_time_utc"].max().isoformat(),
        }
    )
    return base


def run_research(gold_root=None, horizons=DEFAULT_HORIZONS) -> dict:
    measurements = load_measurements(gold_root)
    features = build_feature_frame(measurements)
    results = [evaluate_horizon(features, int(h)) for h in horizons]
    return {
        "experiment": "pm25_direct_multi_horizon_research_v1",
        "purpose": "offline qualification evidence only; not a production model or forecast",
        "target": "OpenAQ observed PM2.5 hourly average (ug/m3)",
        "forecast_origin_definition": "last observed hour before target_time_utc",
        "split_policy": (
            "global chronological origin cutoff; training labels must end before cutoff; "
            "test origins start at or after cutoff"
        ),
        "feature_policy": "existing lag/rolling features use only observations before origin",
        "missing_hour_policy": "no interpolation; targets align by exact UTC timestamp",
        "raw_observation_rows": int(len(measurements)),
        "feature_rows": int(len(features)),
        "horizons": results,
        "production_deployed": False,
        "forecast_published": False,
        "approval_status": "research_only_not_approved",
    }


def main():
    require_training_release("openaq_multi_horizon_evaluation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold-root", default=None)
    parser.add_argument(
        "--output-json",
        default="diagnostics/pm25_direct_multi_horizon_research.json",
    )
    args = parser.parse_args()
    report = run_research(args.gold_root)
    output = Path(args.output_json)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
