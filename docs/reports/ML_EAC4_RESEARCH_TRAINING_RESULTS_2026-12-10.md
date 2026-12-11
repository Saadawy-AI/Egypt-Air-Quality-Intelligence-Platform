# EAQI EAC4 Research Training Results — 2026-12-10

## Release scope
- Decision: approved retrospective research training only.
- Approver: Muhammad Mostafa Saadawy.
- Approval reference: explicit user authorization in ChatGPT conversation, 2026-12-10.
- Dataset snapshot: `8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a`.
- Dataset manifest SHA-256: `b7a902c9f1957b5872327c72502bcc0a6d00c154eb9b853841bbe48088916d10`.
- Cohort: CAMS EAC4 modeled reanalysis, 27 governorates, 2024–2025.
- Rows: 117,990 total; 47 features; PM2.5 and PM10 trained independently.
- Split per pollutant: 41,283 train / 8,856 validation / 8,856 test.

## Training protocol
- Candidate estimators: HistGradientBoostingRegressor and ExtraTreesRegressor.
- Selection: validation RMSE, with MAE as tie-breaker.
- Final fit: train + validation only.
- Test: held-out chronological test partition, not used for model selection.
- Baseline: governorate-by-period climatology estimated from training data (and train+validation for final test comparison).
- Final selected estimator for both targets: HistGradientBoostingRegressor.
- Metrics: concentration units are µg/m³; report MAE, RMSE, and R².

## Held-out test results

| Target | Model MAE | Baseline MAE | MAE improvement | Model RMSE | Baseline RMSE | RMSE improvement | Model R² |
|---|---:|---:|---:|---:|---:|---:|---:|
| PM2.5 | 13.9592 | 16.6937 | 16.38% | 21.2762 | 26.6402 | 20.13% | 0.6368 |
| PM10 | 20.6689 | 25.1573 | 17.84% | 30.9315 | 38.7333 | 20.14% | 0.6173 |

Both models beat the climatology baseline on held-out MAE and RMSE. This passes the runner's baseline comparison gate and qualifies both artifacts for research review only.

## Artifacts
- `07_Machine_Learning/Models/research/eac4_reanalysis/8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a/eac4_pm25_research.joblib`
- `07_Machine_Learning/Models/research/eac4_reanalysis/8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a/eac4_pm10_research.joblib`
- Per-target JSON metadata and `research_experiment_summary.json` are colocated with the model artifacts.
- Approval file: `ml/training/training_release_approval.json`.
- Original pre-approval manifest backup: `D:\Projects\EAQI_LOCAL_BACKUP_20261210\cams_eac4_feature_manifest_pre_research_approval_20261210.json`.

## Limitations and non-authorizations
- CAMS EAC4 values are modeled reanalysis, not ground-monitor observations.
- Historical point-in-time availability of lagged predictors at a real forecast issue time remains unproven.
- These results are retrospective reconstruction results, not operational forecast skill.
- No operational deployment, model registry write, ML Gold publication, Databricks serving, or inference schedule was performed or authorized.
- No Git commit or push was performed.

## Next validation work
1. Add independent station-observation evaluation using sufficiently broad, quality-controlled OpenAQ/official ground observations; preserve source identity and coverage limitations.
2. Qualify archived forecast-vintage inputs with initialization, lead, retrieval/availability timestamps, provider run IDs, and strict as-of joins before operational forecast experiments.
3. Report performance by governorate, season/period, pollutant, and temporal segment; assess residual bias and spatial generalization.
4. Compare against persistence and stronger seasonal baselines; add uncertainty intervals and calibration diagnostics.
5. Only after those gates pass, prepare a separate operational model release review.
