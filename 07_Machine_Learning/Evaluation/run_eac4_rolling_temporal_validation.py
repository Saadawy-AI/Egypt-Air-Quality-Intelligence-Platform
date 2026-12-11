"""Expanding-window temporal validation for approved EAC4 research models."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone

from ml.evaluation.evaluate_eac4_reanalysis_research import (
    DEFAULT_MANIFEST,
    ROOT,
    metric_bundle,
    seasonal_climatology_baseline,
    validate_release_binding,
)

WINDOWS = (
    ("2024_Q3", "2024-07-01", "2024-10-01"),
    ("2024_Q4", "2024-10-01", "2025-01-01"),
    ("2025_Q1", "2025-01-01", "2025-04-01"),
    ("2025_Q2", "2025-04-01", "2025-07-01"),
    ("2025_Q3_partial", "2025-07-01", "2025-09-13"),
    ("2025_Q4", "2025-09-13", "2026-01-01"),
)


def run_validation(manifest_path: Path = DEFAULT_MANIFEST) -> dict:
    manifest_path = manifest_path.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    snapshot_id = str(manifest["data_snapshot_id"])
    model_dir = (
        ROOT / "07_Machine_Learning/Models/research/eac4_reanalysis" / snapshot_id
    )
    binding = validate_release_binding(manifest_path, manifest, model_dir)
    parquet_path = (ROOT / manifest["outputs"]["parquet"]["path"]).resolve()
    data = pd.read_parquet(parquet_path)
    features = list(manifest["feature_columns"])
    required = {
        "pollutant",
        "value",
        "governorate_code",
        "governorate_name",
        "period",
        "period_start_date",
        *features,
    }
    missing = sorted(required - set(data.columns))
    if missing:
        raise ValueError(f"Rolling validation dataset missing columns: {missing}")
    if len(data) != int(manifest["outputs"]["parquet"]["rows"]):
        raise ValueError("Loaded row count differs from immutable manifest.")
    data = data.copy()
    data["period_start_date"] = pd.to_datetime(
        data["period_start_date"], errors="raise"
    ).dt.normalize()
    if not np.isfinite(data[features].to_numpy(dtype=float)).all():
        raise ValueError("Non-finite feature values found.")
    if data.duplicated(
        ["pollutant", "governorate_code", "period_start_date", "period"]
    ).any():
        raise ValueError("Duplicate pollutant/governorate/date/period grains found.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = model_dir / "rolling_temporal_validation" / f"run_{stamp}"
    output_dir.mkdir(parents=True, exist_ok=False)
    fold_rows, governorate_rows, prediction_frames, fold_records = [], [], [], []

    for pollutant in ("PM25", "PM10"):
        cohort = data.loc[data["pollutant"] == pollutant].copy()
        reference = joblib.load(binding["model_records"][pollutant]["model_path"])
        if type(reference).__name__ != "HistGradientBoostingRegressor":
            raise ValueError(f"Unexpected selected estimator for {pollutant}.")
        for fold, start_text, end_text in WINDOWS:
            start, end = pd.Timestamp(start_text), pd.Timestamp(end_text)
            train = cohort.loc[cohort["period_start_date"] < start].copy()
            test = cohort.loc[
                (cohort["period_start_date"] >= start)
                & (cohort["period_start_date"] < end)
            ].copy()
            if train.empty or test.empty:
                raise ValueError(f"Empty train/test partition: {pollutant}/{fold}.")
            if train["period_start_date"].max() >= test["period_start_date"].min():
                raise AssertionError("Temporal leakage detected.")
            if (
                test["period_start_date"].min() < start
                or test["period_start_date"].max() >= end
            ):
                raise AssertionError("Test rows outside declared fold bounds.")

            # Fixed selected estimator and hyperparameters; no tuning on these folds.
            model = clone(reference)
            model.fit(train[features], train["value"].astype(float))
            predicted = np.asarray(model.predict(test[features]), dtype=float)
            if len(predicted) != len(test) or not np.isfinite(predicted).all():
                raise ValueError(f"Invalid predictions: {pollutant}/{fold}.")
            baseline = seasonal_climatology_baseline(train, test)
            actual = test["value"].astype(float).to_numpy()
            model_metrics = metric_bundle(actual, predicted)
            baseline_metrics = metric_bundle(actual, baseline)
            fold_row = {
                "pollutant": pollutant,
                "fold": fold,
                "train_start": str(train["period_start_date"].min().date()),
                "train_end": str(train["period_start_date"].max().date()),
                "test_start": str(test["period_start_date"].min().date()),
                "test_end": str(test["period_start_date"].max().date()),
                "train_rows": int(len(train)),
                "test_rows": int(len(test)),
                "governorates_in_test": int(test["governorate_code"].nunique()),
                "model_mae": model_metrics["mae"],
                "model_rmse": model_metrics["rmse"],
                "model_r2": model_metrics["r2"],
                "model_bias": model_metrics["bias_pred_minus_actual"],
                "seasonal_baseline_mae": baseline_metrics["mae"],
                "seasonal_baseline_rmse": baseline_metrics["rmse"],
                "mae_gain_vs_seasonal_pct": 100.0
                * (1.0 - model_metrics["mae"] / baseline_metrics["mae"]),
                "rmse_gain_vs_seasonal_pct": 100.0
                * (1.0 - model_metrics["rmse"] / baseline_metrics["rmse"]),
                "beats_seasonal_baseline_on_both": bool(
                    model_metrics["mae"] < baseline_metrics["mae"]
                    and model_metrics["rmse"] < baseline_metrics["rmse"]
                ),
            }
            fold_rows.append(fold_row)
            fold_records.append(
                {
                    "pollutant": pollutant,
                    "fold": fold,
                    "train_rows": int(len(train)),
                    "test_rows": int(len(test)),
                    "train_end": fold_row["train_end"],
                    "test_start": fold_row["test_start"],
                    "test_end": fold_row["test_end"],
                }
            )

            scored = test[
                [
                    "governorate_code",
                    "governorate_name",
                    "period_start_date",
                    "period",
                    "value",
                ]
            ].copy()
            scored["pollutant"] = pollutant
            scored["fold"] = fold
            scored["prediction"] = predicted
            scored["seasonal_baseline_prediction"] = baseline
            scored["residual"] = predicted - actual
            prediction_frames.append(scored)
            for (gov_code, gov_name), group in scored.groupby(
                ["governorate_code", "governorate_name"], observed=True
            ):
                gm = metric_bundle(group["value"], group["prediction"])
                bm = metric_bundle(
                    group["value"], group["seasonal_baseline_prediction"]
                )
                governorate_rows.append(
                    {
                        "pollutant": pollutant,
                        "fold": fold,
                        "governorate_code": str(gov_code),
                        "governorate_name": str(gov_name).strip(),
                        "n": gm["n"],
                        "model_mae": gm["mae"],
                        "model_rmse": gm["rmse"],
                        "model_bias": gm["bias_pred_minus_actual"],
                        "seasonal_baseline_mae": bm["mae"],
                        "mae_gain_vs_seasonal_pct": (
                            100.0 * (1.0 - gm["mae"] / bm["mae"]) if bm["mae"] else None
                        ),
                    }
                )

    folds = pd.DataFrame(fold_rows)
    gov = pd.DataFrame(governorate_rows)
    predictions = pd.concat(prediction_frames, ignore_index=True)
    folds_path = output_dir / "rolling_fold_metrics.csv"
    gov_path = output_dir / "rolling_governorate_metrics.csv"
    predictions_path = output_dir / "rolling_predictions.csv"
    folds.to_csv(folds_path, index=False)
    gov.to_csv(gov_path, index=False)
    predictions.to_csv(predictions_path, index=False)

    summary = {
        "run_type": "expanding_window_temporal_validation_research_only",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_snapshot_id": snapshot_id,
        "manifest_sha256": binding["manifest_sha256"],
        "parquet_sha256": binding["parquet_sha256"],
        "target_semantics": manifest["target_semantics"],
        "operational_forecast_eligible": False,
        "point_in_time_features_verified": False,
        "forecast_vintage_status": manifest.get("forecast_vintage_status"),
        "model_policy": "Fixed selected HistGradientBoostingRegressor family and parameters; refit per fold; no fold-based tuning.",
        "folds": fold_records,
        "seasons_covered": ["autumn", "spring", "summer", "winter"],
        "pollutants": {},
        "limitations": [
            "CAMS EAC4 targets are modeled reanalysis, not ground-monitor observations.",
            "Historical issue-time availability of lagged predictors is unverified.",
            "These are retrospective temporal diagnostics, not forecast-vintage backtests.",
            "No independent station validation or operational eligibility is implied.",
        ],
        "artifacts": {
            "fold_metrics": str(folds_path),
            "governorate_metrics": str(gov_path),
            "predictions": str(predictions_path),
        },
    }
    for pollutant in ("PM25", "PM10"):
        subset = folds.loc[folds["pollutant"] == pollutant]
        summary["pollutants"][pollutant] = {
            "fold_count": int(len(subset)),
            "folds_beating_seasonal_baseline_on_both": int(
                subset["beats_seasonal_baseline_on_both"].sum()
            ),
            "all_folds_beat_seasonal_baseline_on_both": bool(
                subset["beats_seasonal_baseline_on_both"].all()
            ),
            "mean_fold_mae": float(subset["model_mae"].mean()),
            "median_fold_mae": float(subset["model_mae"].median()),
            "worst_fold_mae": float(subset["model_mae"].max()),
            "mean_fold_rmse": float(subset["model_rmse"].mean()),
            "fold_results": subset.to_dict("records"),
        }
    summary_path = output_dir / "rolling_validation_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    report_path = (
        ROOT / "docs/reports" / f"ML_EAC4_ROLLING_TEMPORAL_VALIDATION_{stamp}.md"
    )
    lines = [
        "# EAC4 Expanding-Window Temporal Validation",
        "",
        f"- Run: {stamp}",
        f"- Snapshot: {snapshot_id}",
        "- Fixed selected estimator refit per fold; no fold-based hyperparameter tuning.",
        "- Targets: CAMS EAC4 modeled reanalysis, not ground truth.",
        "- Operational eligibility: NOT QUALIFIED.",
        "",
        "## Fold results",
        "",
        "| Target | Fold | Train rows | Test rows | MAE | RMSE | R² | Bias | Seasonal MAE | MAE gain % |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in fold_rows:
        lines.append(
            f"| {r['pollutant']} | {r['fold']} | {r['train_rows']} | {r['test_rows']} | "
            f"{r['model_mae']:.4f} | {r['model_rmse']:.4f} | {r['model_r2']:.4f} | "
            f"{r['model_bias']:.4f} | {r['seasonal_baseline_mae']:.4f} | "
            f"{r['mae_gain_vs_seasonal_pct']:.2f}% |"
        )
    lines.extend(["", "## Fold-level conclusion", ""])
    for pollutant, stats in summary["pollutants"].items():
        lines.append(
            f"- {pollutant}: {stats['folds_beating_seasonal_baseline_on_both']}/"
            f"{stats['fold_count']} folds beat seasonal climatology on MAE and RMSE; "
            f"mean fold MAE {stats['mean_fold_mae']:.4f}; "
            f"worst fold MAE {stats['worst_fold_mae']:.4f}."
        )
    lines.extend(
        [
            "",
            "## Interpretation limits",
            "",
            "- These are retrospective expanding-window reanalysis experiments, not forecast-vintage backtests.",
            "- EAC4 targets are modeled values, not station observations.",
            "- Historical issue-time availability of lagged predictors remains unverified.",
            "- Results do not authorize registration, deployment, ML Gold publication, or scheduled inference.",
            "",
            "## Artifacts",
            "",
            f"- Summary: {summary_path}",
            f"- Fold metrics: {folds_path}",
            f"- Governorate metrics: {gov_path}",
            f"- Predictions: {predictions_path}",
        ]
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary["artifacts"]["report"] = str(report_path)
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def main() -> int:
    run_validation()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
