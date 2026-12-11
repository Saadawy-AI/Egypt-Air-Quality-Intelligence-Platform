# EAQI follow-up fixes — 2026-12-10

## Implemented on this review branch
- EAQI-042: pass `OPEN_METEO_FORECAST_DAYS` to `airflow-scheduler` with default `3`.
- EAQI-043: add the three canonical monthly DAG job-ID names to `.env.example`; explicitly label the former names as legacy aliases.
- EAQI-045 / Streamlit:
  - Correct the monthly Analytics page description so it acknowledges the hourly AQI page.
  - Format nullable AQI metrics safely and validate required current/series columns.
  - Require 27 distinct governorates in current and series data, and reject duplicate governorate-hour grains.
  - Use timezone-aware UTC timestamps, a configurable `AIRFLOW_UI_URL`, and a safe fallback for unexpected notification severity values.
  - Configure the Cross-Source artifact directory through `EAQI_CROSS_SOURCE_ANALYTICS_DIR`; validate all required files/columns, tolerate absent KPI fields and empty tables, and avoid direct-key failures.
- EAQI-044: the originally reported local test asserting exactly 1,485 AQI series rows was not present in the `main` tree. Added `testing/unit/streamlit/test_aqi_snapshot_contract.py` as structural regression coverage instead. It validates 27 unique current/series governorates, required fields, unique governorate-hour grains, and non-empty series without assuming a fixed row count. It exercises 1,485, 1,917, 1,944 and 2,160-row examples.
- 47h/48h issue: widen the Silver source prefilter by the 180-minute freshness allowance, then trim Gold to an exact 24-hour history and 48-hour forecast relative to the latest common model hour. The publisher now fails closed unless all 27 governorates have contiguous 24-hour history and 48-hour forecast windows. Added `testing/unit/dwh/test_aqi_forecast_window_contract.py`.
- EAC4 manual refresh: reuse the shared retry-safe Databricks submission helper so active/successful runs are reused and genuine failed runs can be resubmitted with a retry-scoped token.

## Verification boundary
These are repository changes only. CI validates Python tests, Ruff and the Compose model. The Databricks notebook itself has not been executed against the live workspace after the 48-hour window change; the new 48-hour coverage guard will explicitly reject a publication if the source still supplies only 47 contiguous forecast instants.

No Docker image rebuild/restart, Airflow execution, Databricks job run, deployment, checkpoint change, Azure/network/RBAC change, branch-protection change, CAPMAS/Gate 0A approval, or ML approval/gate change was performed. EAC4 training remains BLOCKED.
