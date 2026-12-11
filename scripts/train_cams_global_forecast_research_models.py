from __future__ import annotations

import json
import math
import pathlib
import warnings

import joblib
import numpy as np
import pandas as pd
import xarray as xr
from catboost import CatBoostRegressor
from shapely.geometry import Point, shape
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA_DIR = (
    ROOT
    / "data/staging/research/cams_global_forecast_vintage_pilot_20261101_20261114_v2"
)
GEOJSON = ROOT / "data/reference/geography/capmas_governorates_2017.geojson"
COHORT_ID = "cams_global_forecast_20261101_20261114_v2"
OUT = ROOT / "07_Machine_Learning/Models/research/cams_global_forecast" / COHORT_ID
REPORT = ROOT / "docs/reports/ML_CAMS_GLOBAL_FORECAST_PILOT_MODEL_20261210.md"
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


def variable_array(ds, name, lead_index):
    if name not in ds.data_vars:
        return None
    da = ds[name]
    indexers = {}
    if "forecast_reference_time" in da.dims:
        indexers["forecast_reference_time"] = 0
    if "forecast_period" in da.dims:
        indexers["forecast_period"] = lead_index
    values = np.asarray(da.isel(indexers).values, dtype=float)
    if values.ndim != 2:
        raise ValueError(f"{name} expected 2D lat/lon slice, got {values.shape}")
    return values


def aggregate_grid(values, latitudes, longitudes, polygon_rows):
    result = {}
    for row in polygon_rows:
        mask = np.zeros(values.shape, dtype=bool)
        for i, lat in enumerate(latitudes):
            for j, lon in enumerate(longitudes):
                if row["geometry"].covers(Point(float(lon), float(lat))):
                    mask[i, j] = True
        selected = values[mask]
        finite = np.isfinite(selected)
        if finite.any():
            weights = np.cos(
                np.deg2rad(
                    np.repeat(latitudes[:, None], len(longitudes), axis=1)[mask][finite]
                )
            )
            result[row["name"]] = float(np.average(selected[finite], weights=weights))
        else:
            result[row["name"]] = np.nan
    return result


def build_rows():
    polygons = load_polygons()
    files = sorted(DATA_DIR.glob("*.nc"))
    if len(files) < 4:
        raise RuntimeError(
            f"Expected at least 4 downloaded run files; found {len(files)}"
        )
    records = []
    coverage = []
    for path in files:
        with xr.open_dataset(path, decode_timedelta=True) as ds:
            required = ["pm2p5", "pm10", *WEATHER]
            missing = [name for name in required if name not in ds.data_vars]
            if missing:
                raise RuntimeError(f"{path.name}: missing variables {missing}")
            lat = np.asarray(ds["latitude"].values, dtype=float)
            lon = np.asarray(ds["longitude"].values, dtype=float)
            steps = np.asarray(ds["forecast_period"].values)
            lead_hours = np.rint(steps / np.timedelta64(1, "h")).astype(int)
            ref = pd.Timestamp(
                np.asarray(ds["forecast_reference_time"].values).reshape(-1)[0]
            )
            lookup = {int(value): i for i, value in enumerate(lead_hours)}
            if not {0, *HORIZONS}.issubset(lookup):
                raise RuntimeError(f"{path.name}: missing one of leads {HORIZONS}")
            arrays = {}
            for variable in required:
                arrays[variable] = {
                    lead: variable_array(ds, variable, lookup[lead])
                    for lead in [0, *HORIZONS]
                }
            # Convert CAMS mass concentration from kg m-3 to micrograms m-3.
            for variable in ["pm2p5", "pm10"]:
                for lead in [0, *HORIZONS]:
                    arrays[variable][lead] = arrays[variable][lead] * 1e9
            init_features = {
                "pm25_init_ug_m3": aggregate_grid(
                    arrays["pm2p5"][0], lat, lon, polygons
                ),
                "pm10_init_ug_m3": aggregate_grid(
                    arrays["pm10"][0], lat, lon, polygons
                ),
                "t2m_init_k": aggregate_grid(arrays["t2m"][0], lat, lon, polygons),
                "d2m_init_k": aggregate_grid(arrays["d2m"][0], lat, lon, polygons),
                "u10_init_ms": aggregate_grid(arrays["u10"][0], lat, lon, polygons),
                "v10_init_ms": aggregate_grid(arrays["v10"][0], lat, lon, polygons),
                "sp_init_pa": aggregate_grid(arrays["sp"][0], lat, lon, polygons),
            }
            targets = {
                (pollutant, horizon): aggregate_grid(
                    arrays[var][horizon], lat, lon, polygons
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


def main():
    OUT.mkdir(parents=True, exist_ok=False)
    frame, coverage = build_rows()
    frame["init_date"] = pd.to_datetime(frame["init_date"])
    train = frame[frame["init_date"] <= "2026-11-10"]
    validation = frame[frame["init_date"].between("2026-11-11", "2026-11-12")]
    test = frame[frame["init_date"].between("2026-11-13", "2026-11-14")]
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
            tr = subset[subset.init_date <= "2026-11-10"]
            va = subset[subset.init_date.between("2026-11-11", "2026-11-12")]
            te = subset[subset.init_date.between("2026-11-13", "2026-11-14")]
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
                candidate_scores, key=lambda name: candidate_scores[name]["mae"]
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
            }
            results.append(
                {
                    "pollutant": pollutant,
                    "horizon_hours": horizon,
                    "selected_model": selected_name,
                    **model_metrics,
                    "persistence_mae": baseline_metrics["mae"],
                    "persistence_rmse": baseline_metrics["rmse"],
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
        "source": "CAMS Global Atmospheric Composition Forecasts",
        "source_dataset": "cams-global-atmospheric-composition-forecasts",
        "target_semantics": "CAMS forecast model output; not ground-monitor observations",
        "period": ["2026-11-01", "2026-11-14"],
        "forecast_cycles": ["00:00", "12:00"],
        "horizons_hours": HORIZONS,
        "governorates": int(frame.governorate.nunique()),
        "sample_rows": int(len(frame)),
        "split": {
            "train_init_dates": "2026-11-01 through 2026-11-10",
            "validation_init_dates": "2026-11-11 through 2026-11-12",
            "test_init_dates": "2026-11-13 through 2026-11-14",
            "train_rows_all_targets": int(len(train)),
            "validation_rows_all_targets": int(len(validation)),
            "test_rows_all_targets": int(len(test)),
            "refit_after_selection": "train_plus_validation",
        },
        "feature_columns": NUMERIC + CATEGORICAL,
        "coverage": coverage,
        "models": models,
        "research_only": True,
        "operational_forecast_eligible": False,
        "ground_truth_status": "not_ground_truth",
        "production_deployed": False,
        "model_registry_written": False,
        "ml_gold_published": False,
        "inference_scheduled": False,
    }
    (OUT / "research_model_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    lines = [
        "# CAMS Global Forecast-vintage Research Pilot Model",
        "",
        "**Status: RESEARCH ONLY. These models learn to emulate CAMS forecast outputs; they are not validated against independent ground monitors and are not operational AQI forecasts.**",
        "",
        f"- Cohort: `{COHORT_ID}`",
        "- Source: CAMS Global Atmospheric Composition Forecasts",
        "- Period: 2026-11-01 to 2026-11-14; 00/12 UTC cycles",
        "- Targets: PM2.5 and PM10 at +24h and +48h",
        "- Spatial grain: CAPMAS governorate polygons, area-weighted CAMS grid-cell means",
        f"- Governorates represented: {frame.governorate.nunique()}",
        f"- Supervised rows: {len(frame)}",
        "- Split: train through Nov 10; validation Nov 11-12; untouched pilot test Nov 13-14",
        "",
        "## Held-out pilot metrics",
        "",
        metrics_frame.to_markdown(index=False),
        "",
        "## Interpretation and limitations",
        "",
        "- Target values are CAMS model forecasts, not measured concentrations.",
        "- A 14-day pilot and two-day final test are too small for robust seasonal or operational claims.",
        "- The model is a research surrogate/forecast-output emulator; do not present it as an independent air-quality forecast.",
        "- Persistence is the baseline. A candidate that does not beat persistence should not be selected for that target/horizon.",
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
