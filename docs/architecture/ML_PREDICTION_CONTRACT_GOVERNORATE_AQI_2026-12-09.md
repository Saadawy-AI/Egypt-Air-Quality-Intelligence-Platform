# EAQI ML Prediction Contract — Governorate AQI Forecasting

**Decision date:** 2026-12-09  
**Status:** Business target approved; data-readiness and technical qualification still required  
**Primary task:** Multi-horizon time-series regression  
**Execution standard:** Databricks Serverless + PySpark + Delta Lake on ADLS Gen2 + Unity Catalog  
**Consumer:** Streamlit forecast experience

## 1. Approved user experience

The user selects:
- One of the 27 Egyptian governorates.
- One of the next seven Cairo-local calendar dates: tomorrow through today +7 (inclusive). The forecast issue date is not one of the selectable dates unless the product explicitly adds a separate “today” option.

The application returns three forecasts for that date:
- Early period: 00:00–08:00 Africa/Cairo.
- Day period: 08:00–16:00 Africa/Cairo.
- Evening/night period: 16:00–24:00 Africa/Cairo.

For each period, show:
- Predicted US AQI as the primary numeric result.
- User-facing risk group and a concise health recommendation.
- Predicted PM2.5 concentration (µg/m³) as a secondary result only if its separate target model passes data-readiness and release gates.
- Uncertainty interval or a clearly named confidence/uncertainty indicator, only after it has been calibrated and validated.
- Optionally show the period's expected mean AQI as context, while using the period maximum for the conservative risk alert.

The product should also show the highest-risk period for the selected day and a seven-day overview. Optional comparison between governorates and alerts are downstream product features, not prerequisites for the first model.

## 2. Approved prediction target

### Primary target: US AQI regression

- Target variable: maximum valid hourly US AQI within each 8-hour governorate-period window.
- Unit: dimensionless US AQI index points.
- Task: regression; convert the predicted numeric value into a risk category after inference.
- Entity: governorate, using a stable, versioned governorate key.
- Temporal grain: one governorate × local calendar date × one of three 8-hour periods.
- Forecast horizon: up to seven days ahead, with lead time recorded at the period level.
- Prediction cadence: produce all available governorate-period forecasts for the rolling seven-day horizon.
- Timezone: IANA `Africa/Cairo`; preserve UTC instants in storage and derive local windows using timezone-aware conversion. Never hard-code UTC+2 because DST may apply.

Why period maximum: it gives a conservative risk signal and avoids hiding a short high-pollution episode behind an 8-hour mean. It is a custom product aggregation of hourly AQI values, not a claim that the result is an official EPA daily AQI calculation. Retain hourly source values and aggregation metadata so the result is reproducible.

### Secondary target: PM2.5 regression

- Target: maximum hourly PM2.5 concentration within the same governorate-period window, with period mean optionally retained as a descriptive statistic.
- Unit: µg/m³.
- This is a separate regression target/model and release gate. Do not infer PM2.5 from AQI using a universal conversion formula.
- Do not publish or display this prediction as model output until the source semantics, coverage, target quality, and evaluation pass independently.

## 3. Risk category mapping

Keep the detailed US AQI bands in the model output and data contract:
- 0–50: Good.
- 51–100: Moderate.
- 101–150: Unhealthy for Sensitive Groups.
- 151–200: Unhealthy.
- 201–300: Very Unhealthy.
- 301+: Hazardous.

For a simpler Arabic UI, the approved four-group presentation may combine detailed bands:
- 0–50: جيدة جدًا.
- 51–100: متوسطة.
- 101–200: غير صحية.
- 201+: خطيرة جدًا.

The simplified UI grouping must not erase the detailed AQI category from stored predictions. Define boundary handling for decimal model outputs consistently (round to nearest integer for category lookup, retain unrounded prediction for metrics/storage). If the source AQI convention differs, reconcile and document before training.

## 4. Source-of-truth and baseline policy

Candidate inputs:
- OpenAQ measurements: observed measurements where source and station metadata support a valid geographic/time mapping.
- Open-Meteo Air Quality: hourly AQI and pollutant fields; distinguish archived model forecasts from reanalysis/derived historical values and from live forecast outputs.
- CAMS: modeled atmospheric composition products; preserve model/product/version and valid-time semantics.
- Open-Meteo Weather: forecast and historical weather covariates, preserving forecast-vintage/issue-time semantics.
- Static governorate attributes: only validated and versioned geography/metadata.

Critical distinction:
- CAMS/model-derived values are not ground-station observations.
- OpenAQ station measurements are not automatically representative of an entire governorate.
- Provider AQI is not automatically an official regulatory AQI observation.
- Never silently blend these into one target series. Every row must retain source_system, source_product, source_model/version when available, measurement/target method, unit, event/valid time, retrieved/issued time, geographic mapping version, and quality status.

Open-Meteo's forecast may be used as a benchmark baseline. It may be used as a model feature only if historical forecast vintages (the values actually available at each prediction issue time) can be reconstructed. Using a future realized weather value or a later revised air-quality value as a feature is leakage. A current forecast endpoint alone is not sufficient to backtest seven-day forecasting fairly.

## 5. Aggregation and feature timing

- Convert hourly source timestamps to timezone-aware instants and assign them to Cairo-local date and one of the three periods.
- Require an explicit coverage threshold per 8-hour period. Proposed initial gate: at least 6 of 8 hourly slots valid; validate this threshold against actual source cadence and missingness before freezing it.
- Preserve valid-hour count, expected-hour count, source count, and coverage ratio.
- Do not impute missing target labels to zero. Exclude target windows failing the approved label-coverage rule and report exclusions.
- Aggregate hourly AQI to period maximum for the primary target; retain mean, minimum, and valid-hour count as supporting QA statistics.
- Aggregate hourly PM2.5 independently using the same period grain; do not use the PM2.5 period mean as a substitute for the maximum target.
- All historical lags and rolling features must end strictly before prediction issue time.
- Weather and air-quality forecast covariates must be joined by governorate/geography and valid time, using only forecast vintages issued no later than the prediction issue time.
- Record prediction_issued_at_utc, target_period_start_utc, target_period_end_utc, lead_hours, and local_date/period label.

## 6. Forecast output schema (logical)

One row per governorate × target period × forecast issue/run × model version:
- prediction_id
- governorate_id, governorate_name, geography_version
- prediction_issued_at_utc, generated_at_utc
- target_local_date, period_code, period_start_utc, period_end_utc
- lead_hours, horizon_day
- predicted_us_aqi, predicted_us_aqi_rounded
- predicted_aqi_detailed_category, predicted_aqi_ui_category
- predicted_pm25_ug_m3 (nullable until independently approved)
- prediction_lower_bound, prediction_upper_bound, interval_level (nullable until validated)
- model_name, model_version, target_contract_version, feature_contract_version
- feature_dataset_version, source_snapshot_ids, inference_run_id
- quality_status, coverage metadata

The exact physical Delta schema/table names are finalized after profiling and source readiness.

## 7. Modeling and evaluation

- Begin with baselines: persistence/last available value, seasonal-naive where supported, and Open-Meteo forecast benchmark where archived vintages are available.
- Candidate model families may include regularized linear regression, Random Forest, Gradient-Boosted Trees, and other justified regressors. Model choice is evidence-driven.
- Use chronological rolling-origin validation. Keep the final temporal test set untouched.
- Evaluate separately by forecast horizon (day 1 through day 7), governorate, period, season, and source cohort.
- Required regression metrics: MAE, RMSE, R², and bias; compare every candidate to the same baseline on identical folds.
- Evaluate category-level consequences after converting AQI predictions to categories: confusion matrix, per-category precision/recall/F1, and especially under-warning/over-warning rates. These are secondary diagnostics, not a replacement for regression evaluation.
- Estimate and validate prediction intervals/uncertainty by horizon and relevant cohorts. Do not label an uncalibrated score as confidence.
- Require adequate geographic and temporal coverage before claiming 27-governorate capability. A model trained on one governorate cannot be represented as generalizing to all 27.

## 8. Operational output volume and freshness

A complete seven-day forecast for 27 governorates and three periods produces up to 567 governorate-period rows per forecast run, per target/model version (27 × 7 × 3). Partial coverage must be explicit; never fabricate missing governorate predictions.

Forecasts must expose generated_at and freshness status. Streamlit should display the latest validated forecast snapshot and explain when a forecast is unavailable or stale.

## 9. Explicit non-goals and safeguards

- This is not a regulatory warning system and must not imply official government/health-authority status.
- Do not claim medical certainty; recommendations are general public-health guidance.
- Do not treat the four UI categories as the full official AQI scale.
- Do not derive PM2.5 from AQI with a fixed conversion.
- Do not use current/future observed covariates in historical training rows.
- Do not promote a model based on one random split or aggregate metric alone.
- No model training, ML Gold publication, registration, production inference, or scheduled retraining until source-readiness and release gates pass.

## 10. Approval status

Approved by the user:
- Primary target: numeric US AQI regression.
- Secondary target: PM2.5 regression, conditional on independent data/model qualification.
- Governorate-level output across 27 governorates, conditional on evidence of adequate coverage.
- Seven-day forecast horizon.
- Three Cairo-local 8-hour periods.
- Four simplified Arabic UI risk groups while preserving detailed AQI bands.
- Period maximum as the conservative primary target aggregation.
- Databricks Serverless, PySpark, Delta/ADLS Gen2, Unity Catalog, Airflow, and Streamlit architecture.

Still requires technical verification:
- Actual hourly source coverage and semantics by governorate.
- Historical forecast-vintage availability for leakage-safe backtesting.
- AQI provider methodology and category consistency.
- Sufficient labels for each forecast horizon and period.
- Feature availability, geography mapping, and minimum period coverage threshold.
- Model performance and release thresholds.

Approval of the business target does not waive these technical gates.


## 11. Provider horizon and native-cadence qualification addendum (2026-12-09)

The Open-Meteo request window is now configured to seven days, but provider documentation distinguishes the API parameter limit from the underlying CAMS Global product horizon. The documented CAMS Global forecast length is five days with a three-hour native temporal resolution. Therefore, the seven-day model requirement is an EAQI model horizon, not a guarantee that the CAMS Global baseline supplies seven full days.

Implementation implications:
- Treat CAMS Global as a candidate baseline/covariate source for the portion of its documented horizon that is actually returned and non-null.
- Do not fill days 6–7 with repeated or fabricated CAMS values. The ML model must demonstrate skill for those lead times using qualified historical labels and features, or return unavailable.
- Revise the period coverage gate to be based on expected native source timestamps and verified API interpolation semantics, not blindly on 6/8 hourly slots.
- Store both API timestamp cadence and provider native temporal resolution. Interpolated hourly rows must not be counted as independent native observations.
- Provider metadata currently declares that the latest global model metadata is not bound to each individual response. Do not use its initialization timestamp as a definitive per-response vintage ID.

The shared ingestion setting `OPEN_METEO_FORECAST_DAYS=7` is implemented and tested. The exact returned non-null forecast horizon still requires a controlled 27-governorate live audit.
