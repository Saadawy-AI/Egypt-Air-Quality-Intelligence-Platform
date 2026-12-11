"""Research-only evaluation and diagnostic pipeline for EAC4 reanalysis models.

Evaluates already-trained artifacts on the locked chronological test split.
Does not train, register, publish, deploy, or schedule inference.
CAMS EAC4 targets are modeled reanalysis values, not ground-monitor truth.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

import sys

ROOT = Path(__file__).resolve().parents[2]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
DEFAULT_MANIFEST = (
    ROOT
    / "data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/manifest.json"
)
EXPECTED_TARGET_SEMANTICS = "modeled_reanalysis_value"
MAX_PERSISTENCE_GAP_HOURS = 12.0
SEASON_BY_MONTH = {
    12: "winter",
    1: "winter",
    2: "winter",
    3: "spring",
    4: "spring",
    5: "spring",
    6: "summer",
    7: "summer",
    8: "summer",
    9: "autumn",
    10: "autumn",
    11: "autumn",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def metric_bundle(
    actual: pd.Series | np.ndarray, predicted: pd.Series | np.ndarray
) -> dict:
    actual_array = np.asarray(actual, dtype=float)
    predicted_array = np.asarray(predicted, dtype=float)
    valid = np.isfinite(actual_array) & np.isfinite(predicted_array)
    actual_array = actual_array[valid]
    predicted_array = predicted_array[valid]
    if not len(actual_array):
        return {
            "n": 0,
            "mae": None,
            "rmse": None,
            "r2": None,
            "bias_pred_minus_actual": None,
            "median_absolute_error": None,
            "p90_absolute_error": None,
        }
    residual = predicted_array - actual_array
    absolute = np.abs(residual)
    return {
        "n": int(len(actual_array)),
        "mae": float(mean_absolute_error(actual_array, predicted_array)),
        "rmse": float(mean_squared_error(actual_array, predicted_array) ** 0.5),
        "r2": float(r2_score(actual_array, predicted_array))
        if len(actual_array) > 1
        else None,
        "bias_pred_minus_actual": float(np.mean(residual)),
        "median_absolute_error": float(np.median(absolute)),
        "p90_absolute_error": float(np.quantile(absolute, 0.90)),
    }


def season_from_dates(values: pd.Series) -> pd.Series:
    dates = pd.to_datetime(values, errors="raise")
    return dates.dt.month.map(SEASON_BY_MONTH)


def seasonal_climatology_baseline(
    train_validation: pd.DataFrame,
    evaluation: pd.DataFrame,
) -> np.ndarray:
    """Fit governorate × season × period means, with broader fallback levels."""
    fitted = train_validation.copy()
    scored = evaluation.copy()
    fitted["season"] = season_from_dates(fitted["period_start_date"])
    scored["season"] = season_from_dates(scored["period_start_date"])
    global_mean = float(fitted["value"].mean())
    gov_period = fitted.groupby(["governorate_code", "period"], observed=True)[
        "value"
    ].mean()
    gov_season_period = fitted.groupby(
        ["governorate_code", "season", "period"], observed=True
    )["value"].mean()
    predictions: list[float] = []
    for row in scored.itertuples(index=False):
        key = (row.governorate_code, row.season, row.period)
        broad_key = (row.governorate_code, row.period)
        value = gov_season_period.get(key)
        if pd.isna(value):
            value = gov_period.get(broad_key, global_mean)
        predictions.append(float(value))
    return np.asarray(predictions, dtype=float)


def persistence_baseline(
    cohort: pd.DataFrame,
    evaluation_split: str = "test",
    *,
    max_gap_hours: float = MAX_PERSISTENCE_GAP_HOURS,
) -> pd.DataFrame:
    """One-step previous-target comparator, shifted within governorate.

    Retrospective comparator only: previous EAC4 target availability at a real
    forecast issue time is not established by this calculation.
    """
    ordered = cohort.copy().reset_index(drop=True)
    ordered["_row_id"] = np.arange(len(ordered), dtype=int)
    ordered["period_start_utc"] = pd.to_datetime(
        ordered["period_start_utc"], utc=True, errors="raise"
    )
    ordered = ordered.sort_values(["governorate_code", "period_start_utc", "_row_id"])
    grouped = ordered.groupby("governorate_code", sort=False, observed=True)
    ordered["persistence_prediction"] = grouped["value"].shift(1)
    ordered["previous_timestamp"] = grouped["period_start_utc"].shift(1)
    ordered["persistence_gap_hours"] = (
        ordered["period_start_utc"] - ordered["previous_timestamp"]
    ).dt.total_seconds() / 3600.0
    invalid_gap = (
        ordered["persistence_gap_hours"].isna()
        | (ordered["persistence_gap_hours"] <= 0)
        | (ordered["persistence_gap_hours"] > max_gap_hours)
    )
    ordered.loc[invalid_gap, "persistence_prediction"] = np.nan
    result = ordered.loc[
        ordered["dataset_split"] == evaluation_split,
        ["_row_id", "persistence_prediction", "persistence_gap_hours"],
    ].sort_values("_row_id")
    return result.reset_index(drop=True)


def feature_family(feature: str) -> str:
    if feature.startswith("lag"):
        return "lagged_meteorology"
    if feature.startswith("governorate_"):
        return "governorate_indicator"
    return "calendar_period"


def feature_distribution_shift(
    train: pd.DataFrame,
    test: pd.DataFrame,
    feature_columns: list[str],
) -> pd.DataFrame:
    rows = []
    for feature in feature_columns:
        train_values = train[feature].astype(float)
        test_values = test[feature].astype(float)
        train_mean = float(train_values.mean())
        test_mean = float(test_values.mean())
        train_std = float(train_values.std(ddof=0))
        test_std = float(test_values.std(ddof=0))
        pooled_scale = ((train_std**2 + test_std**2) / 2.0) ** 0.5
        rows.append(
            {
                "feature": feature,
                "feature_family": feature_family(feature),
                "train_mean": train_mean,
                "test_mean": test_mean,
                "train_std": train_std,
                "test_std": test_std,
                "standardized_mean_difference": (
                    (test_mean - train_mean) / pooled_scale
                    if pooled_scale > 0
                    else None
                ),
            }
        )
    result = pd.DataFrame(rows)
    result["_abs_shift"] = result["standardized_mean_difference"].abs()
    return result.sort_values("_abs_shift", ascending=False, na_position="last").drop(
        columns="_abs_shift"
    )


def grouped_diagnostics(frame: pd.DataFrame, *, pollutant: str) -> pd.DataFrame:
    """Return grouped model and baseline metrics without hiding small cohorts."""
    scored = frame.copy()
    scored["season"] = season_from_dates(scored["period_start_date"])
    dates = pd.to_datetime(scored["period_start_date"], errors="raise")
    scored["year_quarter"] = dates.dt.to_period("Q").astype(str)
    scored["governorate_season"] = (
        scored["governorate_name"].astype(str).str.strip()
        + " | "
        + scored["season"].astype(str)
    )
    dimensions = {
        "governorate": ["governorate_code", "governorate_name"],
        "season": ["season"],
        "period": ["period"],
        "year_quarter": ["year_quarter"],
        "governorate_season": ["governorate_code", "governorate_season"],
    }
    rows: list[dict[str, Any]] = []
    for dimension, columns in dimensions.items():
        for keys, group in scored.groupby(columns, dropna=False, observed=True):
            if not isinstance(keys, tuple):
                keys = (keys,)
            model_metrics = metric_bundle(group["value"], group["prediction"])
            climatology_metrics = metric_bundle(
                group["value"], group["climatology_prediction"]
            )
            seasonal_metrics = metric_bundle(
                group["value"], group["seasonal_climatology_prediction"]
            )
            rows.append(
                {
                    "pollutant": pollutant,
                    "dimension": dimension,
                    "group": " | ".join(str(value) for value in keys),
                    "n": model_metrics["n"],
                    "model_mae": model_metrics["mae"],
                    "model_rmse": model_metrics["rmse"],
                    "model_r2": model_metrics["r2"],
                    "model_bias": model_metrics["bias_pred_minus_actual"],
                    "climatology_mae": climatology_metrics["mae"],
                    "seasonal_climatology_mae": seasonal_metrics["mae"],
                    "persistence_coverage": float(
                        group["persistence_prediction"].notna().mean()
                    ),
                    "persistence_mae": metric_bundle(
                        group["value"], group["persistence_prediction"]
                    )["mae"],
                }
            )
    return pd.DataFrame(rows)


def validate_release_binding(
    manifest_path: Path,
    manifest: dict,
    model_directory: Path,
    pollutants: tuple[str, ...] = ("PM25", "PM10"),
) -> dict:
    """Fail closed unless trained artifacts match the approved immutable snapshot."""
    actual_manifest_sha = sha256_file(manifest_path)
    snapshot_id = manifest.get("data_snapshot_id")
    if not snapshot_id:
        raise ValueError("Dataset manifest has no data_snapshot_id.")
    if manifest.get("target_semantics") != EXPECTED_TARGET_SEMANTICS:
        raise ValueError("Only modeled EAC4 reanalysis targets are accepted.")
    if manifest.get("training_approved") is not True:
        raise ValueError("Dataset manifest is not approved for research training.")
    if manifest.get("operational_forecast_eligible") is not False:
        raise ValueError(
            "Research evaluator requires operational_forecast_eligible=false."
        )
    parquet = manifest.get("outputs", {}).get("parquet", {})
    parquet_path = (ROOT / parquet.get("path", "")).resolve()
    if not parquet_path.is_file():
        raise FileNotFoundError(f"Approved feature Parquet is missing: {parquet_path}")
    parquet_sha = sha256_file(parquet_path)
    if parquet.get("sha256") != parquet_sha:
        raise ValueError("Feature Parquet SHA-256 differs from dataset manifest.")
    if int(parquet.get("rows", -1)) <= 0:
        raise ValueError("Dataset manifest has an invalid Parquet row count.")

    model_records = {}
    for pollutant in pollutants:
        metadata_path = model_directory / f"eac4_{pollutant.lower()}_research.json"
        artifact_path = model_directory / f"eac4_{pollutant.lower()}_research.joblib"
        if not metadata_path.is_file() or not artifact_path.is_file():
            raise FileNotFoundError(f"Research model artifact missing for {pollutant}.")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("data_snapshot_id") != snapshot_id:
            raise ValueError(f"{pollutant} model snapshot ID differs from manifest.")
        if metadata.get("dataset_manifest_sha256") != actual_manifest_sha:
            raise ValueError(
                f"{pollutant} model was trained against different manifest bytes."
            )
        if metadata.get("feature_columns") != manifest.get("feature_columns"):
            raise ValueError(f"{pollutant} feature order differs from manifest.")
        if metadata.get("target_semantics") != EXPECTED_TARGET_SEMANTICS:
            raise ValueError(f"{pollutant} target semantics are not EAC4 reanalysis.")
        if metadata.get("candidate_status") != "research_only_not_production_approved":
            raise ValueError(f"{pollutant} model is not marked research-only.")
        if metadata.get("production_deployed") is not False:
            raise ValueError(
                f"{pollutant} model unexpectedly declares production deployment."
            )
        model_records[pollutant] = {
            "metadata_path": str(metadata_path),
            "model_path": str(artifact_path),
            "metadata_sha256": sha256_file(metadata_path),
            "model_sha256": sha256_file(artifact_path),
            "metadata": metadata,
        }
    return {
        "manifest_sha256": actual_manifest_sha,
        "parquet_sha256": parquet_sha,
        "snapshot_id": snapshot_id,
        "model_records": model_records,
    }


def _plot_diagnostics(
    frame: pd.DataFrame, pollutant: str, output_dir: Path
) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    paths = []
    residual = frame["prediction"].to_numpy(dtype=float) - frame["value"].to_numpy(
        dtype=float
    )
    fig, axis = plt.subplots(figsize=(8, 5))
    axis.hist(residual, bins=45)
    axis.axvline(0.0, linestyle="--")
    axis.set_title(f"{pollutant}: held-out residual distribution")
    axis.set_xlabel("Prediction − EAC4 target (µg/m³)")
    axis.set_ylabel("Rows")
    fig.tight_layout()
    residual_path = output_dir / f"{pollutant.lower()}_residual_distribution.png"
    fig.savefig(residual_path, dpi=140)
    plt.close(fig)
    paths.append(str(residual_path))

    fig, axis = plt.subplots(figsize=(6, 6))
    axis.scatter(frame["value"], frame["prediction"], alpha=0.35, s=12)
    limits = [
        float(min(frame["value"].min(), frame["prediction"].min())),
        float(max(frame["value"].max(), frame["prediction"].max())),
    ]
    axis.plot(limits, limits, linestyle="--")
    axis.set_xlim(limits)
    axis.set_ylim(limits)
    axis.set_title(f"{pollutant}: actual vs predicted (held-out test)")
    axis.set_xlabel("EAC4 target (µg/m³)")
    axis.set_ylabel("Model prediction (µg/m³)")
    fig.tight_layout()
    scatter_path = output_dir / f"{pollutant.lower()}_actual_vs_predicted.png"
    fig.savefig(scatter_path, dpi=140)
    plt.close(fig)
    paths.append(str(scatter_path))
    return paths


def _climatology_baseline(train: pd.DataFrame, evaluation: pd.DataFrame) -> np.ndarray:
    global_mean = float(train["value"].mean())
    means = train.groupby(["governorate_code", "period"], observed=True)["value"].mean()
    keys = list(zip(evaluation["governorate_code"], evaluation["period"]))
    return np.asarray([float(means.get(key, global_mean)) for key in keys], dtype=float)


def evaluate(
    manifest_path: Path = DEFAULT_MANIFEST,
    *,
    output_dir: Path | None = None,
    run_permutation: bool = True,
    permutation_repeats: int = 3,
) -> dict:
    manifest_path = manifest_path.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    snapshot_id = str(manifest["data_snapshot_id"])
    model_directory = (
        ROOT / "07_Machine_Learning/Models/research/eac4_reanalysis" / snapshot_id
    )
    binding = validate_release_binding(manifest_path, manifest, model_directory)

    parquet_path = (ROOT / manifest["outputs"]["parquet"]["path"]).resolve()
    data = pd.read_parquet(parquet_path)
    feature_columns = list(manifest["feature_columns"])
    required_columns = {
        "pollutant",
        "dataset_split",
        "value",
        "governorate_code",
        "governorate_name",
        "period",
        "period_start_date",
        "period_start_utc",
        "year",
        *feature_columns,
    }
    missing = sorted(required_columns - set(data.columns))
    if missing:
        raise ValueError(f"Feature candidate missing required columns: {missing}")
    if len(data) != int(manifest["outputs"]["parquet"]["rows"]):
        raise ValueError("Loaded row count differs from immutable manifest.")
    if set(data["dataset_split"].unique()) != {"train", "validation", "test"}:
        raise ValueError(
            "Dataset must contain exactly train, validation and test splits."
        )
    if data.duplicated(["pollutant", "governorate_code", "period_start_utc"]).any():
        raise ValueError("Duplicate pollutant/governorate/time grains found.")

    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if output_dir is None:
        output_dir = model_directory / "diagnostics" / f"run_{run_stamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    overall: dict[str, Any] = {}
    output_files: dict[str, list[str]] = {"plots": []}
    group_frames = []
    prediction_frames = []
    importance_frames = []
    shift_frames = []

    for pollutant in ("PM25", "PM10"):
        cohort = data.loc[data["pollutant"] == pollutant].copy()
        train = cohort.loc[cohort["dataset_split"] == "train"].copy()
        validation = cohort.loc[cohort["dataset_split"] == "validation"].copy()
        test = cohort.loc[cohort["dataset_split"] == "test"].copy()
        if min(len(train), len(validation), len(test)) == 0:
            raise ValueError(f"Missing chronological split for {pollutant}.")
        train_validation = pd.concat([train, validation], ignore_index=True)
        record = binding["model_records"][pollutant]
        model = joblib.load(record["model_path"])
        metadata = record["metadata"]
        X_test = test[feature_columns]
        y_test = test["value"].astype(float)
        predictions = np.asarray(model.predict(X_test), dtype=float)
        if len(predictions) != len(test) or not np.isfinite(predictions).all():
            raise ValueError(f"{pollutant} model generated invalid predictions.")

        climatology = _climatology_baseline(train_validation, test)
        seasonal = seasonal_climatology_baseline(train_validation, test)
        persistence = persistence_baseline(cohort)
        if len(persistence) != len(test):
            raise ValueError(f"{pollutant} persistence baseline alignment failed.")

        scored = (
            test[
                [
                    "governorate_code",
                    "governorate_name",
                    "period_start_date",
                    "period_start_utc",
                    "period",
                    "year",
                    "value",
                ]
            ]
            .copy()
            .reset_index(drop=True)
        )
        scored["pollutant"] = pollutant
        scored["prediction"] = predictions
        scored["climatology_prediction"] = climatology
        scored["seasonal_climatology_prediction"] = seasonal
        scored["persistence_prediction"] = persistence["persistence_prediction"]
        scored["persistence_gap_hours"] = persistence["persistence_gap_hours"]
        scored["residual"] = scored["prediction"] - scored["value"]
        scored["absolute_error"] = scored["residual"].abs()
        prediction_frames.append(scored)

        model_metrics = metric_bundle(y_test, predictions)
        climatology_metrics = metric_bundle(y_test, climatology)
        seasonal_metrics = metric_bundle(y_test, seasonal)
        persistence_metrics = metric_bundle(y_test, scored["persistence_prediction"])
        persisted_coverage = float(scored["persistence_prediction"].notna().mean())
        stored_metrics = metadata["test_metrics"]
        for metric in ("mae", "rmse", "r2"):
            if not np.isclose(
                model_metrics[metric],
                float(stored_metrics[metric]),
                rtol=1e-6,
                atol=1e-6,
            ):
                raise ValueError(
                    f"{pollutant} test {metric} does not reproduce stored training "
                    "metrics; check model and dataset integrity."
                )

        residual_quantiles = {
            f"residual_p{percentile}": float(
                np.quantile(scored["residual"].to_numpy(), percentile / 100.0)
            )
            for percentile in (5, 25, 50, 75, 95)
        }
        overall[pollutant] = {
            "test_rows": int(len(test)),
            "model": model_metrics,
            "governorate_period_climatology": climatology_metrics,
            "governorate_season_period_climatology": seasonal_metrics,
            "one_step_persistence": {
                **persistence_metrics,
                "coverage_ratio": persisted_coverage,
                "median_gap_hours": (
                    float(scored["persistence_gap_hours"].dropna().median())
                    if scored["persistence_gap_hours"].notna().any()
                    else None
                ),
                "max_gap_hours": MAX_PERSISTENCE_GAP_HOURS,
            },
            "mae_improvement_vs_climatology_pct": float(
                100.0 * (1 - model_metrics["mae"] / climatology_metrics["mae"])
            ),
            "rmse_improvement_vs_climatology_pct": float(
                100.0 * (1 - model_metrics["rmse"] / climatology_metrics["rmse"])
            ),
            "empirical_test_residual_quantiles_ug_m3": residual_quantiles,
            "stored_training_metrics_reproduced": True,
            "test_baseline_gate_passed": bool(
                model_metrics["mae"] < climatology_metrics["mae"]
                and model_metrics["rmse"] < climatology_metrics["rmse"]
            ),
        }

        group_frames.append(grouped_diagnostics(scored, pollutant=pollutant))
        shifts = feature_distribution_shift(train, test, feature_columns)
        shifts.insert(0, "pollutant", pollutant)
        shift_frames.append(shifts)

        if run_permutation:
            sample_rows = min(2000, len(X_test))
            importance = permutation_importance(
                model,
                X_test,
                y_test,
                scoring="neg_root_mean_squared_error",
                n_repeats=permutation_repeats,
                random_state=42,
                n_jobs=1,
                max_samples=sample_rows,
            )
            importance_frames.append(
                pd.DataFrame(
                    {
                        "pollutant": pollutant,
                        "feature": feature_columns,
                        "feature_family": [
                            feature_family(item) for item in feature_columns
                        ],
                        "importance_mean_rmse_increase": importance.importances_mean,
                        "importance_std": importance.importances_std,
                        "permutation_repeats": permutation_repeats,
                        "evaluation_sample_rows": sample_rows,
                    }
                ).sort_values("importance_mean_rmse_increase", ascending=False)
            )

        output_files["plots"].extend(_plot_diagnostics(scored, pollutant, output_dir))

    predictions_path = output_dir / "heldout_test_predictions.csv"
    groups_path = output_dir / "grouped_diagnostics.csv"
    shifts_path = output_dir / "feature_distribution_shift.csv"
    summary_path = output_dir / "evaluation_summary.json"
    predictions_all = pd.concat(prediction_frames, ignore_index=True)
    groups_all = pd.concat(group_frames, ignore_index=True)
    shifts_all = pd.concat(shift_frames, ignore_index=True)
    predictions_all.to_csv(predictions_path, index=False)
    groups_all.to_csv(groups_path, index=False)
    shifts_all.to_csv(shifts_path, index=False)
    output_files.update(
        {
            "heldout_test_predictions": [str(predictions_path)],
            "grouped_diagnostics": [str(groups_path)],
            "feature_distribution_shift": [str(shifts_path)],
        }
    )
    importance_all = (
        pd.concat(importance_frames, ignore_index=True)
        if importance_frames
        else pd.DataFrame()
    )
    if importance_frames:
        importance_path = output_dir / "permutation_feature_importance.csv"
        importance_all.to_csv(importance_path, index=False)
        output_files["permutation_feature_importance"] = [str(importance_path)]

    test_dates = pd.to_datetime(predictions_all["period_start_date"], errors="raise")
    observed_seasons = sorted(
        season_from_dates(predictions_all["period_start_date"]).unique()
    )
    all_seasons = ["winter", "spring", "summer", "autumn"]
    temporal_coverage = {
        "start_date": str(test_dates.min().date()),
        "end_date": str(test_dates.max().date()),
        "years": sorted(int(value) for value in test_dates.dt.year.unique()),
        "quarters": sorted(test_dates.dt.to_period("Q").astype(str).unique()),
        "seasons_observed": observed_seasons,
        "seasons_not_represented": [
            season for season in all_seasons if season not in observed_seasons
        ],
    }
    governorate_groups = groups_all.loc[groups_all["dimension"] == "governorate"]
    weak_governorates = {}
    for pollutant in ("PM25", "PM10"):
        pollutant_groups = governorate_groups.loc[
            governorate_groups["pollutant"] == pollutant
        ]
        weak_governorates[pollutant] = {
            "highest_mae": pollutant_groups.nlargest(5, "model_mae")[
                ["group", "n", "model_mae", "model_bias"]
            ].to_dict("records"),
            "strongest_underprediction": pollutant_groups.nsmallest(5, "model_bias")[
                ["group", "n", "model_mae", "model_bias"]
            ].to_dict("records"),
        }
    seasonal_groups = groups_all.loc[groups_all["dimension"] == "season"]
    quarterly_groups = groups_all.loc[groups_all["dimension"] == "year_quarter"]
    top_features = {}
    if importance_frames:
        for pollutant in ("PM25", "PM10"):
            top_features[pollutant] = (
                importance_all.loc[importance_all["pollutant"] == pollutant]
                .head(8)[["feature", "feature_family", "importance_mean_rmse_increase"]]
                .to_dict("records")
            )
    shift_leaders = {}
    for pollutant in ("PM25", "PM10"):
        shift_leaders[pollutant] = (
            shifts_all.loc[shifts_all["pollutant"] == pollutant]
            .head(8)[["feature", "feature_family", "standardized_mean_difference"]]
            .to_dict("records")
        )

    summary = {
        "evaluation_type": "retrospective_eac4_reanalysis_research_only",
        "status": "RESEARCH_DIAGNOSTICS_COMPLETE",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_id": snapshot_id,
        "dataset_manifest_path": str(manifest_path),
        "dataset_manifest_sha256": binding["manifest_sha256"],
        "feature_parquet_sha256": binding["parquet_sha256"],
        "target_semantics": EXPECTED_TARGET_SEMANTICS,
        "point_in_time_features_verified": manifest.get(
            "point_in_time_features_verified"
        ),
        "forecast_vintage_status": manifest.get("forecast_vintage_status"),
        "operational_forecast_eligible": False,
        "production_deployed": False,
        "model_registry_written": False,
        "ml_gold_published": False,
        "inference_scheduled": False,
        "permutation_importance_is_descriptive_not_feature_selection": True,
        "prediction_intervals_calibrated": False,
        "uncertainty_note": (
            "Residual quantiles are descriptive held-out test diagnostics, not calibrated "
            "prediction intervals. The split has no independent calibration partition."
        ),
        "persistence_note": (
            "One-step persistence uses the previous observed EAC4 target in the same "
            "governorate only when the timestamp gap is at most 12 hours. It is a "
            "retrospective comparator and does not prove issue-time availability."
        ),
        "limitations": [
            "CAMS EAC4 labels are modeled reanalysis values, not ground-monitor truth.",
            "Historical point-in-time availability of lagged predictors is unverified.",
            "No independent station-observation validation is implied.",
            "This evaluation does not qualify an operational forecast or production release.",
            "Held-out test dates cover only the final part of 2025 and do not represent all four seasons.",
        ],
        "test_temporal_coverage": temporal_coverage,
        "seasonal_group_metrics": seasonal_groups.to_dict("records"),
        "quarterly_group_metrics": quarterly_groups.to_dict("records"),
        "governorate_weak_spots": weak_governorates,
        "top_permutation_features": top_features,
        "largest_feature_distribution_shifts": shift_leaders,
        "pollutants": overall,
        "outputs": output_files,
    }
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    report_path = (
        ROOT
        / "docs/reports"
        / f"ML_EAC4_RESEARCH_EVALUATION_DIAGNOSTICS_{run_stamp}.md"
    )
    report_lines = [
        "# EAC4 Research Model Evaluation & Diagnostics",
        "",
        f"- Run: {run_stamp}",
        f"- Snapshot: {snapshot_id}",
        f"- Manifest SHA-256: {binding['manifest_sha256']}",
        "- Scope: retrospective research diagnostics on the locked chronological test split.",
        "- Target semantics: CAMS EAC4 modeled reanalysis values; not ground-monitor observations.",
        "- Operational eligibility: **NOT QUALIFIED**.",
        "",
        "## Held-out test comparison",
        "",
        "| Target | Model MAE | Climatology MAE | Seasonal climatology MAE | Persistence MAE* | Model RMSE | Model R² |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for pollutant, result in overall.items():
        persistence_mae = result["one_step_persistence"]["mae"]
        persistence_value = (
            f"{persistence_mae:.4f}" if persistence_mae is not None else "n/a"
        )
        report_lines.append(
            f"| {pollutant} | {result['model']['mae']:.4f} | "
            f"{result['governorate_period_climatology']['mae']:.4f} | "
            f"{result['governorate_season_period_climatology']['mae']:.4f} | "
            f"{persistence_value} | {result['model']['rmse']:.4f} | "
            f"{result['model']['r2']:.4f} |"
        )
    report_lines.extend(
        [
            "",
            "*Persistence metrics use rows with a prior target no more than 12 hours earlier; see coverage in evaluation_summary.json.",
            "",
            "## Test-window coverage",
            "",
            f"- Test dates: {temporal_coverage['start_date']} through {temporal_coverage['end_date']}.",
            f"- Quarters represented: {', '.join(temporal_coverage['quarters'])}.",
            f"- Seasons represented: {', '.join(temporal_coverage['seasons_observed'])}.",
            f"- Seasons absent from this held-out window: {', '.join(temporal_coverage['seasons_not_represented'])}.",
            "- The locked test set covers only the final portion of 2025, so it does not establish year-round or all-season generalization.",
            "",
            "| Target | Quarter | Rows | MAE | RMSE | Bias |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for row in quarterly_groups.to_dict("records"):
        report_lines.append(
            f"| {row['pollutant']} | {row['group']} | {row['n']} | "
            f"{row['model_mae']:.4f} | {row['model_rmse']:.4f} | "
            f"{row['model_bias']:.4f} |"
        )
    report_lines.extend(
        [
            "",
            "## Seasonal and spatial diagnostics",
            "",
            "| Target | Season | Rows | MAE | RMSE | Bias |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for row in seasonal_groups.to_dict("records"):
        report_lines.append(
            f"| {row['pollutant']} | {row['group']} | {row['n']} | "
            f"{row['model_mae']:.4f} | {row['model_rmse']:.4f} | "
            f"{row['model_bias']:.4f} |"
        )
    report_lines.extend(
        [
            "",
            "Highest-error governorates by model MAE:",
            "",
            "| Target | Governorate | MAE | Bias (prediction − target) |",
            "|---|---|---:|---:|",
        ]
    )
    for pollutant in ("PM25", "PM10"):
        for row in weak_governorates[pollutant]["highest_mae"][:3]:
            report_lines.append(
                f"| {pollutant} | {row['group']} | {row['model_mae']:.4f} | "
                f"{row['model_bias']:.4f} |"
            )
    report_lines.extend(
        [
            "",
            "Governorates with the largest negative prediction bias:",
            "",
            "| Target | Governorate | MAE | Bias (prediction − target) |",
            "|---|---|---:|---:|",
        ]
    )
    for pollutant in ("PM25", "PM10"):
        for row in weak_governorates[pollutant]["strongest_underprediction"][:3]:
            report_lines.append(
                f"| {pollutant} | {row['group']} | {row['model_mae']:.4f} | "
                f"{row['model_bias']:.4f} |"
            )
    report_lines.extend(
        [
            "",
            "The overall near-zero mean bias should not be read as uniform performance; subgroup errors can be materially larger.",
            "",
            "## Feature diagnostics",
            "",
            "Top descriptive permutation features (test sample; importance is RMSE increase):",
            "",
            "| Target | Feature | Family | RMSE increase |",
            "|---|---|---|---:|",
        ]
    )
    for pollutant in ("PM25", "PM10"):
        for row in top_features.get(pollutant, [])[:5]:
            report_lines.append(
                f"| {pollutant} | {row['feature']} | {row['feature_family']} | "
                f"{row['importance_mean_rmse_increase']:.4f} |"
            )
    report_lines.extend(
        [
            "",
            "Largest absolute standardized train/test feature shifts:",
            "",
            "| Target | Feature | Family | Standardized mean difference |",
            "|---|---|---|---:|",
        ]
    )
    for pollutant in ("PM25", "PM10"):
        for row in shift_leaders[pollutant][:5]:
            report_lines.append(
                f"| {pollutant} | {row['feature']} | {row['feature_family']} | "
                f"{row['standardized_mean_difference']:.4f} |"
            )
    report_lines.extend(
        [
            "",
            "The strong calendar-feature shift is consistent with a late-year-only test window and warrants multi-window temporal validation. It is not, by itself, proof of production data drift.",
            "",
            "## Residual and subgroup diagnostics",
            "",
            "- grouped_diagnostics.csv reports errors by governorate, governorate-season, season, period, and year-quarter.",
            "- feature_distribution_shift.csv reports train/test means, standard deviations, and standardized mean differences.",
            "- permutation_feature_importance.csv is descriptive test-set importance; it is not used for feature selection.",
            "- Residual quantiles summarize empirical test errors only; no calibrated prediction intervals are claimed.",
            "",
            "## Governance and limitations",
            "",
            "- No model registration, deployment, ML Gold publication, or inference schedule was executed.",
            "- The models reproduce stored held-out test metrics against the exact manifest and feature snapshot.",
            "- EAC4 reanalysis is not an independent observation source; no ground-station accuracy claim is made.",
            "- Predictor availability at a historical operational forecast issue time remains unproven.",
            "",
            "## Artifacts",
            "",
            f"- Evaluation output directory: {output_dir}",
            f"- Machine-readable summary: {summary_path}",
        ]
    )
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    summary["report_path"] = str(report_path)
    summary["outputs"]["summary"] = [str(summary_path)]
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate trained EAC4 research artifacts without deployment."
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--skip-permutation",
        action="store_true",
        help="Skip descriptive permutation importance to reduce runtime.",
    )
    parser.add_argument("--permutation-repeats", type=int, default=3)
    args = parser.parse_args()
    if args.permutation_repeats < 1:
        parser.error("--permutation-repeats must be >= 1")
    evaluate(
        args.manifest,
        output_dir=args.output_dir,
        run_permutation=not args.skip_permutation,
        permutation_repeats=args.permutation_repeats,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
