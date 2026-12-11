# Streamlit CAMS Global Forecast Research Integration

**Date:** 2026-12-10
**Status:** Local Streamlit integration complete; Research-only.

## Scope

Added a dedicated Streamlit page for interactive exploration of the approved CAMS Global Forecast-vintage pilot. This is a local dashboard integration only. It does not activate operational inference, publish a model, or change Databricks/Azure resources.

## Files

- `streamlit/pages/04_CAMS_Global_Forecast_Research.py` — interactive page for archived issue-cycle and governorate selection.
- `streamlit/research_forecast.py` — cohort validation, SHA-256 verification, model loading and +48h inference.
- `testing/unit/streamlit/test_research_forecast.py` — feature-order, non-negative output and fail-closed bundle tests.
- `infra/docker/streamlit.Dockerfile` — pinned runtime dependencies for model loading.
- `docker-compose.yml` — read-only mounts for model artifacts and the approved source manifest.

## Dashboard behavior

- Uses the archived CAMS issue cycles and governorate feature rows from the approved eight-day pilot. It is not a live data feed.
- Displays +48h PM2.5 ExtraTrees and PM10 CatBoost outputs beside the persistence baseline.
- Keeps +24h persistence as the preferred baseline; the UI shows its held-out comparison metrics and does not present +24h ML as the recommended option.
- Displays a Research-only warning, target semantics, cohort dates, and the 26/27 governorate spatial coverage limitation.
- Does not calculate AQI, generate health alerts, or claim ground-station validation.

## Integrity controls

At runtime, the page verifies:
- Expected cohort ID and Research-only / operational-ineligible flags.
- Source manifest SHA-256 matches the model summary and the original read-only mounted source manifest.
- SHA-256 and byte size for the two +48h model files, supervised sample CSV, held-out metrics CSV and model summary.
- Required feature schema and consistent repeated feature rows at the cycle/governorate grain.

The model artifacts and source data are mounted read-only in the Streamlit container.

## Runtime

Pinned inference dependencies:
- Streamlit 1.67.0
- pandas 2.2.3
- NumPy 2.1.3
- Joblib 1.4.2
- scikit-learn 1.6.1
- CatBoost 1.2.8

Only the local `streamlit` Compose service was rebuilt and recreated.

## Verification

- Focused tests: 3 passed.
- Full unit suite: **452 passed, 13 skipped**.
- Targeted Ruff: passed.
- Python compile checks: passed.
- `docker compose config --quiet`: passed.
- Container-side bundle and source-manifest verification: passed; 416 unique archived cycle/governorate cases and four metric rows loaded.
- Streamlit AppTest: 0 exceptions; 2 selectors, 9 metrics and 1 metrics table rendered.
- Local dashboard HTTP status: 200; Streamlit health endpoint: `ok`.
- `git diff --check`: passed.

One non-blocking Joblib warning remains in the wider suite because Windows `wmic` physical-core detection is unavailable; tests completed successfully.

## Backups

Pre-change copies are retained under `D:\Projects\EAQI_LOCAL_BACKUP_20261210`, including the original Streamlit Dockerfile and Compose file, plus pre-source-manifest-binding copies of the page/helper/Compose file.

## Release boundary

No Git commit or push. No Databricks/Azure mutation. No Model Registry write, Delta Gold publication, production deployment, or scheduled inference. The model remains a short-pilot CAMS output emulator, not an independently ground-truth-validated air-quality forecast.
