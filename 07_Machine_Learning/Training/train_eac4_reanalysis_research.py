"""Owner-gated research-only training runner for the EAC4 reanalysis target cohort.

Do not describe these models as ground-truth pollution forecasts or deploy them.
The release gate is checked before loading the dataset or creating output paths.
"""

from __future__ import annotations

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
DEFAULT_MANIFEST = (
    ROOT
    / "data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/manifest.json"
)


def metric_bundle(actual, predicted) -> dict:
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(mean_squared_error(actual, predicted) ** 0.5),
        "r2": float(r2_score(actual, predicted)),
    }


def climatology_baseline(train: pd.DataFrame, evaluation: pd.DataFrame) -> np.ndarray:
    """Governorate-by-period mean fitted only on the supplied training rows."""
    global_mean = float(train["value"].mean())
    means = train.groupby(["governorate_code", "period"])["value"].mean()
    keys = list(zip(evaluation["governorate_code"], evaluation["period"]))
    return np.asarray([float(means.get(key, global_mean)) for key in keys], dtype=float)


def load_candidate(manifest_path: Path) -> tuple[pd.DataFrame, dict]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("training_approved") is not True:
        raise RuntimeError("Dataset manifest is not explicitly training-approved.")
    artifact = manifest["outputs"]["parquet"]
    path = (ROOT / artifact["path"]).resolve()
    data = pd.read_parquet(path)
    if len(data) != int(artifact["rows"]):
        raise RuntimeError("Dataset row count does not match the immutable manifest.")
    return data, manifest


def fit_research_models(data: pd.DataFrame, manifest: dict, release: dict) -> dict:
    feature_columns = manifest["feature_columns"]
    if list(data["dataset_split"].drop_duplicates()) != ["train", "validation", "test"]:
        # Row order may not begin with train after external rewrites; use set equality
        # but keep split semantics exact.
        if set(data["dataset_split"].unique()) != {"train", "validation", "test"}:
            raise ValueError(
                "Dataset must contain exactly train, validation and test partitions."
            )

    output_dir = (
        ROOT
        / "07_Machine_Learning/Models/research/eac4_reanalysis"
        / manifest["data_snapshot_id"]
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "experiment_type": "retrospective_eac4_reanalysis_research_only",
        "data_snapshot_id": manifest["data_snapshot_id"],
        "feature_set_version": manifest["feature_set_version"],
        "source_cohort": manifest["source_cohort"],
        "target_semantics": manifest["target_semantics"],
        "feature_columns": feature_columns,
        "training_release": release,
        "models": {},
        "production_deployed": False,
        "model_registry_written": False,
        "ml_gold_published": False,
        "inference_scheduled": False,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    candidates = {
        "hist_gradient_boosting": lambda: HistGradientBoostingRegressor(
            max_iter=250,
            learning_rate=0.05,
            max_leaf_nodes=15,
            l2_regularization=2.0,
            early_stopping=False,
            random_state=42,
        ),
        "extra_trees": lambda: ExtraTreesRegressor(
            n_estimators=160,
            max_depth=12,
            min_samples_leaf=3,
            max_features=0.8,
            n_jobs=1,
            random_state=42,
        ),
    }

    for pollutant in ("PM25", "PM10"):
        cohort = data[data["pollutant"] == pollutant].copy()
        train = cohort[cohort["dataset_split"] == "train"].copy()
        validation = cohort[cohort["dataset_split"] == "validation"].copy()
        test = cohort[cohort["dataset_split"] == "test"].copy()
        if min(len(train), len(validation), len(test)) == 0:
            raise ValueError(f"Missing chronological split for {pollutant}.")
        if not np.isfinite(train[feature_columns].to_numpy(dtype=float)).all():
            raise ValueError(f"Non-finite training feature value for {pollutant}.")

        validation_baseline = climatology_baseline(train, validation)
        validation_baseline_metrics = metric_bundle(
            validation["value"], validation_baseline
        )
        selected_name = None
        selected_metrics = None
        for name, factory in candidates.items():
            estimator = factory()
            estimator.fit(train[feature_columns], train["value"])
            predictions = estimator.predict(validation[feature_columns])
            scores = metric_bundle(validation["value"], predictions)
            key = (scores["rmse"], scores["mae"])
            if selected_metrics is None or key < (
                selected_metrics["rmse"],
                selected_metrics["mae"],
            ):
                selected_name, selected_metrics = name, scores

        combined = pd.concat([train, validation], ignore_index=True)
        final_model = candidates[selected_name]()
        final_model.fit(combined[feature_columns], combined["value"])
        test_predictions = final_model.predict(test[feature_columns])
        test_baseline = climatology_baseline(combined, test)
        model_test = metric_bundle(test["value"], test_predictions)
        baseline_test = metric_bundle(test["value"], test_baseline)
        baseline_gate = (
            model_test["mae"] < baseline_test["mae"]
            and model_test["rmse"] < baseline_test["rmse"]
        )

        model_path = output_dir / f"eac4_{pollutant.lower()}_research.joblib"
        metadata_path = output_dir / f"eac4_{pollutant.lower()}_research.json"
        joblib.dump(final_model, model_path)
        metadata = {
            "model_name": f"eac4_{pollutant.lower()}_research",
            "model_class": type(final_model).__name__,
            "candidate_status": "research_only_not_production_approved",
            "production_deployed": False,
            "source_cohort": manifest["source_cohort"],
            "target_semantics": manifest["target_semantics"],
            "pollutant": pollutant,
            "unit": "ug/m3",
            "data_snapshot_id": manifest["data_snapshot_id"],
            "dataset_manifest_sha256": release.get("dataset_manifest_sha256"),
            "feature_set_version": manifest["feature_set_version"],
            "feature_columns": feature_columns,
            "selected_candidate": selected_name,
            "validation_metrics": selected_metrics,
            "validation_climatology_baseline": validation_baseline_metrics,
            "test_metrics": model_test,
            "test_climatology_baseline": baseline_test,
            "test_baseline_gate_passed": baseline_gate,
            "split_rows": {
                "train": int(len(train)),
                "validation": int(len(validation)),
                "test": int(len(test)),
            },
            "forecast_vintage_status": manifest.get("forecast_vintage_status"),
            "point_in_time_features_verified": manifest.get(
                "point_in_time_features_verified"
            ),
            "availability_time_utc_verified": manifest.get(
                "availability_time_utc_verified"
            ),
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "limits": [
                "CAMS EAC4 modeled reanalysis target, not ground-monitor truth.",
                "Historical availability of predictors at issue time is not proven.",
                "Do not use this model for an operational forecast or claim national observational accuracy.",
            ],
        }
        metadata_path.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        summary["models"][pollutant] = {
            "metadata_path": str(metadata_path.relative_to(ROOT)),
            "artifact_path": str(model_path.relative_to(ROOT)),
            "selected_candidate": selected_name,
            "validation_metrics": selected_metrics,
            "validation_baseline": validation_baseline_metrics,
            "test_metrics": model_test,
            "test_baseline": baseline_test,
            "test_baseline_gate_passed": baseline_gate,
            "model_qualified_for_research_review": bool(baseline_gate),
        }

    summary_path = output_dir / "research_experiment_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


def main() -> int:
    # Must remain the first operational action: blocks before dataset reads,
    # model fitting, or creation of model artifact directories.
    release = require_training_release("eac4_reanalysis_research")
    manifest_path = Path(release["dataset_manifest_path"]).resolve()
    if not manifest_path.is_file():
        raise RuntimeError("Approved dataset manifest path is missing.")
    data, manifest = load_candidate(manifest_path)
    summary = fit_research_models(
        data,
        manifest,
        {
            **release,
            "dataset_manifest_sha256": __import__("hashlib")
            .sha256(manifest_path.read_bytes())
            .hexdigest(),
        },
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
