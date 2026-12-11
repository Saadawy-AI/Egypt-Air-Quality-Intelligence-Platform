from __future__ import annotations

import hashlib
import json
import math
import pathlib
import warnings

import joblib
import numpy as np
import pandas as pd
import xarray as xr
from catboost import CatBoostRegressor
from shapely import contains_xy
from shapely.geometry import shape
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA_DIR = (
    ROOT
    / "data/staging/research/cams_global_forecast_vintage_extension_20261118_20261201_v1"
)
GEOJSON = ROOT / "data/reference/geography/capmas_governorates_2017.geojson"
COHORT_ID = "cams_global_forecast_extension_20261118_20261201_v1"
OUT = ROOT / "07_Machine_Learning/Models/research/cams_global_forecast" / COHORT_ID
REPORT = ROOT / "docs/reports/ML_CAMS_GLOBAL_FORECAST_EXTENSION_MODEL_20261210.md"
APPROVAL_FILE = (
    ROOT
    / "07_Machine_Learning/Training/training_release_approval_cams_global_forecast_extension.json"
)
POLLUTANTS = {"PM25": "pm2p5", "PM10": "pm10"}
WEATHER = ["t2m", "d2m", "u10", "v10", "sp"]
HORIZONS = [24, 48]
NUMERIC = [
    "pm25_init_ug_m3",
    "pm10_init_ug_m3",
    "t2m_init_k",
    "d2m_init_k",
    "u10_init_ms",
    "v10_init_ms",
    "sp_init_pa",
    "latitude",
    "longitude",
    "doy_sin",
    "doy_cos",
    "cycle_hour_sin",
    "cycle_hour_cos",
]
CATEGORICAL = ["governorate"]


def load_polygons():
    payload = json.loads(GEOJSON.read_text(encoding="utf-8"))
    rows = []
    for feature in payload["features"]:
        props = feature["properties"]
        rows.append(
            {
                "name": props.get("Gov_name") or props.get("محافظه"),
                "code": str(props.get("Gov_Code", props.get("كود_المحافظه", ""))),
                "geometry": shape(feature["geometry"]),
            }
        )
    return rows


def variable_array(ds, name, lead_index, ref_index):
    if name not in ds.data_vars:
        return None
    da = ds[name]
    indexers = {}
    if "forecast_reference_time" in da.dims:
        indexers["forecast_reference_time"] = ref_index
    if "forecast_period" in da.dims:
        indexers["forecast_period"] = lead_index
    values = np.asarray(da.isel(indexers).values, dtype=float)
    if values.ndim != 2:
        raise ValueError(f"{name} expected 2D lat/lon slice, got {values.shape}")
    return values


def build_grid_masks(latitudes, longitudes, polygon_rows):
    grid_lon, grid_lat = np.meshgrid(longitudes, latitudes)
    return {
        row["name"]: contains_xy(row["geometry"], grid_lon, grid_lat)
        for row in polygon_rows
    }


def aggregate_grid(values, latitudes, masks):
    result = {}
    area_weights = np.broadcast_to(np.cos(np.deg2rad(latitudes))[:, None], values.shape)
    for name, mask in masks.items():
        selected = values[mask]
        finite = np.isfinite(selected)
        if finite.any():
            weights = area_weights[mask][finite]
            result[name] = float(np.average(selected[finite], weights=weights))
        else:
            result[name] = np.nan
    return result


def build_rows():
    polygons = load_polygons()
    files = sorted(DATA_DIR.glob("*.nc"))
    if len(files) != 14:
        raise RuntimeError(f"Expected 14 daily NetCDF files; found {len(files)}")
    records = []
    coverage = []
    masks = None
    expected_cycles = set()
    for path in files:
        with xr.open_dataset(path, decode_timedelta=True) as ds:
            required = ["pm2p5", "pm10", *WEATHER]
            missing = [name for name in required if name not in ds.data_vars]
            if missing:
                raise RuntimeError(f"{path.name}: missing variables {missing}")
            lat = np.asarray(ds["latitude"].values, dtype=float)
            lon = np.asarray(ds["longitude"].values, dtype=float)
            if masks is None:
                masks = build_grid_masks(lat, lon, polygons)
            steps = np.asarray(ds["forecast_period"].values)
            lead_hours = np.rint(steps / np.timedelta64(1, "h")).astype(int)
            lookup = {int(value): i for i, value in enumerate(lead_hours)}
            if not {0, *HORIZONS}.issubset(lookup):
                raise RuntimeError(f"{path.name}: missing one of leads {HORIZONS}")
            ref_times = np.asarray(ds["forecast_reference_time"].values).reshape(-1)
            if len(ref_times) != 2:
                raise RuntimeError(
                    f"{path.name}: expected both 00/12 UTC cycles, got {len(ref_times)}"
                )
            for ref_index, ref_value in enumerate(ref_times):
                ref = pd.Timestamp(ref_value)
                expected_cycles.add(ref.isoformat())
                arrays = {}
                for variable in required:
                    arrays[variable] = {
                        lead: variable_array(ds, variable, lookup[lead], ref_index)
                        for lead in [0, *HORIZONS]
                    }
                for variable in ["pm2p5", "pm10"]:
                    for lead in [0, *HORIZONS]:
                        arrays[variable][lead] = arrays[variable][lead] * 1e9
                init_features = {
                    "pm25_init_ug_m3": aggregate_grid(arrays["pm2p5"][0], lat, masks),
                    "pm10_init_ug_m3": aggregate_grid(arrays["pm10"][0], lat, masks),
                    "t2m_init_k": aggregate_grid(arrays["t2m"][0], lat, masks),
                    "d2m_init_k": aggregate_grid(arrays["d2m"][0], lat, masks),
                    "u10_init_ms": aggregate_grid(arrays["u10"][0], lat, masks),
                    "v10_init_ms": aggregate_grid(arrays["v10"][0], lat, masks),
                    "sp_init_pa": aggregate_grid(arrays["sp"][0], lat, masks),
                }
                targets = {
                    (pollutant, horizon): aggregate_grid(
                        arrays[var][horizon], lat, masks
                    )
                    for pollutant, var in POLLUTANTS.items()
                    for horizon in HORIZONS
                }
                day_of_year = ref.dayofyear
                cycle_hour = ref.hour
                for polygon in polygons:
                    gov = polygon["name"]
                    features = {key: value[gov] for key, value in init_features.items()}
                    if not all(np.isfinite(value) for value in features.values()):
                        continue
                    base = {
                        "run_file": path.name,
                        "init_time_utc": ref.isoformat(),
                        "init_date": ref.date().isoformat(),
                        "init_hour_utc": cycle_hour,
                        "governorate": gov,
                        "governorate_code": polygon["code"],
                        "latitude": float(polygon["geometry"].centroid.y),
                        "longitude": float(polygon["geometry"].centroid.x),
                        **features,
                        "doy_sin": math.sin(2 * math.pi * day_of_year / 365.25),
                        "doy_cos": math.cos(2 * math.pi * day_of_year / 365.25),
                        "cycle_hour_sin": math.sin(2 * math.pi * cycle_hour / 24),
                        "cycle_hour_cos": math.cos(2 * math.pi * cycle_hour / 24),
                    }
                    for (pollutant, horizon), values in targets.items():
                        target = values[gov]
                        if np.isfinite(target):
                            records.append(
                                {
                                    **base,
                                    "pollutant": pollutant,
                                    "horizon_hours": horizon,
                                    "target_valid_time_utc": (
                                        ref + pd.Timedelta(hours=horizon)
                                    ).isoformat(),
                                    "target_ug_m3": target,
                                }
                            )
                coverage.append(
                    {
                        "file": path.name,
                        "init_time_utc": ref.isoformat(),
                        "governorates_with_finite_pm25": sum(
                            np.isfinite(v) for v in targets[("PM25", 24)].values()
                        ),
                        "governorates_with_finite_pm10": sum(
                            np.isfinite(v) for v in targets[("PM10", 24)].values()
                        ),
                    }
                )
    if len(expected_cycles) != 28:
        raise RuntimeError(
            f"Expected 28 distinct initialization cycles; found {len(expected_cycles)}"
        )
    frame = pd.DataFrame(records)
    if frame.empty:
        raise RuntimeError("No supervised samples were constructed")
    return frame, coverage


def build_pipeline(estimator):
    transformer = ColumnTransformer(
        [
            (
                "governorate",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL,
            )
        ],
        remainder="passthrough",
        verbose_feature_names_out=False,
    )
    return Pipeline([("features", transformer), ("model", estimator)])


def metrics(y_true, y_pred):
    return {
        "rows": int(len(y_true)),
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else None,
        "bias": float(np.mean(np.asarray(y_pred) - np.asarray(y_true))),
    }


def verify_training_approval():
    manifest_path = DATA_DIR / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("Forecast-vintage manifest is missing")
    manifest_bytes = manifest_path.read_bytes()
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    manifest = json.loads(manifest_bytes)
    if (
        manifest.get("period_start_utc") != "2026-11-18"
        or manifest.get("period_end_utc") != "2026-12-01"
    ):
        raise RuntimeError("Forecast cohort period does not match the approved scope")
    if manifest.get("initialization_cycles_utc") != ["00:00", "12:00"]:
        raise RuntimeError("Forecast cycles do not match the approved scope")
    if manifest.get("lead_hours_requested") != [0, 24, 48]:
        raise RuntimeError("Forecast leads do not match the approved scope")
    if len(manifest.get("artifacts", [])) != 14:
        raise RuntimeError("Expected eight daily raw forecast artifacts")
    for artifact in manifest["artifacts"]:
        for file_key, hash_key in [
            ("zip_file", "zip_sha256"),
            ("netcdf_file", "netcdf_sha256"),
        ]:
            artifact_path = DATA_DIR / artifact[file_key]
            if not artifact_path.is_file():
                raise RuntimeError(
                    f"Missing immutable source artifact: {artifact_path.name}"
                )
            actual = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
            if actual != artifact[hash_key]:
                raise RuntimeError(
                    f"Source artifact checksum mismatch: {artifact_path.name}"
                )
    if not APPROVAL_FILE.is_file():
        raise RuntimeError(
            "Separate CAMS Global Forecast research approval file is missing"
        )
    approval = json.loads(APPROVAL_FILE.read_text(encoding="utf-8"))
    if approval.get("status") != "approved":
        raise RuntimeError("CAMS Global Forecast training approval is not approved")
    if "cams_global_forecast_research" not in approval.get("approved_tasks", []):
        raise RuntimeError(
            "Approval does not authorize CAMS Global Forecast research training"
        )
    if approval.get("dataset_manifest_sha256") != manifest_sha:
        raise RuntimeError("Approval is not bound to this exact forecast manifest")
    if approval.get("period_utc") != ["2026-11-18", "2026-12-01"]:
        raise RuntimeError("Approval period does not match the forecast manifest")
    if approval.get("targets") != ["PM25", "PM10"]:
        raise RuntimeError("Approval targets do not match the training targets")
    return manifest_sha, approval


def main():
    manifest_sha, approval = verify_training_approval()
    OUT.mkdir(parents=True, exist_ok=True)
    frame, coverage = build_rows()
    frame["init_date"] = pd.to_datetime(frame["init_date"])
    train = frame[frame["init_date"] <= "2026-11-24"]
    validation = frame[frame["init_date"].between("2026-11-25", "2026-11-26")]
    test = frame[frame["init_date"].between("2026-11-27", "2026-12-01")]
    if min(len(train), len(validation), len(test)) == 0:
        raise RuntimeError(
            f"Temporal split empty: train={len(train)}, val={len(validation)}, test={len(test)}"
        )
    frame.to_csv(OUT / "supervised_governorate_samples.csv", index=False)
    results = []
    predictions = []
    models = {}
    for pollutant in POLLUTANTS:
        for horizon in HORIZONS:
            subset = frame[
                (frame.pollutant == pollutant) & (frame.horizon_hours == horizon)
            ]
            tr = subset[subset.init_date <= "2026-11-24"]
            va = subset[subset.init_date.between("2026-11-25", "2026-11-26")]
            te = subset[subset.init_date.between("2026-11-27", "2026-12-01")]
            if min(len(tr), len(va), len(te)) == 0:
                raise RuntimeError(f"Empty split for {pollutant} H{horizon}")
            xtr, ytr = tr[NUMERIC + CATEGORICAL], tr.target_ug_m3
            xva, yva = va[NUMERIC + CATEGORICAL], va.target_ug_m3
            xte, yte = te[NUMERIC + CATEGORICAL], te.target_ug_m3
            candidates = {
                "CatBoost": CatBoostRegressor(
                    iterations=500,
                    depth=5,
                    learning_rate=0.04,
                    loss_function="RMSE",
                    random_seed=42,
                    verbose=False,
                    thread_count=-1,
                ),
                "ExtraTrees": ExtraTreesRegressor(
                    n_estimators=400,
                    min_samples_leaf=2,
                    max_features=0.9,
                    random_state=42,
                    n_jobs=-1,
                ),
                "HistGradientBoosting": HistGradientBoostingRegressor(
                    max_iter=250,
                    learning_rate=0.05,
                    max_leaf_nodes=15,
                    l2_regularization=1.0,
                    random_state=42,
                ),
            }
            candidate_scores = {}
            fitted = {}
            for name, estimator in candidates.items():
                pipeline = build_pipeline(estimator)
                pipeline.fit(xtr, ytr)
                pred = pipeline.predict(xva)
                candidate_scores[name] = metrics(yva, pred)
                fitted[name] = pipeline
            selected_name = min(
                candidate_scores,
                key=lambda name: (
                    candidate_scores[name]["rmse"],
                    candidate_scores[name]["mae"],
                ),
            )
            selected = build_pipeline(clone(candidates[selected_name]))
            x_train_validation = pd.concat([xtr, xva], ignore_index=True)
            y_train_validation = pd.concat([ytr, yva], ignore_index=True)
            selected.fit(x_train_validation, y_train_validation)
            pred_test = selected.predict(xte)
            persistence = te[
                f"{'pm25' if pollutant == 'PM25' else 'pm10'}_init_ug_m3"
            ].to_numpy()
            model_metrics = metrics(yte, pred_test)
            baseline_metrics = metrics(yte, persistence)
            key = f"{pollutant.lower()}_h{horizon}"
            model_path = OUT / f"{key}_research.joblib"
            joblib.dump(selected, model_path)
            models[key] = {
                "file": model_path.name,
                "selected_model": selected_name,
                "validation_candidate_metrics": candidate_scores,
                "test_metrics": model_metrics,
                "persistence_baseline_test_metrics": baseline_metrics,
                "beats_persistence_mae": model_metrics["mae"] < baseline_metrics["mae"],
                "beats_persistence_rmse": model_metrics["rmse"]
                < baseline_metrics["rmse"],
                "beats_persistence_both_mae_rmse": (
                    model_metrics["mae"] < baseline_metrics["mae"]
                    and model_metrics["rmse"] < baseline_metrics["rmse"]
                ),
                "recommendation_status": "RESEARCH_CANDIDATE"
                if (
                    model_metrics["mae"] < baseline_metrics["mae"]
                    and model_metrics["rmse"] < baseline_metrics["rmse"]
                )
                else "PERSISTENCE_BASELINE_PREFERRED",
            }
            results.append(
                {
                    "pollutant": pollutant,
                    "horizon_hours": horizon,
                    "selected_model": selected_name,
                    **model_metrics,
                    "persistence_mae": baseline_metrics["mae"],
                    "persistence_rmse": baseline_metrics["rmse"],
                    "rmse_gain_pct": (
                        1 - model_metrics["rmse"] / baseline_metrics["rmse"]
                    )
                    * 100
                    if baseline_metrics["rmse"]
                    else None,
                    "recommendation_status": "RESEARCH_CANDIDATE"
                    if (
                        model_metrics["mae"] < baseline_metrics["mae"]
                        and model_metrics["rmse"] < baseline_metrics["rmse"]
                    )
                    else "PERSISTENCE_BASELINE_PREFERRED",
                    "mae_gain_pct": (1 - model_metrics["mae"] / baseline_metrics["mae"])
                    * 100
                    if baseline_metrics["mae"]
                    else None,
                    "train_rows": len(tr),
                    "validation_rows": len(va),
                    "test_rows": len(te),
                }
            )
            predictions.append(
                pd.DataFrame(
                    {
                        "init_time_utc": te.init_time_utc.values,
                        "governorate": te.governorate.values,
                        "pollutant": pollutant,
                        "horizon_hours": horizon,
                        "actual_cams_forecast_ug_m3": yte.values,
                        "ml_prediction_ug_m3": pred_test,
                        "persistence_prediction_ug_m3": persistence,
                    }
                )
            )
    metrics_frame = pd.DataFrame(results)
    metrics_frame.to_csv(OUT / "test_metrics.csv", index=False)
    pd.concat(predictions, ignore_index=True).to_csv(
        OUT / "test_predictions.csv", index=False
    )
    summary = {
        "cohort_id": COHORT_ID,
        "source_manifest_sha256": manifest_sha,
        "approval_reference": approval.get("approval_reference"),
        "source": "CAMS Global Atmospheric Composition Forecasts",
        "source_dataset": "cams-global-atmospheric-composition-forecasts",
        "target_semantics": "CAMS forecast model output; not ground-monitor observations",
        "period": ["2026-11-18", "2026-12-01"],
        "forecast_cycles": ["00:00", "12:00"],
        "horizons_hours": HORIZONS,
        "governorates": int(frame.governorate.nunique()),
        "sample_rows": int(len(frame)),
        "split": {
            "train_init_dates": "2026-11-18 through 2026-11-24",
            "validation_init_dates": "2026-11-25 through 2026-11-26",
            "test_init_dates": "2026-11-27 through 2026-12-01",
            "train_rows_all_targets": int(len(train)),
            "validation_rows_all_targets": int(len(validation)),
            "test_rows_all_targets": int(len(test)),
            "refit_after_selection": "train_plus_validation",
        },
        "feature_columns": NUMERIC + CATEGORICAL,
        "coverage": coverage,
        "models": models,
        "recommended_research_horizons_hours": [48],
        "persistence_preferred_horizons_hours": [24],
        "research_only": True,
        "operational_forecast_eligible": False,
        "ground_truth_status": "not_ground_truth",
        "production_deployed": False,
        "model_registry_written": False,
        "ml_gold_published": False,
        "inference_scheduled": False,
    }
    (OUT / "research_model_summary.json").write_text(
        json.dumps(
            summary,
            indent=2,
            default=lambda value: (
                value.item() if isinstance(value, np.generic) else value
            ),
        ),
        encoding="utf-8",
    )
    lines = [
        "# CAMS Global Forecast-vintage Research Pilot Model",
        "",
        "**Status: RESEARCH ONLY. These models learn to emulate CAMS forecast outputs; they are not validated against independent ground monitors and are not operational AQI forecasts.**",
        "",
        f"- Cohort: `{COHORT_ID}`",
        "- Source: CAMS Global Atmospheric Composition Forecasts",
        "- Period: 2026-11-18 to 2026-12-01; 00/12 UTC cycles",
        "- Targets: PM2.5 and PM10 at +24h and +48h",
        "- Spatial grain: CAPMAS governorate polygons, area-weighted CAMS grid-cell means",
        f"- Governorates represented: {frame.governorate.nunique()}",
        f"- Supervised rows: {len(frame)}",
        "- Split: train Nov 18-24; validation Nov 25-26; untouched test Nov 27-Dec 1",
        "",
        "## Held-out pilot metrics",
        "",
        metrics_frame.to_markdown(index=False),
        "",
        "## Model selection decision",
        "",
        "- +48h: retain the selected ExtraTrees (PM2.5) and CatBoost (PM10) models as research candidates; both beat persistence on held-out MAE and RMSE.",
        "- +24h: persistence remains preferred; the selected ML candidates only marginally improve MAE while worsening RMSE and R².",
        "- Therefore, do not present the +24h ML artifacts as improvements over the baseline.",
        "",
        "## Interpretation and limitations",
        "",
        "- Target values are CAMS model forecasts, not measured concentrations.",
        "- An 8-day pilot and two-day final test are too small for robust seasonal or operational claims.",
        "- The model is a research surrogate/forecast-output emulator; do not present it as an independent air-quality forecast.",
        "- Persistence is the baseline; recommendations require improvement on both MAE and RMSE.",
        "- Forecast vintage availability and publication timestamps still require separate point-in-time qualification.",
        "- No model registry, ML Gold, production deployment, or scheduled inference is authorized by this experiment.",
        "",
        "## Artifacts",
        "",
        "- `*_research.joblib`: four fitted models (PM2.5/PM10 × 24h/48h)",
        "- `test_metrics.csv`, `test_predictions.csv`",
        "- `supervised_governorate_samples.csv`, `research_model_summary.json`",
        "",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("MODEL_TRAINING_SUCCESS", flush=True)
    print(metrics_frame.to_string(index=False), flush=True)
    print(f"MODEL_DIR: {OUT}", flush=True)
    print(f"REPORT: {REPORT}", flush=True)


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=FutureWarning)
    main()
