# CAMS Global Forecast-vintage Research Pilot Model

**Status: RESEARCH ONLY. These models learn to emulate CAMS forecast outputs; they are not validated against independent ground monitors and are not operational AQI forecasts.**

- Cohort: `cams_global_forecast_extension_20261118_20261125_v1`
- Source: CAMS Global Atmospheric Composition Forecasts
- Period: 2026-11-18 to 2026-11-25; 00/12 UTC cycles
- Targets: PM2.5 and PM10 at +24h and +48h
- Spatial grain: CAPMAS governorate polygons, area-weighted CAMS grid-cell means
- Governorates represented: 26
- Supervised rows: 1664
- Split: train Nov 18-21; validation Nov 22-23; untouched test Nov 24-25

## Held-out pilot metrics

| pollutant   |   horizon_hours | selected_model   |   rows |      mae |     rmse |        r2 |      bias |   persistence_mae |   persistence_rmse |   rmse_gain_pct | recommendation_status          |   mae_gain_pct |   train_rows |   validation_rows |   test_rows |
|:------------|----------------:|:-----------------|-------:|---------:|---------:|----------:|----------:|------------------:|-------------------:|----------------:|:-------------------------------|---------------:|-------------:|------------------:|------------:|
| PM25        |              24 | CatBoost         |    104 |  9.57414 |  14.4027 |  0.516459 |  -1.53225 |           9.45275 |            14.7202 |         2.15749 | PERSISTENCE_BASELINE_PREFERRED |       -1.28419 |          208 |               104 |         104 |
| PM25        |              48 | ExtraTrees       |    104 | 10.5221  |  15.8591 | -0.136619 |   5.11603 |          11.6259  |            17.8602 |        11.2047  | RESEARCH_CANDIDATE             |        9.49435 |          208 |               104 |         104 |
| PM10        |              24 | CatBoost         |    104 | 47.3198  |  90.4226 |  0.528066 | -26.1574  |          55.3967  |           103.822  |        12.9063  | RESEARCH_CANDIDATE             |       14.5801  |          208 |               104 |         104 |
| PM10        |              48 | ExtraTrees       |    104 | 59.9651  | 104.715  | -0.600953 |  39.4229  |          64.0014  |           125.324  |        16.4449  | RESEARCH_CANDIDATE             |        6.30654 |          208 |               104 |         104 |

## Model selection decision

- PM2.5 +48h (ExtraTrees): research candidate; MAE improves 9.49% and RMSE 11.20% versus persistence, but R² is negative (-0.137).
- PM10 +48h (ExtraTrees): research candidate; MAE improves 6.31% and RMSE 16.44%, but R² is negative (-0.601).
- PM10 +24h (CatBoost): research candidate; MAE improves 14.58% and RMSE 12.91% versus persistence (R² 0.528).
- PM2.5 +24h (CatBoost): persistence remains preferred under the predeclared both-metrics gate; ML MAE is 1.28% worse while RMSE is 2.16% better (R² 0.516).
- The two negative R² results and two-day holdout materially limit the +48h candidates; they are not operationally qualified.

## Governorate diagnostics

Per-governorate MAE, RMSE, and bias for ML and persistence are in `test_governorate_metrics.csv`. The two-day holdout yields only four issue cycles per task; governorate slices are descriptive and highly noisy.

## Interpretation and limitations

- Target values are CAMS model forecasts, not measured concentrations.
- An 8-day pilot and two-day final test are too small for robust seasonal or operational claims.
- The model is a research surrogate/forecast-output emulator; do not present it as an independent air-quality forecast.
- Persistence is the baseline; recommendations require improvement on both MAE and RMSE.
- Forecast vintage availability and publication timestamps still require separate point-in-time qualification.
- No model registry, ML Gold, production deployment, or scheduled inference is authorized by this experiment.

## Artifacts

- `*_research.joblib`: four fitted models (PM2.5/PM10 × 24h/48h)
- `test_metrics.csv`, `test_predictions.csv`, `test_governorate_metrics.csv`
- `supervised_governorate_samples.csv`, `research_model_summary.json`
