# EAQI Five-Day ML Implementation Progress

- Date: 2026-12-10 (Africa/Cairo)
- Repository branch: `main`
- Base revision observed: `4c12b069c51afea008d14b09c55e29185fe0ef49`
- Scope: local implementation, data-readiness verification, and unit testing only.

## Product contract

The product target is a rolling five-local-day view beginning tomorrow in
`Africa/Cairo`, with 27 CAPMAS governorates, three periods per day, and
PM2.5/PM10. Morning is 06:00–12:00, Midday is 12:00–18:00, and
Evening/Night is 18:00–06:00 on the next local date.

A fully complete local date contains 162 records (27 × 3 × 2); a fully
complete five-day batch contains 810 records. The display may show fewer than
five dates only when those dates are fully complete. Missing concentration
values are never filled with zero, interpolation, or an unversioned substitute.

## Implemented in this pass

1. `ml/contracts/governorate_3period_5day_forecast_v2.yaml`
   - Defines target semantics, source roles, five-day output grain, required
     quality gates, training/evaluation gates, dashboard behavior, and
     monitoring thresholds.

2. `ml/inference/forecast_product.py`
   - Creates Cairo-local period slots and the rolling five-day date window.
   - Checks 27 × 5 × 3 × 2 coverage, duplicates, invalid rows, metadata
     consistency, finite/non-negative values, and timezone-aware timestamps.

3. `ml/inference/publish_forecast_snapshot.py`
   - Requires a distinct production approval whose scope matches the exact
     forecast batch, issue time, generated time, model version, data snapshot,
     and target semantics; embeds the approval ID, 64-character SHA-256, and
     exact approved scope for the consumer to re-check.
   - Rejects CAMS EAC4 reanalysis-emulation output as an operational forecast.
   - Requires source cohorts, a source-response SHA-256 or model-run ID,
     source freshness, and native-period coverage attestation.
   - Publishes only complete dates; partial-date rows are quarantined.
   - Archives immutable batch files under `forecast_batches/<batch_id>.json`
     and updates the latest pointer atomically.

4. `ml/contracts/forecast_snapshot_export_v1.schema.json`
   - Defines the Forecast Gold export schema, production release fields,
     source-freshness requirements, provenance, and native-period attestation.

5. `streamlit/forecast_dashboard.py` and
   `streamlit/pages/05_AI_Air_Quality_Forecast.py`
   - Adds governorate → date → period selection.
   - Adds PM2.5/PM10 cards, trend chart, CSV export, optional source comparison,
     map markers, SHAP explanation, history, performance, and monitoring views.
   - Displays prediction intervals only when the published artifact declares
     calibrated intervals.
   - Re-checks the exact approval scope and digest, current-window coverage,
     source lineage, native-period evidence, and effective source age (captured
     age plus age of the published snapshot).
   - Reads only a validated, published, separately production-approved
     snapshot. It does not run a research model directly.

6. `ml/monitoring/forecast_monitoring.py`
   - Adds PSI feature-drift monitoring (0.10 warning / 0.20 alert).
   - Adds missingness-rate drift monitoring (5 percentage-point warning /
     10 percentage-point alert).
   - Adds quality-gated MAE, RMSE, bias, and baseline-skill evaluation when
     qualifying target labels arrive.
   - Produces a human-review retraining recommendation only; it never starts
     retraining automatically.

7. Docker/Compose integration:
   - Adds the new Streamlit page and its local contract module to the image
     definition and mounts.
   - Adds the read-only Forecast Gold snapshot path to the Streamlit service.
   - No Docker image was built and no container/service was restarted.

8. Governorate reference QA:
   - The North Sinai representative point was corrected in the existing local
     governorate configuration.
   - The local CAPMAS point-in-polygon audit reports 27/27 inside their matching
     polygons, with no duplicate lookup coordinates.

## Verification

- Full local unit suite: **622 passed, 13 skipped**. Skips are existing Spark-container/PostgreSQL integration tests requiring their dedicated runtimes.
- Ruff: passed for the changed implementation and test files.
- Python compile checks: passed.
- JSON Schema meta-schema check: passed.
- Docker Compose YAML and forecast-contract YAML parse checks: passed.
- One non-blocking Joblib warning was emitted because Windows physical-core
  detection returned a WinError; tests completed successfully.

## Operational readiness decision: BLOCKED

The local source-readiness audit was rerun. It reports
`five_day_operational_forecast_ready: false`, for these evidence-based reasons:

- The archived Open-Meteo air-quality response does not prove five complete
  future days for both pollutants and every governorate.
- Local CAMS Global forecast panels contain 24h and 48h examples only.
- Those panels cover 26/27 governorates and lack model-run ID, retrieval-time,
  and provider-availability-time lineage; zero rows have verified availability.
- The NOAA GFS → CAMS EAC4 emulator targets modeled reanalysis and is
  point-in-time blocked for operational prediction.
- Current Open-Meteo Bronze partitions do not constitute a fresh daily
  five-day forecast snapshot.

The NOAA GFS → EAC4 candidate's five-day held-out slice also did not beat the
seasonal-governorate baseline on both MAE and RMSE for either pollutant.
Consequently, the seasonal baseline remains preferred under the project's
two-metric acceptance rule. This candidate remains research-only and is not
connected to the new dashboard.

## Not completed

- No five-day operationally qualified feature panel or shared training/inference
  feature pipeline exists yet.
- No new operational model training was run; the research emulator was not
  retrained or promoted.
- No calibrated prediction-interval artifact or SHAP explanation bundle was
  produced for a production candidate.
- No current `data/analytics/forecast_snapshot.json` exists.
- No daily inference schedule is enabled.
- No independent station-validation claim is possible from current OpenAQ
  readiness evidence; CHMESR and EEAA data files were not required or awaited.

## Actions not performed

No API requests or ingestion runs, no Databricks/Azure/paid-cloud jobs, no
Airflow execution, no production release approval, no model deployment, no
Docker build/start/restart, and no Git staging/commit/push were performed.
The working tree contains pre-existing research outputs and local changes;
they were not cleaned up or discarded.
