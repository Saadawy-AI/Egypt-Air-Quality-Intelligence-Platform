# EAQI Airflow Ingestion Repair and AQI Horizon Recheck

**Date:** 10 December 2026
**Timezone:** Africa/Cairo
**Repository:** `D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform`

## 1. Airflow source-ingestion defect repaired

The Airflow source task `publish_fresh_sources_to_eventhubs` had failed on 11 consecutive hourly DAG runs (12:25–22:25 Cairo) with:

```
ModuleNotFoundError: No module named 'ml'
```

The Airflow image intentionally contains `ingestion/` and `airflow/dags/`, but not the ML research package. However, `ingestion/common/open_meteo_pipeline.py` imported `ml.evaluation.forecast_vintage_archive.write_snapshot` at module load time even when forecast-vintage archiving was disabled.

### Code change

- Removed the eager import of the ML archive module.
- Kept the existing `write_snapshot` interface as a lazy wrapper that imports the optional writer only when the archive branch calls it.
- Added `testing/unit/ingestion/test_ingestion_import_without_optional_ml.py`. It starts a fresh Python subprocess, deliberately blocks all `ml` imports, and confirms `ingestion.main` still imports successfully.
- Existing archive opt-in tests continue to verify that the writer is invoked only when the feature is enabled.

Files changed:
- `ingestion/common/open_meteo_pipeline.py`
- `testing/unit/ingestion/test_ingestion_import_without_optional_ml.py`

### Verification and deployment

| Check | Result |
|---|---|
| Targeted ingestion tests | 18 passed |
| Full unit suite | **628 passed, 13 skipped** |
| Ruff check | Passed on both changed Python files |
| Ruff format check | Passed on both changed Python files |
| Airflow image build | Succeeded |
| Image | `egypt-air-quality-airflow:local` |
| Image ID | `sha256:803cef24258d3377b98d72266cc67097f9ae22739d91c8705e19c3aadfd8707b` |
| Scheduler container | Recreated with the new image |
| Scheduler health | `healthy` |
| In-container import | `ingestion.main` imports successfully |
| ML package in Airflow image | Absent, as intended |

The full test suite's 13 skips are existing Spark/PostgreSQL integration tests that require their dedicated Linux Spark runtime or isolated PostgreSQL test DSN. One non-blocking Joblib Windows physical-core detection warning remains.

The target DAG `eaqi_databricks_data_pipeline` remains unpaused. At final inspection there were zero active DagRuns. No manual ingestion, Databricks Job, SQL statement, cluster start, or warehouse start was initiated.

## 2. 48-hour AQI shortfall diagnosed

The earlier Gold publication failed its 48-hour gate with only 38 future hours per governorate. The gate itself is correct and was not weakened.

A separate read-only Open-Meteo request was made on 10 December at **21:14:48 UTC (23:14:48 Cairo)**. It used the same configured AQI variables, `forecast_days=7`, `domains=cams_global`, and all 27 governorate coordinates.

### Direct provider result

| Metric | Result |
|---|---:|
| Governorates checked | 27 |
| Latest common complete past hour | 2026-12-10 21:00 UTC |
| Complete future hours required from that common hour | 48 |
| Governorates with all 48 future hours | **27 / 27** |
| Minimum coverage across governorates | 48 |
| Maximum coverage across governorates | 48 |
| Complete future hours from the live request time | 97 per governorate |
| CAMS Global last-run availability | 2026-12-10 09:41:24 UTC |
| Provider data end time | 2026-12-15 01:00 UTC |

Completeness was evaluated across all seven AQI fields consumed by the Gold publisher: overall US AQI and its six pollutant subindices. The direct request returned 48 contiguous hourly future records for every governorate.

### Cause analysis

The prior successful Silver processing ended at approximately **09:41:01 UTC (11:41:01 Cairo)**. The current provider metadata reports that the new CAMS Global run became available at **09:41:24 UTC**, approximately 23 seconds later. This makes it likely that the last ingested Silver batch captured the preceding provider run.

The next hourly Airflow source-ingestion attempts then failed because of the optional `ml` import. The Silver layer therefore did not receive the newer provider response, while the Gold publisher kept evaluating the older stored horizon. As wall-clock time advanced without a fresh source batch, the number of future hours remaining in Silver decreased.

This is consistent with the sequence:
1. The previously ingested response had an earlier model-data end time.
2. A newer CAMS Global run became available just after the final successful Silver processing.
3. Subsequent source-ingestion runs failed before fetching or publishing new records.
4. Gold correctly failed closed as the stale forecast window fell below 48 hours.

The live API check now proves that the provider can supply the required 48 hours. It does **not** yet prove that the new records have reached Bronze/Silver or that Gold has been republished.

### Configuration decision

- `OPEN_METEO_FORECAST_DAYS=7` is already configured in the scheduler; it was not changed.
- The Air Quality API supports a 0–7 day request parameter, while Open-Meteo lists CAMS Global's forecast dataset as a five-day model product. Requesting seven days does not guarantee seven fully populated days.
- No AQI coverage threshold was relaxed, and no missing values were filled.

## 3. Current production boundary

The scheduler code repair is deployed and the scheduler is healthy. The existing hourly DAG is enabled and can resume its normal schedule.

The Databricks Gold manifest was last observed in `publishing` after the failed 11:53 Cairo run. It will remain unvalidated until a complete Gold publication succeeds. The local/Streamlit AQI snapshot has not been refreshed by this repair alone.

No Databricks Job was manually launched to avoid an unapproved paid cloud execution. The next scheduled pipeline run is the path to ingest the fresh provider response and then execute Bronze → Silver → Gold → snapshot export under the existing orchestration.

## 4. Preservation

A pre-edit backup of the existing ingestion module, archive-opt-in test, Dockerfile, Compose file, and pipeline DAG was created at:

`D:\Projects\EAQI_RUNTIME_FIX_BACKUP_20261210`

No Git commit or push was made. Existing local research data, Azure resources, Databricks objects, Jobs, secrets, checkpoints, and other Airflow services were not modified.
