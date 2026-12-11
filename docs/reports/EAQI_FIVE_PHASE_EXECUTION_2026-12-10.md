# EAQI Five-Phase Execution Report — 2026-12-10

## Executive disposition

Four phases have substantial local deliverables. The dashboard and research model extension are implemented and verified. The OpenAQ refresh confirms independent national station validation remains blocked. The Airflow runtime mismatch has been corrected locally and the live Open-Meteo request now returns more than 48 future pollutant hours, but the Databricks Gold Publisher and snapshot export have not yet been rerun; end-to-end operational recovery is therefore pending.

## Phase 1 — Dashboard review and visual analytics: PASS

- Added held-out per-governorate MAE comparisons for ML and persistence.
- Added the second CAMS Global Forecast extension cohort (2026-11-18 through 2026-11-25) to the research page.
- Dashboard validates the extension source-manifest SHA-256 and byte/hash integrity for the model summary and evaluation CSVs before displaying results.
- Model/source folders are mounted read-only.
- Container AppTest: 0 exceptions, 9 metrics, 4 dataframes, 4 selectors.
- Local Streamlit health endpoint: `ok`; HTTP 200.

## Phase 2 — CAMS forecast-vintage expansion and model comparison: PASS, research-only

### Cohort

- Source: CAMS Global Atmospheric Composition Forecasts (ADS).
- Period: 2026-11-18 to 2026-11-25.
- Cycles: 00 and 12 UTC daily; 16 initialization cycles.
- Leads: 0, 24, 48 hours.
- Variables: PM2.5, PM10, 2m temperature/dewpoint, 10m U/V wind, surface pressure.
- Raw ZIP/NetCDF pairs: 8; source manifest SHA-256: `60bcb046b1c4f0a8723f4018dcc220dcc8b73146ea324f128d4ed1658f6b1b83`.
- Spatial coverage: 26/27 governorates. Damietta has no in-polygon grid-cell centre at 0.4° and was excluded without outside-cell substitution.
- Supervised rows: 1,664 total. Per task: 208 train, 104 validation, 104 held-out test. Train Nov 18–21; validation Nov 22–23; test Nov 24–25.
- Candidate models: CatBoost, ExtraTrees, HistGradientBoosting. Selection used validation RMSE, then MAE as tie-breaker. Final comparison is against persistence on the held-out test.

### Held-out metrics (µg/m³)

| Task | Selected model | ML MAE | ML RMSE | Persistence MAE | Persistence RMSE | Decision |
|---|---|---:|---:|---:|---:|---|
| PM2.5 +24h | CatBoost | 9.574 | 14.403 | 9.453 | 14.720 | Persistence preferred (mixed trade-off) |
| PM2.5 +48h | ExtraTrees | 10.522 | 15.859 | 11.626 | 17.860 | Research candidate; R² = -0.137 |
| PM10 +24h | CatBoost | 47.320 | 90.423 | 55.397 | 103.822 | Research candidate; R² = 0.528 |
| PM10 +48h | ExtraTrees | 59.965 | 104.715 | 64.001 | 125.324 | Research candidate; R² = -0.601 |

- PM2.5 +48h: MAE improves 9.49%; RMSE improves 11.20%.
- PM10 +24h: MAE improves 14.58%; RMSE improves 12.91%.
- PM10 +48h: MAE improves 6.31%; RMSE improves 16.44%.
- PM2.5 +24h has a mixed trade-off; persistence remains preferred under the both-metrics decision gate.
- The negative R² for both +48h tasks and the two-day test materially limit interpretation. These are research candidates, not operational models.

Artifacts:
- Model directory: `07_Machine_Learning/Models/research/cams_global_forecast/cams_global_forecast_extension_20261118_20261125_v1/`
- Report: `docs/reports/ML_CAMS_GLOBAL_FORECAST_EXTENSION_MODEL_20261210.md`
- Qualification audit: `data/staging/research/cams_global_forecast_vintage_extension_20261118_20261125_v1/FORECAST_VINTAGE_QUALIFICATION_AUDIT.md`
- Separate exact-manifest training approval: `ml/training/training_release_approval_cams_global_forecast_extension.json`.

## Phase 3 — Independent station validation: BLOCKED BY SOURCE COVERAGE

- Refreshed OpenAQ v3 inventory: 4 locations, 12 sensors, 0 API errors.
- Sensors: 4 PM2.5, 2 PM1, 2 relative humidity, 2 temperature, 2 PM0.3; no PM10 sensor.
- Three PM2.5 sensors have historical/current observations; one newly listed PM2.5 sensor has no observations yet.
- Available PM2.5 measurements are concentrated in the Cairo area. This cannot independently validate 27 governorate-area CAMS aggregates.
- No validation metrics were fabricated, no station records were merged into training, and no Bronze/Silver/Gold data was changed.
- Report: `docs/reports/ML_OPENAQ_STATION_AVAILABILITY_REFRESH_20261210.md`.

## Phase 4 — Operational 48-hour source horizon: LOCAL FIX PASS; CLOUD END-TO-END PENDING

### Root cause found in the local Airflow runtime

The running Airflow image was stale: its Open-Meteo client hard-coded `forecast_days=2` and its Settings object lacked the forecast-horizon setting. The current source client reads `settings.OPEN_METEO_FORECAST_DAYS`, and the Compose scheduler configuration sets the default to 7.

### Remediation and verification

- Rebuilt `egypt-air-quality-airflow:local` from current repository source.
- Recreated local Airflow API server, scheduler, DAG processor, and triggerer.
- Runtime verification: environment `OPEN_METEO_FORECAST_DAYS=7`; Settings value `7`; client reads the setting; domain `cams_global`.
- All four Airflow services report healthy; DAG import-error check returned no data/errors.
- Read-only live API audit across 27 governorates returned 121 valid PM2.5 hourly values and 122 valid US AQI values per governorate within a 168-timestamp request; weather variables returned 168 valid hours.
- A fresh Minya request returned 111 future valid PM2.5 hours, exceeding the required 48-hour horizon.

### Remaining end-to-end check

The Databricks Gold Publisher and AQI snapshot exporter were not rerun. No Databricks job, SQL Warehouse, or cloud compute was started. A fresh source-ingestion run followed by Gold publication and snapshot export is still required to confirm 48 contiguous future hours for all 27 governorates in the live product. The strict coverage gate was not weakened.

## Phase 5 — Handoff and verification: PASS WITH KNOWN LIMITATIONS

- Extension model bundle: `EAQI_CAMS_Global_Forecast_Extension_Research_Model_Bundle_v1.zip`.
- Bundle copied to `C:\Users\moham\Downloads\EAQI_CAMS_Global_Forecast_Extension_Research_Model_Bundle_v1.zip`.
- Bundle SHA-256: `8ca871e10ee46850cfaf5049d44a89249f5b36c9e72d3677b1096ba9e595dec5`.
- ZIP integrity passed; all 32 manifest-listed file hashes and byte sizes matched; Downloads copy hash matched.
- Full unit suite: 452 passed, 13 skipped. One non-blocking Joblib warning remains because Windows WMIC physical-core detection is unavailable.
- Targeted Ruff: passed. Compile checks: passed. `git diff --check`: passed. Docker Compose config: passed. Dashboard AppTest: 0 exceptions. Local HTTP: 200.
- Notion project page updated with this execution record.

## Release and safety boundaries

- No Git commit or push.
- No Databricks/Azure mutation or job launch; no paid cloud compute started.
- No Model Registry write, ML Gold publication, production deployment, or scheduled inference.
- CAMS model output is not ground-monitor truth; point-in-time publication/availability remains unverified.
- Research models remain Research-only. Independent national station validation remains blocked.
