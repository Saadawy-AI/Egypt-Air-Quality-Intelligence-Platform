# EAQI Machine Learning — Approved Requirements and Implementation Baseline

**Date:** 2026-12-09
**Status:** Requirements approved; data qualification and implementation gates remain open.
**Scope:** Dedicated ML Prediction Dashboard, separate from Analytics Dashboard.

## 1. Product objective

Provide a governorate-level, seven-day air-quality forecast experience for Egypt. A user selects a governorate, a local calendar date within the next seven days, and one of three daily periods. The system returns forecast pollutant concentrations, a clearly defined pollution/health severity result, and supporting context.

The ML application is a separate Streamlit application/page surface from Analytics. It may reuse the platform's shared lakehouse, reference geography, orchestration and monitoring infrastructure. It must not couple its UI state or presentation logic to the Analytics Dashboard.

## 2. Approved user requirements

| ID | Requirement |
|---|---|
| ML-REQ-001 | Select one of Egypt's 27 governorates. |
| ML-REQ-002 | Select a local calendar date in the next seven days. |
| ML-REQ-003 | Select Morning, Midday, or Evening/Night. |
| ML-REQ-004 | Forecast PM2.5 concentration. |
| ML-REQ-005 | Forecast PM10 concentration. |
| ML-REQ-006 | Show the corresponding pollution severity and health-risk category. |
| ML-REQ-007 | Show an AQI-derived result only when the pollutant inputs, averaging window and breakpoint standard support the label. |
| ML-REQ-008 | Show health guidance appropriate to the severity category, with clear public-health disclaimers. |
| ML-REQ-009 | Show a seven-day forecast chart (21 governorate-period slots). |
| ML-REQ-010 | Compare the three periods within a selected day. |
| ML-REQ-011 | Identify the highest-risk forecast day/period. |
| ML-REQ-012 | Show pollution trend direction across the forecast horizon. |
| ML-REQ-013 | Show weather context and explain it as context, not as a causal attribution unless validated. |
| ML-REQ-014 | Show forecast reliability/uncertainty only after calibration and lead-time-specific validation. |
| ML-REQ-015 | Retain forecast run history and compare prior forecasts with subsequently available verifying data. |
| ML-REQ-016 | Display data-as-of time, model version, forecast issue time and forecast horizon. |

## 3. Period and date semantics

Timezone: `Africa/Cairo`. Persist timestamps in UTC and retain the local date/period labels used by the product.

| Period code | Local interval | Attribution |
|---|---|---|
| MORNING | 06:00–12:00 | Same local date |
| MIDDAY | 12:00–18:00 | Same local date |
| EVENING_NIGHT | 18:00–06:00 next day | Date on which the period starts |

The product horizon consists of 7 local calendar dates × 3 periods = **21 governorate-period forecast slots**. The night period crosses midnight and must be aggregated using actual UTC interval boundaries so daylight-saving transitions are handled correctly.

For native 3-hourly CAMS inputs, the expected sample count is derived from the timezone-aware local interval converted to UTC, not hard-coded. A normal overnight period has four samples; the 2025 spring-forward and fall-back transitions produce three and five samples respectively. Strict completeness uses the dynamically derived expected count.

The user-selected date is a local calendar date, not a UTC date. The seven-day date picker must enforce the product's agreed forecast window and must not silently shift dates during timezone conversion.

## 4. Forecast targets and derived outputs

### Primary targets
- PM2.5 concentration, stored/displayed in µg/m³.
- PM10 concentration, stored/displayed in µg/m³.

For each governorate, local date and period, store the period-level target definition, aggregation method, valid-sample count and coverage. Do not silently interpolate missing pollutant values.

### AQI and severity semantics
A six-hour or twelve-hour product period average is **not automatically an official AQI input**. AQI calculations require the applicable pollutant-specific averaging windows and breakpoint standard. Therefore:
- Show period-level PM2.5 and PM10 concentrations directly.
- Derive a pollutant-specific AQI sub-index only when its required averaging window and input completeness are satisfied.
- If only PM2.5 and PM10 are available, label the combined result as a PM2.5/PM10-derived AQI indicator, not full multi-pollutant AQI.
- Do not call a custom concentration category an official AQI. Keep its label and methodology explicit.
- Confirm the applicable Egyptian/public-facing standard or explicitly approve US EPA AQI before implementation.

### Risk and recommendations
Risk categories and health messages must map to the selected standard and be versioned. They are informational guidance, not medical advice. Do not imply that model output is a direct measurement or regulatory warning.

### Reliability
Do not display an arbitrary model confidence percentage. Reliability must be calibrated and evaluated by pollutant, governorate cohort and forecast lead. Until then, show a qualitative data/model status or suppress the confidence display.

## 5. Modeling and evaluation requirements

- Evaluate a global multi-governorate forecasting approach before choosing 27 separate models.
- Forecast 21 period slots per governorate over the seven-day horizon; represent forecast lead and period explicitly.
- Compare direct multi-horizon and recursive/other suitable approaches using rolling-origin backtests.
- Compare candidates against defensible baselines, including persistence and seasonal/period baselines where applicable.
- Evaluate PM2.5 and PM10 separately.
- Report MAE, RMSE and suitable complementary metrics, overall and by governorate, pollutant, period and lead (days 1–7).
- Evaluate days 6–7 independently; do not extrapolate a five-day provider forecast and present it as validated seven-day coverage.
- Prevent temporal and spatial leakage. All historical weather/forecast features must be point-in-time available at the simulated forecast issue time.
- Quantify missingness, source coverage, representativeness and uncertainty. Do not claim nationwide ground-truth accuracy from Cairo-only OpenAQ observations or reanalysis labels.
- Model approval requires a reproducible data snapshot, feature contract, temporal backtest, baseline comparison, lead-specific gates, artifact contract and explicit review.

## 6. Current source-readiness findings (2026-12-09)

| Source/cohort | Evidence | Intended role | Status |
|---|---|---|---|
| Open-Meteo Air Quality + Weather in current Silver | 27 governorates, but only 48 valid-time hours with repeated snapshots | Recent schema/ingestion checks and potential forecast features after issue-time qualification | Not enough historical target depth |
| OpenAQ historical local staging | 20,033 unique identities across three Cairo sensors; not yet part of Azure Bronze | Cairo observational validation cohort after provenance and QA | Not a nationwide training target |
| OpenAQ current Azure Silver replay | 42 rows in isolated replay, Cairo only | Lineage/replay validation | Not enough training depth |
| CAMS Global Reanalysis EAC4 | Candidate 3-hourly global PM2.5 reanalysis, 0.75° grid, current catalogue coverage 2003–2025 | Primary historical modeled PM2.5 target candidate | Pilot, ADS access and spatial QA required |
| CAMS Global forecast archive | Candidate hourly forecast vintages, 0.4° grid, up to five-day horizon | Point-in-time forecast features / provider benchmark | Pilot required; does not alone cover days 6–7 |
| Historical PM10 target | No qualified 27-governorate target cohort established in the current audit | Required second target | **Open blocker** |

Important: CAMS EAC4 is a modeled reanalysis, not a regulatory ground observation. Its grid resolution and area-weighted aggregation may be weak for small governorates. Keep source cohorts separate and retain target semantics.

## 7. Data qualification gates

1. Confirm ADS access without exposing credentials; keep credentials in Key Vault/secret scope.
2. Run a small Egypt-bounds EAC4 pilot for PM2.5; verify variable availability, GRIB/NetCDF decoding, units, timestamp/interval semantics, grid coordinates, spatial coverage and reproducibility.
3. Establish a qualified PM10 historical target source. Do not assume PM10 is available from EAC4 until verified from the actual dataset metadata and pilot.
4. Run a separate CAMS forecast archive pilot; preserve initialization cycle, lead time, valid time, retrieval/availability time, grid and dataset version.
5. Establish point-in-time weather/forecast covariates for each simulated issue time.
6. Define CAPMAS governorate polygon version and spatial aggregation rules; record cell coverage and low-representation flags.
7. Define target aggregation/coverage thresholds for 6-hour and 12-hour periods based on the native source cadence.
8. Resolve AQI standard and pollutant-specific averaging-window implementation.
9. Build immutable ML Gold datasets with source cohort, lineage, target semantics, feature-set version and data-quality evidence.
10. Only then authorize model training, registration and forecast publication.

## 8. Target ML data contract (logical grain)

**One row per** `governorate_code × local_date × period_code × pollutant × forecast_origin_utc` for forecast outputs, and equivalent target rows with source cohort and valid-time metadata for historical training.

Required dimensions/metadata:
- governorate code/name and geography boundary version;
- local date, period code, local interval start/end, UTC interval start/end;
- pollutant code and canonical unit;
- target/forecast value and aggregation method;
- native sample count, expected sample count and coverage ratio;
- source name, source cohort, source dataset/version and target semantics;
- issue/availability time, forecast initialization and lead time where relevant;
- data snapshot ID, feature-set version, model version and generated-at time;
- quality status, missingness flags and spatial representation/coverage flags.

No cross-cohort blending without an explicit harmonization study. Never mix reanalysis, provider forecasts and station observations as interchangeable labels.

## 9. Intended application/data flow

```text
Bronze / Silver source cohorts
       |                  |
       | historical      | point-in-time forecast/weather vintages
       v                  v
Qualified ML Gold targets + covariates
                 |
         Feature Engineering
                 |
       Rolling-origin evaluation
                 |
       Approved Model Registry
                 |
     21-slot / 7-day Forecast Job
                 |
       Gold/ML forecast outputs
                 |
      Separate ML Prediction App
                 |
   forecast history + verification
```

The ML app is separate from Analytics, while sharing governed source infrastructure and reference dimensions.

## 10. Explicit non-actions / safety gates

This requirements pass does not run training, inference, ADS extraction, ML Gold publication, model registration, production scheduling, or changes to existing Jobs/checkpoints. Existing research artifacts remain research-only. No existing model artifact is approved for production; the checked-in PM2.5 artifact has an 18-feature schema mismatch against the current 17-feature training contract and must not be loaded for inference.

## 11. Immediate next work

1. Execute read-only metadata/access checks for the ADS and Databricks source configuration (never print secret values).
2. Prepare isolated, small EAC4 PM2.5 and CAMS forecast pilot specifications.
3. Resolve PM10 target availability and AQI semantics.
4. Finalize source-specific period aggregation and coverage thresholds from pilot results.
5. Implement automated contract/quality tests before any training or publication.


## 12. Post-baseline EAC4 multi-season qualification update (2026-12-09)

The user explicitly authorized a bounded multi-season ADS extraction after the initial one-day pilot. Four representative months (2025-01, 2025-04, 2025-07, 2025-10) were downloaded to isolated Research/Staging. All 984 expected native timestamps and 247,968 grid-time values passed file-level checks. Exact spatial aggregation produced 26,568 governorate/timestamp rows for 27 governorates. The DST-aware three-period audit evaluated 10,125 governorate-period groups: 9,855 complete and 270 incomplete, with incompleteness attributable to month-window edges. The overnight expected sample count is dynamic (3/4/5) across DST.

This evidence advances PM2.5 source qualification but does not approve model training: four non-contiguous months are not a continuous year, EAC4 remains reanalysis rather than ground observations or operational forecast, and PM10 remains unqualified. All outputs remain Research/Staging; no Bronze/Silver/Gold publication, training, registration, or production scheduling occurred. See docs/reports/ML_CAMS_EAC4_MULTISEASON_QUALIFICATION_2026-12-09.md.


## 13. Post-baseline PM10 qualification update (2026-12-09)

ADS metadata confirms the EAC4 PM10 variable (particulate_matter_10um, NetCDF short name pm10). A one-day PM10 request passed decoding, unit, timestamp and spatial/period pilot checks. Four representative 2025 months (January, April, July, October) were then downloaded independently for PM10 and reconstructed for all 27 governorates. The PM10 cohort contains 984 native timestamps, 247,968 grid-time values, 26,568 governorate/timestamp rows and 9,855 complete period groups.

A paired check across PM2.5 and PM10 found 9,855 complete paired governorate-period rows, no completeness mismatches and no PM10-below-PM2.5 violations. This is an internal consistency check, not station-based accuracy validation. PM10 is therefore no longer an unresolved variable-availability blocker for EAC4, but both pollutant cohorts remain research-only and not approved for model training. Continuous historical coverage, source plausibility review and independent observation validation remain open. See docs/reports/ML_CAMS_EAC4_PM10_MULTISEASON_QUALIFICATION_2026-12-09.md.


## 14. Verification run summary

- ML unit tests: 39 passed (one non-failing joblib physical-core detection warning).
- YAML contract parsing: passed.
- New ADS and aggregation scripts: Python compilation passed.
- Git whitespace validation: passed.
- Full unit suite: 384 passed, 12 skipped, 2 failed. Both failures are existing non-ML snapshot-contract assertions: data/analytics/aqi_snapshot.json contains 1,458 series rows while two tests expect 1,485. The ML work did not modify these snapshot files; they were left untouched for separate investigation.
- No commit or push was performed.
