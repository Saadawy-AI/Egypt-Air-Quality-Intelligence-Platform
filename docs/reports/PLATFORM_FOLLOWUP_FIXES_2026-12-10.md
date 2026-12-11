# EAQI follow-up fixes - 2026-12-10

PR #2 was squash-merged into `main` after all CI checks passed. This commit adds the fixes below.

## Fixed in code
| ID | Finding | Fix |
|---|---|---|
| EAQI-040 (P1) | PR #2 made the Databricks idempotency token stable across retries. Databricks `run-now` returns the existing run for a reused token even if it failed, so every Airflow retry re-awaited the failed run and could never recover. | `airflow/dags/databricks_retry.py`: attempt 1 uses the base token; a retry first awaits an active or successful run, otherwise it submits with a retry-scoped token. |
| EAQI-041 (P2) | The monthly analytics DAG still used attempt-scoped tokens with no reuse check, so a retry could duplicate the Gold publication. | Uses the same helper. |

## Verified in Databricks (read-only)
- `eaqi_fact_governorate_aqi_hourly`: 1,917 rows, 27 governorates, 0 duplicate governorate-hours, 0 duplicate `record_id`, 0 null AQI. Category codes match the US EPA bands. One value is 504 (> 500, Hazardous).
- `eaqi_vw_governorate_aqi_current`: 27 rows, all at the same model hour.
- UC metadata drift (EAQI-011) is resolved: the fact has 44 catalog columns. `dim_governorate.governorate_key` is INT.

## Open (owner action)
- EAQI-042: `docker-compose.yml` `airflow-scheduler` does not pass `OPEN_METEO_FORECAST_DAYS`, so ingestion uses the code default of 7 instead of the `.env` value of 3. Add `OPEN_METEO_FORECAST_DAYS: ${OPEN_METEO_FORECAST_DAYS:-3}` to its `environment`.
- EAQI-043: `.env.example` documents `DATABRICKS_GOLD_ANALYTICS_JOB_ID` and `DATABRICKS_RANKING_EXPORT_JOB_ID`, but the monthly DAG reads `DATABRICKS_CAMS_ANALYTICS_SILVER_JOB_ID`, `DATABRICKS_MONTHLY_ANALYTICS_GOLD_JOB_ID` and `DATABRICKS_MONTHLY_ANALYTICS_EXPORT_JOB_ID`. Overrides under the documented names have no effect.
- EAQI-044: the local snapshot test asserts exactly 1,485 AQI series rows. The current Gold data has 1,917, so the test fails locally once a new snapshot is exported. Replace the exact count with structural checks.
- EAQI-045: in Streamlit, `app.py` says the app shows no hourly data, but page 01 is hourly. Page 01 can show `nan` if an AQI is null. The ops page uses the deprecated `pd.Timestamp.utcnow()` and a hard-coded Airflow URL.
- `eaqi_cams_eac4_gold_refresh` still uses an attempt-scoped token. Its preflight blocks concurrent runs but not a post-success retry.
- Unchanged from PR #2: post-merge deployment and governance items (EAC4 data and gate files, Gate 0A, CAPMAS, service principal, Azure). EAC4 training remains BLOCKED.
