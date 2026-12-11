# Point-in-Time Feature Eligibility Audit — 2026-12-09

## Decision

**No CAMS EAC4 reanalysis field is approved as a predictor for an operational forecast at this stage.** The 2024–2025 files are valid-time historical reanalysis and do not establish what information was available at a historical forecast issue time. They may be retained for offline descriptive analysis, climatology, sensitivity analysis, or a clearly labeled reanalysis reconstruction experiment. They must not be treated as archived forecast vintages.

This audit is read-only. It does not train models, publish ML Gold, register models, schedule inference, or alter production pipelines.

## Eligibility matrix

| Source/cohort | What is evidenced | Point-in-time status | Permitted use now |
|---|---|---|---|
| CAMS EAC4 PM2.5/PM10, 2024–2025 | Complete/reconciled historical reanalysis cohorts and governorate aggregates | **Not eligible as operational predictors.** Reanalysis valid time is not a forecast initialization/availability vintage. | Historical modeled target candidate, descriptive research, retrospective experiments with explicit reanalysis label |
| CAMS EAC4 PM1, weather, AOD, 2024–2025 | Annual source manifests and 27-governorate aggregates; 3-hourly valid-time coverage | **Not eligible as operational predictors.** No per-valid-time archived issue/init/availability records demonstrated. | Research covariates and retrospective association only; no operational prediction claims |
| CAMS EAC4 model-level-60 CO/NO2/NO/O3/SO2 | Annual source manifests; kg/kg mass mixing ratios at model level 60 | **Not eligible as surface predictors.** In addition to vintage issue, these are not direct surface concentrations. | Atmospheric-profile/reanalysis research only; do not relabel as surface concentration |
| CAMS Global Analysis pilot 2026-11-16 | Product type analysis, lead time 0, four 6-hourly timestamps, retrieved 2026-12-09 | **Not eligible as forecast feature.** It is an analysis, lead 0, retrieved after valid date; not a forecast vintage. | Analysis-only comparison/research |
| OpenAQ PM2.5 feature snapshot | Actual ground-observation source, 1-hour target, 17 causal lag/calendar features; Cairo only; target max 2025-03-04 11:00 UTC | **Methodologically causal but operationally stale and geographically narrow.** Snapshot predates audit date by >1 year. | Frozen historical methodology research only; not current operational training/inference |
| Open-Meteo current Silver | Current source readiness profiling script expects provider model/init/available-at/data-end metadata where present | **Not yet qualified as historical point-in-time training source.** Must prove vintage fields and retrieval lineage per row. | Recent schema/freshness checks; candidate future source after vintage audit |
| CAMS Global forecast archive | Contract records a documented maximum horizon of 5 days, but no qualifying issue-time archive/coverage evidence was found in the reviewed staging artifacts | **Not qualified for 7-day use.** Need initialization, lead, availability, and archived run coverage. | Candidate research/benchmark only after archive qualification |

## Leakage controls required before feature engineering

For every forecast origin t0, retain a feature only if availability_time_utc <= t0. Also require:
- forecast_initialization_utc <= t0 and a real provider run identifier for forecast products.
- valid_time_utc aligned to the feature's intended interval; no future observations or future analysis fields.
- Preserve source retrieval time, provider model/version, run initialization, lead time, data-end time, and raw source snapshot ID.
- Never backfill historical forecast features using today's reanalysis or a later forecast run.
- Fit imputers, scalers, encoders, feature selection, and model tuning using training data only.
- Split by forecast origin with a temporal embargo at least as large as the maximum target horizon/overlap window; do not let training labels extend into the test-origin period.
- Validate availability and coverage independently by governorate, pollutant, period, and lead.

## Findings that materially constrain the current project

1. The OpenAQ research feature snapshot is Cairo-only and ends at 2025-03-04 11:00 UTC. It is not a current source snapshot.
2. The annual EAC4 source manifests validate temporal completeness of the reanalysis product, not historical forecast-time availability.
3. The CAMS Global Analysis pilot is a single-date analysis at lead 0. It cannot support a multi-day forecast claim.
4. The product contract specifies seven calendar days / 21 slots, while the documented CAMS Global forecast archive horizon is at most five days. Days 6–7 need another independently qualified forecast source or must be marked unavailable; they must not be extrapolated or filled from reanalysis.
5. Model-level-60 gas variables are mixing ratios, not direct surface pollutant concentrations. They must not be passed into a surface-concentration feature schema without a validated transformation and vertical representativeness argument.
6. The 27 incomplete year-end evening/night aggregation groups per variable remain incomplete and should be excluded from strict complete-period targets unless a documented cross-year boundary assembly is performed.

## Minimum next qualification package

- Obtain a historical forecast-vintage archive with initialization, lead, valid time, retrieval/availability time, model version, and immutable run IDs.
- Profile archive coverage for every forecast origin and all 27 governorates.
- Demonstrate a strict as-of join: feature availability no later than forecast origin.
- Compare a causal persistence/seasonal baseline with candidate weather/forecast features using rolling-origin backtests.
- Report MAE/RMSE and coverage by pollutant, governorate, period, and lead day; days 6–7 separately.
- Keep OpenAQ observational targets distinct from CAMS reanalysis targets. Do not train a model on EAC4 and describe it as validated against ground observations.
- Resolve approved pollutant-specific averaging windows and health/AQI standard separately from model feature eligibility.

## Evidence reviewed

- ml/contracts/pm25_hourly_feature_set_v1.yaml
- ml/contracts/governorate_3period_7day_forecast_v1.yaml
- data/staging/research/pm25_ml_feature_snapshot_v1_20261209/manifest.json
- data/staging/research/pm25_horizon_input_20261208/source_profile.json
- data/staging/research/cams_eac4_additional_gases_annual_2024/manifest.json
- data/staging/research/cams_eac4_additional_gases_annual_2025/manifest.json
- data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025/manifest.json
- data/staging/research/cams_global_analysis_2026_pilot_20261116/manifest.json
- scripts/ml_source_readiness_profile.py

## Change boundary

No production datasets, tables, model artifacts, DAGs, checkpoints, credentials, or Git state were modified. This is a qualification decision based on the reviewed artifacts; it is not a production approval.
