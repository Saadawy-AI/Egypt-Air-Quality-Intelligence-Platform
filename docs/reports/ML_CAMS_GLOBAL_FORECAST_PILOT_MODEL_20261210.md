# CAMS Global Forecast-vintage Research Pilot Model

**Status: RESEARCH ONLY. These models learn to emulate CAMS forecast outputs; they are not validated against independent ground monitors and are not operational AQI forecasts.**

- Cohort: `cams_global_forecast_20261110_20261117_v3`
- Source: CAMS Global Atmospheric Composition Forecasts
- Period: 2026-11-10 to 2026-11-17; 00/12 UTC cycles
- Targets: PM2.5 and PM10 at +24h and +48h
- Spatial grain: CAPMAS governorate polygons, area-weighted CAMS grid-cell means
- Governorates represented: 26
- Supervised rows: 1664
- Split: train through Nov 14; validation Nov 15; untouched pilot test Nov 16-17

## Held-out pilot metrics

| pollutant   |   horizon_hours | selected_model   |   rows |      mae |    rmse |       r2 |      bias |   persistence_mae |   persistence_rmse |   rmse_gain_pct | recommendation_status          |   mae_gain_pct |   train_rows |   validation_rows |   test_rows |
|:------------|----------------:|:-----------------|-------:|---------:|--------:|---------:|----------:|------------------:|-------------------:|----------------:|:-------------------------------|---------------:|-------------:|------------------:|------------:|
| PM25        |              24 | CatBoost         |    104 |  7.85405 | 13.689  | 0.503176 |  -3.06025 |           7.89822 |            13.0176 |        -5.15809 | PERSISTENCE_BASELINE_PREFERRED |       0.559294 |          260 |                52 |         104 |
| PM25        |              48 | ExtraTrees       |    104 | 10.8782  | 16.2801 | 0.343983 |   1.21471 |          11.8959  |            18.8059 |        13.4307  | RESEARCH_CANDIDATE             |       8.55438  |          260 |                52 |         104 |
| PM10        |              24 | CatBoost         |    104 | 36.1191  | 78.7303 | 0.624372 | -15.3692  |          36.6766  |            74.7981 |        -5.25709 | PERSISTENCE_BASELINE_PREFERRED |       1.52019  |          260 |                52 |         104 |
| PM10        |              48 | CatBoost         |    104 | 52.4107  | 87.8695 | 0.368402 |  20.0448  |          56.2395  |           105.718  |        16.8828  | RESEARCH_CANDIDATE             |       6.80801  |          260 |                52 |         104 |

## Model selection decision

- +48h: retain the selected ExtraTrees (PM2.5) and CatBoost (PM10) models as research candidates; both beat persistence on held-out MAE and RMSE.
- +24h: persistence remains preferred; the selected ML candidates only marginally improve MAE while worsening RMSE and R².
- Therefore, do not present the +24h ML artifacts as improvements over the baseline.

## Interpretation and limitations

- Target values are CAMS model forecasts, not measured concentrations.
- An 8-day pilot and two-day final test are too small for robust seasonal or operational claims.
- The model is a research surrogate/forecast-output emulator; do not present it as an independent air-quality forecast.
- Persistence is the baseline; recommendations require improvement on both MAE and RMSE.
- Forecast vintage availability and publication timestamps still require separate point-in-time qualification.
- No model registry, ML Gold, production deployment, or scheduled inference is authorized by this experiment.

## Artifacts

- `*_research.joblib`: four fitted models (PM2.5/PM10 × 24h/48h)
- `test_metrics.csv`, `test_predictions.csv`
- `supervised_governorate_samples.csv`, `research_model_summary.json`

## Spatial support audit

- The 0.4° grid has cell centres inside 26 of 27 CAPMAS governorate polygons.
- Damietta has no in-polygon grid centre at this resolution and was excluded; no outside-cell value was substituted.
- Alexandria, Cairo and Port Said have only one in-polygon grid centre each, so their spatial representativeness is limited.
- The model is therefore not a complete 27-governorate national product.

All MAE/RMSE/bias values are in µg/m³.
