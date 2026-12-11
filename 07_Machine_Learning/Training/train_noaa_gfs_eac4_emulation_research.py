"""Owner-gated training for the NOAA GFS -> CAMS EAC4 research emulation.

This trains only a research emulator of CAMS EAC4 modeled-reanalysis period
means. It does not train against station observations and is never operational.
The task-scoped approval gate is checked before dataset reads or artifact writes.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from ml.training.training_gate import require_training_release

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
TASK = "noaa_gfs_eac4_emulation_research"
APPROVAL_PATH = (
    ROOT / "07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.json"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def metric_bundle(actual, predicted) -> dict:
    return {
        "rows": int(len(actual)),
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(mean_squared_error(actual, predicted) ** 0.5),
        "r2": float(r2_score(actual, predicted)),
        "bias": float(np.mean(np.asarray(predicted) - np.asarray(actual))),
    }


def seasonal_governorate_baseline(
    train: pd.DataFrame, evaluation: pd.DataFrame
) -> np.ndarray:
    """Fit a governorate-period-month climatology on train rows only."""
    source = train.copy()
    target = evaluation.copy()
    source["_month"] = pd.to_datetime(source["period_start_date"]).dt.month
    target["_month"] = pd.to_datetime(target["period_start_date"]).dt.month
    keys = ["governorate_code", "period", "_month"]
    monthly = source.groupby(keys)["value"].mean()
    seasonal = source.groupby(["governorate_code", "period"])["value"].mean()
    global_mean = float(source["value"].mean())
    predictions = []
    for row in target[keys].itertuples(index=False, name=None):
        predictions.append(
            float(
                monthly.get(
                    row,
                    seasonal.get((row[0], row[1]), global_mean),
                )
            )
        )
    return np.asarray(predictions, dtype=float)


def grouped_metrics(
    frame: pd.DataFrame, predictions: np.ndarray, group_column: str
) -> dict:
    work = frame[["value", group_column]].copy()
    work["prediction"] = np.asarray(predictions, dtype=float)
    results = {}
    for key, group in work.groupby(group_column, dropna=False, sort=True):
        results[str(key)] = metric_bundle(group["value"], group["prediction"])
    return results


def validate_research_cohort(data: pd.DataFrame, manifest: dict) -> None:
    if manifest.get("target_semantics") != "modeled_reanalysis_value":
        raise ValueError(
            "The GFS research emulator must retain modeled-reanalysis targets."
        )
    if manifest.get("point_in_time_features_verified") is not False:
        raise ValueError(
            "The dataset must explicitly remain point-in-time unqualified."
        )
    if manifest.get("availability_time_utc_verified") is not False:
        raise ValueError(
            "Original provider availability must remain explicitly unverified."
        )
    if manifest.get("operational_forecast_eligible") is not False:
        raise ValueError("Research-emulation data cannot be operationally eligible.")
    if set(data["pollutant"].unique()) != {"PM25", "PM10"}:
        raise ValueError("The cohort must contain separate PM25 and PM10 targets.")
    if data["governorate_code"].nunique() != 27:
        raise ValueError("The cohort must contain 27 CAPMAS governorates.")
    if set(data["dataset_split"].unique()) != {"train", "validation", "test"}:
        raise ValueError(
            "A complete chronological train/validation/test split is required."
        )
    if data.duplicated(
        [
            "forecast_origin_utc",
            "period_start_date",
            "period",
            "governorate_code",
            "pollutant",
        ]
    ).any():
        raise ValueError("Duplicate issue-date/period/governorate/pollutant grain.")
    origin = pd.to_datetime(data["forecast_origin_utc"], utc=True, errors="raise")
    valid = pd.to_datetime(data["forecast_valid_time_utc"], utc=True, errors="raise")
    lead = (valid - origin).dt.total_seconds() / 3600
    declared = pd.to_numeric(data["forecast_lead_hours"], errors="raise")
    if not np.allclose(lead.to_numpy(), declared.to_numpy(), atol=1e-9):
        raise ValueError(
            "Forecast lead does not equal valid time minus initialization."
        )
    if (lead <= 0).any() or (lead > 186).any():
        raise ValueError("Forecast leads must fall within (0, 186] hours.")
    if (
        "point_in_time_eligible" in data
        and data["point_in_time_eligible"].astype(bool).any()
    ):
        raise ValueError("This research emulator must not mark rows PIT eligible.")
    if not np.isfinite(data[manifest["feature_columns"]].to_numpy(dtype=float)).all():
        raise ValueError("Non-finite values detected in the frozen model feature set.")


def fit_models(data: pd.DataFrame, manifest: dict, release: dict) -> dict:
    feature_columns = manifest["feature_columns"]
    output_dir = (
        ROOT
        / "07_Machine_Learning/Models/research/noaa_gfs_eac4_emulation"
        / manifest["data_snapshot_id"]
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    candidates = {
        "hist_gradient_boosting": lambda: HistGradientBoostingRegressor(
            max_iter=300,
            learning_rate=0.05,
            max_leaf_nodes=15,
            l2_regularization=2.0,
            early_stopping=False,
            random_state=42,
        ),
        "extra_trees": lambda: ExtraTreesRegressor(
            n_estimators=180,
            max_depth=14,
            min_samples_leaf=3,
            max_features=0.85,
            n_jobs=1,
            random_state=42,
        ),
    }
    summary = {
        "experiment_type": "noaa_gfs_forecast_to_cams_eac4_reanalysis_emulation",
        "research_only": True,
        "operational_deployed": False,
        "model_registry_written": False,
        "ml_gold_published": False,
        "inference_scheduled": False,
        "data_snapshot_id": manifest["data_snapshot_id"],
        "dataset_manifest_path": str(
            Path(release["dataset_manifest_path"]).resolve().relative_to(ROOT)
        ),
        "dataset_manifest_sha256": release["dataset_manifest_sha256"],
        "source_cohorts": manifest["source_cohorts"],
        "target_semantics": manifest["target_semantics"],
        "feature_set_version": manifest["feature_set_version"],
        "feature_columns": feature_columns,
        "split_origin_counts": {
            str(key): int(value)
            for key, value in data.groupby("dataset_split")["forecast_origin_utc"]
            .nunique()
            .items()
        },
        "models": {},
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "limits": [
            "Targets are CAMS EAC4 modeled-reanalysis period means, not ground observations.",
            "This is forecast-emulation research, not independent air-quality forecast validation.",
            "Original provider publication/availability time of historical GFS runs is not proven.",
            "No operational point-in-time eligibility, health alerts, model registry, ML Gold or serving is authorized.",
            "CHMESR remains a future independent station-validation source.",
        ],
    }

    for pollutant in ("PM25", "PM10"):
        cohort = data[data["pollutant"] == pollutant].copy()
        train = cohort[cohort["dataset_split"] == "train"].copy()
        validation = cohort[cohort["dataset_split"] == "validation"].copy()
        test = cohort[cohort["dataset_split"] == "test"].copy()
        if min(len(train), len(validation), len(test)) == 0:
            raise ValueError(f"Missing chronological split for {pollutant}.")

        validation_baseline = seasonal_governorate_baseline(train, validation)
        validation_baseline_metrics = metric_bundle(
            validation["value"], validation_baseline
        )
        selected_name = None
        selected_metrics = None
        for name, factory in candidates.items():
            estimator = factory()
            estimator.fit(train[feature_columns], train["value"])
            validation_predictions = estimator.predict(validation[feature_columns])
            scores = metric_bundle(validation["value"], validation_predictions)
            selection_key = (scores["rmse"], scores["mae"])
            if selected_metrics is None or selection_key < (
                selected_metrics["rmse"],
                selected_metrics["mae"],
            ):
                selected_name = name
                selected_metrics = scores

        combined = pd.concat([train, validation], ignore_index=True)
        final_model = candidates[selected_name]()
        final_model.fit(combined[feature_columns], combined["value"])
        test_predictions = final_model.predict(test[feature_columns])
        test_baseline = seasonal_governorate_baseline(combined, test)
        model_test = metric_bundle(test["value"], test_predictions)
        baseline_test = metric_bundle(test["value"], test_baseline)
        baseline_gate = (
            model_test["mae"] < baseline_test["mae"]
            and model_test["rmse"] < baseline_test["rmse"]
        )

        model_path = output_dir / f"noaa_gfs_eac4_{pollutant.lower()}_research.joblib"
        metadata_path = output_dir / f"noaa_gfs_eac4_{pollutant.lower()}_research.json"
        predictions_path = output_dir / f"{pollutant.lower()}_test_predictions.parquet"
        joblib.dump(final_model, model_path)

        prediction_frame = test[
            [
                "forecast_origin_utc",
                "forecast_run_id",
                "forecast_lead_hours",
                "forecast_lead_day",
                "forecast_valid_time_utc",
                "period_start_date",
                "period",
                "governorate_code",
                "governorate_name",
                "pollutant",
                "value",
            ]
        ].copy()
        prediction_frame["prediction"] = test_predictions
        prediction_frame["seasonal_baseline_prediction"] = test_baseline
        prediction_frame["residual"] = (
            prediction_frame["value"] - prediction_frame["prediction"]
        )
        prediction_frame.to_parquet(predictions_path, index=False)

        stratified = {
            "forecast_lead_day": grouped_metrics(
                test, test_predictions, "forecast_lead_day"
            ),
            "governorate": grouped_metrics(test, test_predictions, "governorate_code"),
            "period": grouped_metrics(test, test_predictions, "period"),
            "month": grouped_metrics(
                test.assign(month=pd.to_datetime(test["period_start_date"]).dt.month),
                test_predictions,
                "month",
            ),
        }
        metadata = {
            "model_name": f"noaa_gfs_eac4_{pollutant.lower()}_research",
            "model_class": type(final_model).__name__,
            "candidate_status": "research_only_not_production_approved",
            "production_deployed": False,
            "source_cohorts": manifest["source_cohorts"],
            "feature_source_cohort": "noaa_gfs_025_forecast",
            "target_source_cohort": "cams_eac4_reanalysis",
            "target_semantics": "modeled_reanalysis_value",
            "forecast_emulation": True,
            "pollutant": pollutant,
            "unit": "ug/m3",
            "data_snapshot_id": manifest["data_snapshot_id"],
            "dataset_manifest_path": release["dataset_manifest_path"],
            "dataset_manifest_sha256": release["dataset_manifest_sha256"],
            "feature_set_version": manifest["feature_set_version"],
            "feature_columns": feature_columns,
            "selected_candidate": selected_name,
            "validation_metrics": selected_metrics,
            "validation_seasonal_baseline": validation_baseline_metrics,
            "test_metrics": model_test,
            "test_seasonal_baseline": baseline_test,
            "test_baseline_gate_passed": baseline_gate,
            "test_metrics_by_dimension": stratified,
            "split_rows": {
                "train": int(len(train)),
                "validation": int(len(validation)),
                "test": int(len(test)),
            },
            "forecast_horizon_target_days": 7,
            "maximum_forecast_lead_hours": 186,
            "forecast_vintage_status": manifest["forecast_vintage_status"],
            "point_in_time_features_verified": False,
            "availability_time_utc_verified": False,
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "limits": summary["limits"],
        }
        metadata_path.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        summary["models"][pollutant] = {
            "model_path": str(model_path.relative_to(ROOT)),
            "model_sha256": sha256_file(model_path),
            "metadata_path": str(metadata_path.relative_to(ROOT)),
            "test_predictions_path": str(predictions_path.relative_to(ROOT)),
            "selected_candidate": selected_name,
            "validation_metrics": selected_metrics,
            "validation_baseline": validation_baseline_metrics,
            "test_metrics": model_test,
            "test_baseline": baseline_test,
            "test_baseline_gate_passed": baseline_gate,
            "research_candidate": True,
        }

    summary_path = output_dir / "research_emulation_training_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


def main() -> int:
    # This scoped release is checked before reading the cohort or creating output.
    release = require_training_release(
        TASK,
        approval_path=APPROVAL_PATH,
    )
    manifest_path = Path(release["dataset_manifest_path"]).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cohort_record = manifest["outputs"]["training_cohort_parquet"]
    cohort_path = (ROOT / cohort_record["path"]).resolve()
    if sha256_file(cohort_path) != cohort_record["sha256"]:
        raise RuntimeError("Cohort artifact hash no longer matches the manifest.")
    if sha256_file(manifest_path) != release.get("dataset_manifest_sha256"):
        raise RuntimeError("Dataset manifest changed after owner approval.")
    data = pd.read_parquet(cohort_path)
    if len(data) != int(cohort_record["rows"]):
        raise RuntimeError("Cohort row count does not match the manifest.")
    validate_research_cohort(data, manifest)
    summary = fit_models(data, manifest, release)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
