# EAQI Step 3 — Five-Day Research Model Training

**Date:** 10 December 2026
**Status:** **TRAINED — RESEARCH EMULATION ONLY — NOT OPERATIONALLY RELEASED**

## 1. What was trained

Two separate regression models were trained for the agreed five-day target grid:

- PM2.5 — CatBoostRegressor
- PM10 — CatBoostRegressor

Product-shaped research grid:

`26 governorates × 5 Cairo-local dates × 3 periods × 2 pollutants = 780 predictions per complete issue batch`

Damietta remains excluded. PM2.5 and PM10 are predicted separately in µg/m³. The three time windows are Morning 06:00–12:00, Midday 12:00–18:00, and Evening/Night 18:00–06:00 on the next Cairo-local date.

## 2. Training cohort and protocol

Dataset snapshot: `b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2`

| Property | Value |
|---|---:|
| Total rows | 81,120 |
| Rows per target | 40,560 |
| Governorates | 26 |
| Historical issue origins | 104 |
| Forecast origins train / validation / test | 72 / 16 / 16 |
| Rows per target train | 28,080 |
| Rows per target validation | 6,240 |
| Rows per target test | 6,240 |
| Feature columns | 37 |

Feature source: archived NOAA GFS 0.25° weather predictors.
Target source: CAMS EAC4 modeled-reanalysis PM2.5 / PM10 period means. These are not measured station concentrations.

Four candidate learners were compared on the validation split: Extra Trees, HistGradientBoosting, CatBoost, and XGBoost. The selected model for each pollutant was chosen by the lowest validation RMSE, with MAE as the tie-breaker. The selected CatBoost model was then refitted on train + validation and evaluated on the chronological test partition. The test partition was not used to select this run's candidates. However, this same chronological test window had already been evaluated by an earlier project model run; it is not a globally untouched evaluation window across the entire repository. The 104 issue origins in the historical source cohort are weekly cycles, not daily production origins.

## 3. Held-out test results

All errors are in µg/m³.

| Target | Model MAE | Baseline MAE | MAE improvement | Model RMSE | Baseline RMSE | RMSE improvement | Model R² |
|---|---:|---:|---:|---:|---:|---:|---:|
| PM2.5 | 12.8435 | 13.7101 | **6.32%** | 19.7055 | 21.5679 | **8.63%** | 0.6730 |
| PM10 | 18.7032 | 20.5288 | **8.89%** | 28.4632 | 31.4909 | **9.61%** | 0.6587 |

Both selected models beat the governorate × period × month seasonal baseline on both MAE and RMSE in the held-out cohort.

The improvement is aggregate, not uniform for every governorate/target-day slice. The detailed test metrics by governorate, period, and target day are saved beside the model artifacts. PM2.5 day 3 is one small exception where RMSE is marginally worse than the seasonal baseline despite lower MAE. The test cohort contains 16 historical issue origins. A previous model's holdout metrics for this same cohort existed before this run; this run's own candidate selection was based on validation, but the time window should not be described as wholly unseen across all project experiments.

## 4. Working inference test

The model is loadable and inference works through both the Python API and command-line adapter:

`python -m ml.inference.predict_eaqi_five_day_research --input-csv <features.csv> --output-csv <predictions.csv>`

A complete historical held-out batch passed:

| Smoke check | Result |
|---|---:|
| Input rows | 780 |
| Output rows | 780 |
| Governorates | 26 |
| Target dates | 5 |
| Periods | 3 |
| PM2.5 predictions | 390 |
| PM10 predictions | 390 |
| Non-finite / negative predictions | 0 |

Smoke-test input and prediction files are included in the model directory. The tested issue origin is **21 December 2025**. This proves that the model artifacts load and the predictor returns the agreed five-day grid when given the required features. It is not a current-date forecast.

## 5. What is ready, and what is still needed for a current forecast

The trained model and inference adapter are ready to receive a forecast feature batch. The adapter expects the exact 37-column NOAA GFS governorate-period feature contract plus a pollutant field. It does not read raw GFS grid files or aggregate them automatically.

Tomorrow's ingestion must create the future feature rows using the same transformations, units, governorate one-hot mapping, period flags, calendar encoding, forecast initialization, and lead-time definitions as the training cohort. Once that input batch is available, the CLI can produce a five-day PM2.5/PM10 prediction file. Until then, no fresh future forecast has been generated.

## 6. Important restrictions

- CAMS EAC4 is modeled reanalysis, not independent ground-station truth.
- Historical NOAA GFS provider publication/availability time is not verified.
- All 81,120 rows remain point-in-time ineligible and operationally ineligible.
- These models are research emulators, not operationally validated Egyptian air-quality forecasts.
- No AQI conversion, health-risk label, or public-health alert is produced.
- No model registry, ML Gold publication, production serving, scheduled inference, or deployment was performed.

A separate research-training approval record was created for this exact derived snapshot. The original dataset manifest remains unchanged and unapproved for training.

## 7. Artifacts

Model directory:

`07_Machine_Learning/Models/research/eaqi_five_day_emulation/b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2/`

Key files:

- `eaqi_pm25_five_day_research.joblib`
- `eaqi_pm10_five_day_research.joblib`
- `model_bundle.json`
- `README.md`
- `smoke_test_input_latest_heldout_origin.csv`
- `smoke_test_predictions_latest_heldout_origin.csv`
- `cli_smoke_predictions.csv`
- `pm25_test_predictions.csv`, `pm10_test_predictions.csv`
- Stratified test metric CSVs and `stratified_test_metrics.json`

Model bundle ZIP:

`07_Machine_Learning/Models/research/eaqi_five_day_emulation/b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2/EAQI_Five_Day_26Gov_Research_Model_Bundle.zip`

ZIP SHA-256: `aba8a84ae6f227b577640837add8b29fa39d0f213943c499cd6cffdedad52769`

Training runner: `ml/training/train_eaqi_five_day_research.py`
Inference module: `ml/inference/predict_eaqi_five_day_research.py`
Scoped research approval: `ml/training/training_release_approval_eaqi_five_day_research.json`

## 8. Verification

- Training-release gate: PASS for this exact research snapshot.
- Ruff: PASS on new training and inference code.
- `compileall`: PASS.
- Focused inference unit tests: **5 passed**.
- Full 780-row historical inference smoke test: PASS.
- CLI inference smoke test: PASS.
- Model artifacts and manifest hashes checked by the inference loader.

**Final decision:** Step 3 has a trained, executable five-day research model pair. It is suitable for a controlled prototype and for integration with tomorrow's validated GFS ingestion output. It is not yet an operational forecast release.
