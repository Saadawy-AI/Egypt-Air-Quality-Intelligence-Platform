"""Research-only 5-day EAQI PM2.5/PM10 model training.

This runner is scoped to the immutable NOAA GFS -> CAMS EAC4 five-day cohort.
It does not authorize or perform operational forecasting, deployment or serving.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.training.training_gate import require_training_release  # noqa: E402

TASK = "noaa_gfs_eac4_emulation_research"
APPROVAL_PATH = (
    ROOT
    / "07_Machine_Learning/Training/training_release_approval_eaqi_five_day_research.json"
)
EXPECTED_SNAPSHOT = "b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def metric_bundle(actual, predicted) -> dict:
    y = np.asarray(actual, dtype=float)
    p = np.asarray(predicted, dtype=float)
    return {
        "rows": int(len(y)),
        "mae": float(mean_absolute_error(y, p)),
        "rmse": float(mean_squared_error(y, p) ** 0.5),
        "r2": float(r2_score(y, p)),
        "bias": float(np.mean(p - y)),
        "mean_actual": float(np.mean(y)),
        "mean_prediction": float(np.mean(p)),
    }


def seasonal_governorate_baseline(
    train: pd.DataFrame, evaluate: pd.DataFrame
) -> np.ndarray:
    """Governorate × local period × calendar month mean, fitted on train only."""
    source = train.copy()
    target = evaluate.copy()
    source["_month"] = pd.to_datetime(
        source["period_start_date"], errors="raise"
    ).dt.month
    target["_month"] = pd.to_datetime(
        target["period_start_date"], errors="raise"
    ).dt.month
    keys = ["governorate_code", "period", "_month"]
    monthly = source.groupby(keys)["value"].mean()
    seasonal = source.groupby(["governorate_code", "period"])["value"].mean()
    global_mean = float(source["value"].mean())
    out = []
    for key in target[keys].itertuples(index=False, name=None):
        out.append(float(monthly.get(key, seasonal.get((key[0], key[1]), global_mean))))
    return np.asarray(out, dtype=float)


def validate_cohort(data: pd.DataFrame, manifest: dict) -> None:
    if manifest.get("data_snapshot_id") != EXPECTED_SNAPSHOT:
        raise ValueError("Unexpected five-day dataset snapshot.")
    if manifest.get("target_semantics") != "modeled_reanalysis_value":
        raise ValueError("Target must remain explicitly CAMS EAC4 modeled reanalysis.")
    if manifest.get("training_approved") is not True:
        raise ValueError("Scoped research-training manifest is not approved.")
    if manifest.get("operational_forecast_eligible") is not False:
        raise ValueError("Research model must not be marked operational.")
    if manifest.get("point_in_time_features_verified") is not False:
        raise ValueError("PIT status must remain false.")
    if manifest.get("availability_time_utc_verified") is not False:
        raise ValueError("Availability verification must remain false.")

    required = set(manifest["feature_columns"]) | {
        "governorate_code",
        "governorate_name",
        "forecast_origin_utc",
        "forecast_initialization_utc",
        "forecast_valid_time_utc",
        "forecast_lead_hours",
        "forecast_availability_time_utc",
        "availability_verified",
        "period_start_date",
        "period",
        "pollutant",
        "value",
        "dataset_split",
        "target_semantics",
        "target_source_cohort",
        "feature_source_cohort",
        "point_in_time_eligible",
        "operational_forecast_eligible",
        "target_day_offset",
    }
    missing = sorted(required - set(data.columns))
    if missing:
        raise ValueError(f"Required columns are missing: {missing}")

    if len(data) != int(manifest["row_count"]):
        raise ValueError("Parquet row count does not match approved manifest.")
    if data["forecast_origin_utc"].nunique() != 104:
        raise ValueError("Expected exactly 104 issue origins.")
    codes = set(data["governorate_code"].astype(str).str.zfill(2).unique())
    if len(codes) != 26 or "11" in codes:
        raise ValueError(
            "Expected exactly 26 in-scope governorates with Damietta excluded."
        )
    if set(data["pollutant"].unique()) != {"PM25", "PM10"}:
        raise ValueError("PM2.5 and PM10 must both exist as separate targets.")
    if set(data["period"].unique()) != {"morning", "midday", "evening_night"}:
        raise ValueError("Expected the three agreed Cairo-local periods.")
    if set(pd.to_numeric(data["target_day_offset"]).astype(int).unique()) != {
        1,
        2,
        3,
        4,
        5,
    }:
        raise ValueError("Expected exactly five future local dates.")
    if set(data["dataset_split"].unique()) != {"train", "validation", "test"}:
        raise ValueError("Train/validation/test partitions are incomplete.")
    if data.duplicated(
        [
            "forecast_origin_utc",
            "period_start_date",
            "period",
            "governorate_code",
            "pollutant",
        ]
    ).any():
        raise ValueError("Duplicate issue/date/period/governorate/pollutant grain.")

    origin_split = data.groupby("forecast_origin_utc")["dataset_split"].nunique()
    if (origin_split != 1).any():
        raise ValueError("A forecast origin is split across partitions.")
    if data.groupby("forecast_origin_utc").size().ne(780).any():
        raise ValueError("Every origin must contain 780 rows.")
    if data["forecast_availability_time_utc"].notna().any():
        raise ValueError(
            "Unexpected provider availability data; freeze/review a new cohort."
        )
    for col in [
        "availability_verified",
        "point_in_time_eligible",
        "operational_forecast_eligible",
    ]:
        if data[col].fillna(False).astype(bool).any():
            raise ValueError(
                f"Research cohort unexpectedly has eligible rows in {col}."
            )
    if not data["target_semantics"].eq("modeled_reanalysis_value").all():
        raise ValueError("Target semantics changed within the cohort.")
    if not data["target_source_cohort"].eq("cams_eac4_reanalysis").all():
        raise ValueError("Unexpected target source.")
    if not data["feature_source_cohort"].eq("noaa_gfs_025_forecast").all():
        raise ValueError("Unexpected predictor source.")

    features = manifest["feature_columns"]
    x = data[features].to_numpy(dtype=float)
    y = pd.to_numeric(data["value"], errors="raise").to_numpy(dtype=float)
    if not np.isfinite(x).all() or not np.isfinite(y).all() or (y < 0).any():
        raise ValueError("Feature/target finite and non-negative checks failed.")
    init = pd.to_datetime(data["forecast_initialization_utc"], utc=True, errors="raise")
    valid = pd.to_datetime(data["forecast_valid_time_utc"], utc=True, errors="raise")
    computed = (valid - init).dt.total_seconds() / 3600
    declared = pd.to_numeric(data["forecast_lead_hours"], errors="raise")
    if not np.allclose(computed.to_numpy(), declared.to_numpy(), atol=1e-9):
        raise ValueError(
            "Forecast lead does not match valid time minus initialization."
        )
    if declared.min() <= 0 or declared.max() > 138:
        raise ValueError("Forecast leads exceed the five-day research scope.")

    expected_rows = {"train": 56160, "validation": 12480, "test": 12480}
    actual_rows = {
        str(k): int(v) for k, v in data.groupby("dataset_split").size().items()
    }
    if actual_rows != expected_rows:
        raise ValueError(f"Unexpected split row counts: {actual_rows}")
    expected_origins = {"train": 72, "validation": 16, "test": 16}
    actual_origins = {
        str(k): int(v)
        for k, v in data.groupby("dataset_split")["forecast_origin_utc"]
        .nunique()
        .items()
    }
    if actual_origins != expected_origins:
        raise ValueError(f"Unexpected split origins: {actual_origins}")


def build_candidates():
    candidates = {
        "extra_trees": lambda: ExtraTreesRegressor(
            n_estimators=220,
            max_depth=16,
            min_samples_leaf=2,
            max_features=0.9,
            n_jobs=4,
            random_state=42,
        ),
        "hist_gradient_boosting": lambda: HistGradientBoostingRegressor(
            max_iter=320,
            learning_rate=0.05,
            max_leaf_nodes=15,
            l2_regularization=2.5,
            early_stopping=False,
            random_state=42,
        ),
    }
    try:
        from catboost import CatBoostRegressor

        candidates["catboost"] = lambda: CatBoostRegressor(
            iterations=600,
            depth=7,
            learning_rate=0.04,
            loss_function="RMSE",
            eval_metric="RMSE",
            l2_leaf_reg=6.0,
            random_seed=42,
            verbose=False,
            allow_writing_files=False,
            thread_count=4,
        )
    except ImportError:
        pass
    try:
        from xgboost import XGBRegressor

        candidates["xgboost"] = lambda: XGBRegressor(
            n_estimators=650,
            max_depth=5,
            learning_rate=0.035,
            subsample=0.9,
            colsample_bytree=0.85,
            min_child_weight=3,
            reg_lambda=8.0,
            reg_alpha=0.05,
            objective="reg:squarederror",
            tree_method="hist",
            n_jobs=4,
            random_state=42,
        )
    except ImportError:
        pass
    return candidates


def grouped_metrics(frame: pd.DataFrame, preds: np.ndarray, group_col: str) -> dict:
    work = frame[[group_col, "value"]].copy()
    work["prediction"] = np.asarray(preds, dtype=float)
    result = {}
    for key, group in work.groupby(group_col, sort=True, dropna=False):
        result[str(key)] = metric_bundle(group["value"], group["prediction"])
    return result


def fit_one_pollutant(
    pollutant: str,
    data: pd.DataFrame,
    feature_columns: list[str],
    candidates: dict,
    output_dir: Path,
) -> dict:
    frame = data[data["pollutant"] == pollutant].copy()
    train = frame[frame["dataset_split"] == "train"].copy()
    validation = frame[frame["dataset_split"] == "validation"].copy()
    test = frame[frame["dataset_split"] == "test"].copy()
    if (len(train), len(validation), len(test)) != (28080, 6240, 6240):
        raise ValueError(f"Unexpected {pollutant} split sizes.")

    x_train, y_train = train[feature_columns], train["value"].to_numpy(dtype=float)
    x_val, y_val = (
        validation[feature_columns],
        validation["value"].to_numpy(dtype=float),
    )
    x_test, y_test = test[feature_columns], test["value"].to_numpy(dtype=float)

    val_base = seasonal_governorate_baseline(train, validation)
    validation_baseline_metrics = metric_bundle(y_val, val_base)
    candidate_results = {}
    selected_name = None
    selected_val = None
    started = time.perf_counter()

    for name, factory in candidates.items():
        model = factory()
        model.fit(x_train, y_train)
        pred = np.maximum(np.asarray(model.predict(x_val), dtype=float), 0.0)
        metrics = metric_bundle(y_val, pred)
        candidate_results[name] = metrics
        key = (metrics["rmse"], metrics["mae"])
        if selected_val is None or key < (selected_val["rmse"], selected_val["mae"]):
            selected_name, selected_val = name, metrics
        del model

    combined = pd.concat([train, validation], ignore_index=True)
    final_model = candidates[selected_name]()
    final_model.fit(combined[feature_columns], combined["value"].to_numpy(dtype=float))
    raw_test = np.asarray(final_model.predict(x_test), dtype=float)
    test_pred = np.maximum(raw_test, 0.0)
    test_base = seasonal_governorate_baseline(combined, test)
    test_model_metrics = metric_bundle(y_test, test_pred)
    test_baseline_metrics = metric_bundle(y_test, test_base)
    both_metrics_gate = (
        test_model_metrics["mae"] < test_baseline_metrics["mae"]
        and test_model_metrics["rmse"] < test_baseline_metrics["rmse"]
    )

    model_file = output_dir / f"eaqi_{pollutant.lower()}_five_day_research.joblib"
    metadata_file = output_dir / f"eaqi_{pollutant.lower()}_five_day_research.json"
    predictions_file = output_dir / f"{pollutant.lower()}_test_predictions.csv"
    importance_file = output_dir / f"{pollutant.lower()}_feature_importance.csv"
    joblib.dump(final_model, model_file, compress=3)

    prediction_columns = [
        "forecast_origin_utc",
        "forecast_initialization_utc",
        "forecast_valid_time_utc",
        "forecast_lead_hours",
        "target_day_offset",
        "period_start_date",
        "period",
        "governorate_code",
        "governorate_name",
        "pollutant",
        "value",
    ]
    prediction_frame = test[prediction_columns].copy()
    prediction_frame["prediction_ug_m3"] = test_pred
    prediction_frame["seasonal_baseline_prediction_ug_m3"] = test_base
    prediction_frame["residual_ug_m3"] = y_test - test_pred
    prediction_frame.to_csv(predictions_file, index=False, encoding="utf-8-sig")

    if hasattr(final_model, "feature_importances_"):
        importances = np.asarray(final_model.feature_importances_, dtype=float)
    elif hasattr(final_model, "get_feature_importance"):
        importances = np.asarray(final_model.get_feature_importance(), dtype=float)
    else:
        importances = np.zeros(len(feature_columns), dtype=float)
    imp = pd.DataFrame({"feature": feature_columns, "importance": importances})
    imp = imp.sort_values("importance", ascending=False)
    imp.to_csv(importance_file, index=False, encoding="utf-8-sig")

    metadata = {
        "model_name": f"eaqi_{pollutant.lower()}_five_day_research",
        "model_class": type(final_model).__name__,
        "selected_candidate": selected_name,
        "target_pollutant": pollutant,
        "target_unit": "ug/m3",
        "target_semantics": "CAMS EAC4 modeled reanalysis; not station-measured concentration",
        "feature_source": "NOAA GFS 0.25-degree archived forecast predictors",
        "data_snapshot_id": EXPECTED_SNAPSHOT,
        "dataset_manifest_path": "data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1/manifest.research_training_approved.json",
        "dataset_manifest_sha256": None,
        "feature_set_version": "noaa_gfs_025_period_anchor_weather_26gov_5day_v1",
        "feature_columns": feature_columns,
        "selection_rule": "lowest validation RMSE, then lowest validation MAE; test partition not used for candidate selection",
        "validation_candidate_metrics": candidate_results,
        "validation_selected_metrics": selected_val,
        "validation_seasonal_baseline": validation_baseline_metrics,
        "test_metrics": test_model_metrics,
        "test_seasonal_baseline": test_baseline_metrics,
        "test_both_metrics_gate_passed": bool(both_metrics_gate),
        "split_rows": {
            "train": len(train),
            "validation": len(validation),
            "test": len(test),
        },
        "split_origins": {"train": 72, "validation": 16, "test": 16},
        "forecast_lead_hours": {
            "min": float(data["forecast_lead_hours"].min()),
            "max": float(data["forecast_lead_hours"].max()),
        },
        "point_in_time_features_verified": False,
        "availability_time_utc_verified": False,
        "operational_forecast_eligible": False,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "training_seconds": round(time.perf_counter() - started, 3),
        "limits": [
            "Research/emulation model only; predicts CAMS EAC4 modeled reanalysis outputs.",
            "Not trained against independent ground-station observations.",
            "Historical NOAA GFS provider publication/availability time is unverified.",
            "Not approved for operational forecasts, AQI, health alerts or deployment.",
            "Model predicts only when a valid 37-feature input batch from a future GFS forecast is supplied.",
        ],
    }
    model_hash = sha256_file(model_file)
    metadata["model_sha256"] = model_hash
    metadata_file.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    del final_model

    return {
        "pollutant": pollutant,
        "selected_candidate": selected_name,
        "model_path": str(model_file.relative_to(ROOT)),
        "model_sha256": model_hash,
        "metadata_path": str(metadata_file.relative_to(ROOT)),
        "test_predictions_path": str(predictions_file.relative_to(ROOT)),
        "feature_importance_path": str(importance_file.relative_to(ROOT)),
        "validation_candidates": candidate_results,
        "validation_baseline": validation_baseline_metrics,
        "test_model": test_model_metrics,
        "test_seasonal_baseline": test_baseline_metrics,
        "test_both_metrics_gate_passed": bool(both_metrics_gate),
        "training_seconds": metadata["training_seconds"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--approval", type=Path, default=APPROVAL_PATH)
    args = parser.parse_args()

    # Authorization and immutable-artifact checks happen before model fitting.
    release = require_training_release(TASK, approval_path=args.approval)
    manifest_path = Path(release["dataset_manifest_path"]).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cohort_record = manifest["outputs"]["training_cohort_parquet"]
    cohort_path = (ROOT / cohort_record["path"]).resolve()
    if sha256_file(manifest_path) != release["dataset_manifest_sha256"]:
        raise RuntimeError("Approved dataset manifest hash changed.")
    if sha256_file(cohort_path) != cohort_record["sha256"]:
        raise RuntimeError("Training Parquet hash changed.")
    data = pd.read_parquet(cohort_path)
    validate_cohort(data, manifest)

    output_dir = (
        ROOT
        / "07_Machine_Learning/Models/research/eaqi_five_day_emulation"
        / manifest["data_snapshot_id"]
    )
    output_dir.mkdir(parents=True, exist_ok=False)

    candidates = build_candidates()
    results = {}
    for pollutant in ("PM25", "PM10"):
        print(
            f"Training separate {pollutant} emulator with candidates: {', '.join(candidates)}",
            flush=True,
        )
        results[pollutant] = fit_one_pollutant(
            pollutant, data, manifest["feature_columns"], candidates, output_dir
        )

    for pollutant in results:
        meta_path = ROOT / results[pollutant]["metadata_path"]
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["dataset_manifest_sha256"] = release["dataset_manifest_sha256"]
        meta_path.write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    bundle = {
        "bundle_name": "EAQI five-day 26-governorate research emulator",
        "status": "TRAINED_RESEARCH_ONLY_NOT_OPERATIONAL",
        "data_snapshot_id": manifest["data_snapshot_id"],
        "dataset_manifest_path": release["dataset_manifest_path"],
        "dataset_manifest_sha256": release["dataset_manifest_sha256"],
        "target_semantics": manifest["target_semantics"],
        "feature_set_version": manifest["feature_set_version"],
        "feature_columns": manifest["feature_columns"],
        "governorate_codes": manifest["governorate_codes"],
        "periods": manifest["target_periods"],
        "pollutants": ["PM25", "PM10"],
        "horizon_days": 5,
        "models": results,
        "production_deployed": False,
        "model_registry_written": False,
        "ml_gold_published": False,
        "inference_scheduled": False,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "limitations": [
            "CAMS EAC4 modeled reanalysis targets, not measured pollution.",
            "Forecast vintages and historical predictor availability are not point-in-time qualified.",
            "This is a research emulator, not an operational public forecast.",
        ],
    }
    bundle_path = output_dir / "model_bundle.json"
    bundle_path.write_text(
        json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {"bundle_path": str(bundle_path.relative_to(ROOT)), "models": results},
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
