# Forecasting Implementation Gap — 2026-12-05

## Executive finding

The OLAP forecasting schema is designed, but the production forecasting workflow is not implemented yet. Do not describe the platform as publishing seven-day air-quality and weather forecasts until the gaps below are closed.

Live OLAP inspection on 2026-12-05 returned:

| Forecast object | Live rows |
|---|---:|
| `forecasting.forecast_runs` | 0 |
| `forecasting.fact_forecast_values_hourly` | 0 |
| `forecasting.fact_forecast_values_period` | 0 |
| `forecasting.forecast_verification` | 0 |

The live warehouse has 37 table relations, and the obsolete `ml.model_deployments` table is absent as intended.

## What currently exists

1. `airflow/dags/egypt_air_quality_ml.py` schedules a weekly PM2.5 candidate training/evaluation run and registers model metadata, evaluation metrics and artifact metadata in OLAP.
2. `07_Machine_Learning/Training/train_pm25.py` trains a one-hour-ahead rolling model and evaluates it against a naive persistence baseline. A qualified candidate is not automatically deployed.
3. `07_Machine_Learning/Training/experiment_pm25_weather.py` is explicitly research-only and uses historical ERA5-Land reanalysis. Its metadata says no forecast vintage is available and `production_deployed=false`.
4. `07_Machine_Learning/Inference/README.md` states that production inference adapters are not implemented and candidate models are not approved for production deployment.
5. Both Open-Meteo ingestion clients currently request `forecast_days=2`.
6. `normalize_meteo_records` preserves the valid timestamp but does not preserve the provider forecast issue/vintage timestamp or provider model version.
7. Spark Gold aggregates Open-Meteo rows into generic model-output hourly aggregates, and the Gold loader routes them to `core.fact_air_quality_model_hourly` or `weather.fact_weather_model_hourly`. The current flow does not populate `forecasting.fact_provider_forecast_hourly`.

## Consequences

- Provider forecast revisions/vintages cannot be compared historically from the current Gold representation.
- The forecast fact tables and verification table are empty in the live warehouse.
- No production weather-forecast model or inference path was found.
- The current PM2.5 candidate is one-hour-ahead; recursive seven-day inference has not been implemented or qualified.
- The schema's 21 local-period and 168 hourly completeness expectations are not currently exercised by a publishing pipeline.

## Required implementation sequence

1. **Preserve provider forecast vintage.** Extend the ingestion contract to retain provider model name/version, issued-at UTC, valid-at UTC, source units and retrieval metadata. Do not infer issue time from ingestion time.
2. **Separate provider forecasts from observations/model aggregates.** Load provider forecast snapshots into `forecasting.fact_provider_forecast_hourly`; do not collapse them into the generic model-estimate facts.
3. **Define approved model eligibility.** Inference must use an explicitly approved/production model version. Candidate training remains separate from deployment/publishing.
4. **Implement air-quality inference.** Decide whether the PM2.5 model is suitable for recursive 168-hour inference, retrain for the required horizon, or use a direct multi-horizon model. Evaluate drift and uncertainty by governorate; do not assume one-hour holdout performance proves seven-day performance.
5. **Implement weather forecasting.** Choose a validated weather model or preserve provider weather forecasts as provider forecasts. The historical reanalysis experiment is not a production weather forecast.
6. **Generate period forecasts.** Define and version the three Cairo-local periods. If period values are derived from hourly values, document the aggregation method and preserve the hourly source rows.
7. **Enforce completeness before publish.** Require 21 period values and/or 168 hourly values per run, governorate, target metric and quantile before marking a run validated/published. Partial runs must remain failed/incomplete and must not appear as complete forecasts.
8. **Verify forecasts.** Match forecast vintages to later actual observations using a documented tolerance and stable actual-fact reference. Populate verification only after the actual window has closed.
9. **Add end-to-end tests.** Cover retries/idempotency, revised provider vintages, DST transitions, missing intervals, duplicate valid times, multiple quantiles, and model-version changes.

## Guardrails

- Keep model training/evaluation metadata and forecast analytics in OLAP.
- Keep deployment lifecycle, endpoint health and publish-job operational state in OLTP if/when those capabilities are introduced.
- Do not add cross-database foreign keys.
- Do not increase the Open-Meteo request horizon from two to seven days until provider vintage metadata and the correct provider-forecast loading path are implemented; otherwise the longer horizon would still be stored under the wrong semantic grain.
- The canonical schema remains authoritative. This report records implementation status; it does not create synthetic forecast rows or claim forecast readiness.


## Research evaluator progress — 2026-12-08

Added `07_Machine_Learning/Training/evaluate_pm25_horizons.py` as an offline, research-only direct multi-horizon qualification harness. It evaluates 1/6/12/24/48/72/120/168-hour targets against a persistence baseline, aligns labels by exact UTC timestamps (so gaps are not bridged), enforces a chronological split with training labels strictly before the holdout cutoff, and reports governorate-level metrics. It never publishes forecasts or deploys/registers models. Four new unit tests and the existing PM2.5 training tests pass (10 total).

The experiment has not been run against project observations because the current Gold training product path is absent/empty in the active Spark container and no local Silver DWH Parquet dataset is available. This tool is not evidence that any horizon is qualified. Do not promote a candidate or enable forecast publishing based on unit tests alone.
