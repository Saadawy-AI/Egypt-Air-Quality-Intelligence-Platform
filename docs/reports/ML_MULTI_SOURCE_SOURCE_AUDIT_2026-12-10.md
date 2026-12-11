# EAQI Multi-Source ML Source Audit — 2026-12-10

## Executive decision

The first local source-registry pass is complete. EAQI has substantially more usable research material than a single EAC4 cohort: two qualified CAMS Global Forecast research cohorts, extensive EAC4 PM2.5/PM10 and meteorological/aerosol/gas archives, OpenAQ station observations and metadata, Open-Meteo Air Quality and Weather ingestion, CAPMAS geography, and derived cross-source analytics.

The sources must be used in coordinated semantic tracks. They are not interchangeable labels and must not be collapsed into one target table.

## 1. Registry execution evidence

Generated:
- `scripts/build_ml_source_registry.py`
- `docs/reports/ML_SOURCE_REGISTRY_2026-12-10.json`
- `docs/reports/ML_SOURCE_REGISTRY_2026-12-10.md`

Execution results:
- 109 manifest records discovered under `data/staging`.
- 0 JSON manifest parse errors.
- 6 top-level research folders without a manifest, explicitly retained as unqualified/incomplete inventory entries.
- 17 pipeline, staging, analytics and reference assets inventoried.
- Source family counts among manifest records: 97 CAMS EAC4, 2 CAMS Global Forecast, 1 CAMS Global Analysis, 8 OpenAQ, and 1 OpenAQ-derived PM2.5 feature snapshot.
- The 97 EAC4 records include parent cohort manifests and child monthly manifests. They are not 97 independent datasets; parent/child artifacts can overlap.
- Local Bronze inventory includes 2,088 Air Quality files, 1,240 Weather files and 513 OpenAQ measurement files. These are file counts, not row counts.
- Databricks/Unity Catalog was not queried. Checkpoints, logs, caches, secrets, certificates and environment files were excluded.

## 2. Source-family findings and ML roles

### A. CAMS EAC4 Reanalysis — broad retrospective research archive

Local evidence includes:
- Full-year PM2.5 archives for 2024 and 2025, monthly manifests and 3-hourly native cadence.
- Full-year PM10 archives for 2024 and 2025, plus separate seasonal/representative-month qualification cohorts.
- Additional 2025 single-level variables: PM1, 2m temperature, 2m dewpoint, 10m U/V wind, mean sea-level pressure, dust AOD and total AOD.
- Additional 2024 and 2025 gases: CO, NO2, NO, ozone and SO2 at model level 60, in kg/kg mixing-ratio units.
- Governorate aggregation manifests for 2024/2025 using the documented area-weighted mapping; incomplete period groups are separately counted rather than silently filled.
- Existing approved research supervised feature cohort: 117,990 rows, 47 features, 27 governorates, PM2.5 and PM10, 2024-01-01 through 2025-12-31.

ML role:
- Retrospective modeled-target learning, seasonal/regime analysis, covariate discovery and research representation learning.
- Not ground truth and not point-in-time operational features. Historical EAC4 valid time does not establish what was available at a forecast origin.
- Model-level-60 gas mixing ratios are not surface concentrations; do not inject them as surface PM/NOx observations without a physically defensible transformation and vertical-representativeness validation.

### B. CAMS Global Forecast — two separate research vintages

Qualified cohorts:
1. 2026-11-10 to 2026-11-17, v3.
2. 2026-11-18 to 2026-11-25, extension v1.

Both have:
- 8 daily ZIP/NetCDF pairs, 16 daily 00/12 UTC initialization cycles.
- Requested leads 0, 24 and 48 hours.
- PM2.5, PM10, 2m temperature/dewpoint, 10m U/V wind and surface pressure.
- 0.4-degree grid, 26/27 governorates represented; Damietta has no in-polygon grid-cell centre and remains excluded.
- Separate immutable manifests and research-only training approvals.

ML role:
- Forecast-vintage model-output benchmark and research bias-correction experiments.
- Compare against Open-Meteo and ML on identical issue-time/valid-time cases.
- These are model forecasts, not station truth. Provider publication/availability timestamps are not yet independently proven.
- The two cohorts must be reconciled at model version, grid, schema, unit, initialization, lead and checksum level before concatenation.

Unqualified folders:
- `cams_global_forecast_vintage_extension_20261118_20261201_v1` has raw files only through Nov 25 and no manifest.
- `cams_global_forecast_vintage_extension_20261118_20261201_v2` has four days (Nov 18–21) and no manifest.
- These are not complete cohorts and must not be used for training or merged into the qualified extension.

### C. CAMS Global Analysis

- Current pilot is one date (2026-11-16), four six-hourly valid times.
- This is an analysis product, not a forecast vintage. It is useful for source/parser comparison only and is too short for model fitting or robust evaluation.

### D. OpenAQ — independent station measurements, narrow coverage

Evidence from OpenAQ v3 artifacts:
- Observations v2: 21,749 valid source records, 20,440 retained observation variants, 20,429 unique event identities, 11 conflicting event identities.
- 20,116 PM2.5 records; the remainder are PM1 and meteorological/particle-count parameters.
- Three PM2.5 sensor profiles in the observation cohort; data are concentrated in Cairo and are temporally non-contiguous.
- Spatial enrichment: 13,749 PM2.5 rows spatially qualified, 6,367 unresolved/quarantined; 9,767 exploratory CAMS period matches involve only one sensor.
- Latest availability inventory: 4 locations, 12 sensors, 4 PM2.5 sensors, no PM10 sensor records; one PM2.5 sensor has no observations yet.

ML role:
- Independent measured labels and local validation/calibration only where sensor QA, coordinates, units, timestamps and temporal coverage pass.
- Current coverage does not support national 27-governorate validation and does not provide PM10 ground labels.
- Do not interpolate sparse station observations into synthetic national hourly labels or equate point sensors with governorate-area-weighted grid means.

### E. Open-Meteo Air Quality and Weather

Code-level lineage audit:
- Air Quality client explicitly requests the `cams_global` domain.
- It reads CAMS model metadata, but the metadata binding is explicitly `latest_model_metadata_not_bound_to_individual_response`. It is not an immutable run identity bound to each response.
- Weather client records endpoint, request parameters and retrieval time but does not currently attach provider model/run initialization and availability metadata.
- Forecast-vintage archive writer preserves raw response, request parameters, retrieval time, extraction run reference and response hash. Its PIT flag is true only when model metadata is bound to the response and a provider run ID, initialization and availability time are present.
- Therefore the current Open-Meteo responses are useful operational inputs and direct provider baselines, but are not yet qualified historical point-in-time training vintages.
- Open-Meteo Air Quality and direct CAMS Global Forecast share CAMS Global model lineage at the product/domain level. Treat them as related access paths / correlated forecast products until run-level lineage proves independence. Do not count them as two independent ensemble members by default.

### F. CAPMAS and derived analytics

- CAPMAS 2017 governorate polygons are the spatial reference for governorate aggregation and station assignment.
- AQI snapshots, CAMS analytics and cross-source reports are derived products. They can support diagnostics and presentation, but every training feature/label must trace to its original source cohort and transformation lineage.

## 3. Current eligibility matrix

| Source | Research use | Operational predictor eligibility | Independent target / ground truth |
|---|---|---|---|
| CAMS EAC4 | Approved separate reanalysis research track | No; historical issue-time availability not established | No; modeled reanalysis |
| CAMS Global Forecast | Approved bounded research cohorts | Not yet; publication/availability-at-origin not proven | No; forecast model output |
| CAMS Global Analysis | Analysis comparison only | No | No |
| OpenAQ PM2.5 | Station QA, local validation and limited observation-supervised experiments after approval | Past measurements may be causal lags only when available at origin and quality-qualified | Yes, only for the sensor/pollutant/time/spatial support actually measured |
| OpenAQ PM10 | Not currently available in the refreshed inventory | No | No current PM10 sensor labels |
| Open-Meteo Air Quality | Current provider baseline and input candidate | Not yet as historical training vintage; latest model metadata is not response-bound | No |
| Open-Meteo Weather | Weather input and baseline candidate | Not yet as historical training vintage; run/availability metadata missing | No |
| CAPMAS | Spatial joins and aggregation | Geography feature/reference | Not applicable |
| Derived EAQI analytics | Diagnostics and monitoring | Only after lineage and leakage checks | Not applicable |

## 4. Required multi-source architecture

Maintain distinct panels and join them only through explicit contracts:

1. **Observation panel:** OpenAQ station records and QA, preserving sensor identity and observed support.
2. **Reanalysis panel:** EAC4 targets/covariates, preserving native cadence, product, variable, unit and reanalysis semantics.
3. **Forecast-vintage panel:** CAMS Global and Open-Meteo responses, keyed by forecast origin, run, lead and valid time.
4. **Weather panel:** provider/model-specific forecast or reanalysis weather, never conflated with observations.
5. **Geography panel:** CAPMAS geometry version and spatial mapping metadata.

The operational feature store must use strict as-of joins: predictor availability time <= forecast origin. Target semantics remain separate. Source disagreement and missingness become explicit features only after lineage and point-in-time qualification.

## 5. Immediate implementation sequence

1. Complete the source registry against Databricks Silver/Gold metadata using a read-only audit only when separately authorized.
2. Define a canonical source-vintage schema and source-specific contracts for OpenAQ, EAC4, CAMS Forecast, Open-Meteo AQ, Open-Meteo Weather and CAPMAS.
3. Fix Open-Meteo lineage capture: bind provider model/run identity and availability metadata to each exact response; add the same level of metadata for Weather where the provider exposes it. Until then, mark PIT false.
4. Reconcile the two qualified CAMS forecast cohorts and formally quarantine the incomplete extension folders.
5. Build separate source panels and point-in-time eligibility tests before creating a fused feature matrix.
6. Benchmark provider baselines, persistence and source-aware ML on identical qualified cases; retain an untouched chronological test.
7. Expand independent Egyptian PM2.5 and PM10 station coverage before national accuracy claims.

## 6. Verification and change boundaries

- Ruff: passed for `scripts/build_ml_source_registry.py`.
- Python compile check: passed.
- Registry JSON assertions: 109 manifest records, 6 unmanifested research folders, 17 pipeline/reference assets, 0 manifest parse errors.
- `git diff --check`: passed (existing CRLF normalization warnings only).
- No model training, Databricks query/job, Azure mutation, paid compute, ML Gold publication, model registry write, deployment, scheduled inference, Git commit or push was performed.
- Existing local modifications, research artifacts and backups were preserved.

## 7. Phase 1 — canonical source-vintage contract (implemented locally)

Created:
- `ml/contracts/source_vintage_record_v1.yaml`
- `ml/evaluation/source_vintage_contract.py`
- `testing/unit/ml/test_source_vintage_contract.py`

The contract distinguishes station observations, EAC4 pollutant/weather reanalysis, CAMS/Open-Meteo pollutant/weather forecasts, analysis products, derived indices and derived features. It also defines predictor/label/reference roles and point/grid/governorate spatial support.

Implemented fail-closed validation:
- Required source/cohort/record identity, value, unit, quality status, valid/retrieved timestamps and immutable lineage.
- SHA-256 validation for raw source lineage.
- Station observations require station ID, pollutant, averaging period and point support.
- Forecast vintages require model code, response-bound model run ID, initialization time and a lead consistent with valid time.
- Operational labels must be independent station observations; forecast and reanalysis outputs cannot silently become operational truth.
- Operational predictors require verified availability at or before prediction origin. Forecast predictors additionally require response-bound run metadata and initialization no later than origin. Station predictors must not use observations from after origin.
- EAC4 reanalysis and CAMS analysis are blocked as operational predictors.
- Research tracks keep reanalysis targets and forecast-emulation targets separate.

Verification:
- Focused contract tests: 12 passed.
- Full unit suite after adding the contract tests: 464 passed, 13 skipped.
- Ruff, compileall and git diff --check passed.
- One pre-existing non-blocking Joblib warning remains (Windows physical-core detection via WMIC unavailable).

This contract is a local research/data-governance implementation. It has not yet been wired into ingestion or training entrypoints, and it does not authorize any new model training or production use.
