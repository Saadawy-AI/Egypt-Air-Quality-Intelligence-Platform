# EAQI Airflow Control Plane

**Reviewed:** 11 December 2026
**Timezone:** Africa/Cairo
**Runtime:** Apache Airflow 3.0.6 / LocalExecutor

## Purpose and architectural boundary

Airflow is the EAQI orchestration control plane. It schedules source ingestion, orders finite Databricks workloads, validates published product contracts, and exposes cross-layer health. It does not replace Spark, Delta Lake, Event Hubs, Databricks, or Streamlit:

- Python ingestion fetches provider data and publishes it to Azure Event Hubs using the Kafka protocol.
- Databricks runs the cloud Spark transformations and owns the Bronze -> Silver -> Gold progression in ADLS Gen2 / Delta Lake.
- Airflow submits and observes those Databricks Jobs, then validates and atomically swaps the JSON snapshots consumed by Streamlit.
- Local Kafka and local Spark services are development/diagnostic infrastructure; they are not the production cloud data path.
- PostgreSQL dedicated to Airflow stores orchestration metadata. It is not the analytical warehouse.

## Workflow inventory

| DAG | Schedule | Responsibility | Guardrails |
|---|---|---|---|
| `eaqi_databricks_data_pipeline` | Hourly, minute 25 | OpenAQ/Open-Meteo -> Event Hubs -> Bronze -> Silver -> AQI Gold -> Streamlit AQI snapshot | Serial runs, task-level timeouts, retry-safe Databricks idempotency, snapshot freshness and 27-governorate/48-hour validation |
| `eaqi_local_ingestion` | Hourly, minute 0 | Local development source ingestion -> local Kafka topics | Separate development/diagnostic path; it does not replace or publish to the production Event Hubs path |
| `eaqi_platform_health` | Every 15 minutes | Cross-layer read-only health of Airflow, Streamlit, local Kafka, Event Hubs, Databricks Job definitions, product snapshots and ML release policy | No Kafka publishing, no Databricks run-now, no compute startup |
| `eaqi_five_day_research_forecast` | Daily at 06:30 Africa/Cairo | NOAA GFS -> PM2.5/PM10 CatBoost inference -> validation -> atomic research-dashboard publication | Dedicated forecast virtual environment; 26-governorate research product; no production release or health-advisory claim |
| `eaqi_monthly_pm25_analytics` | Manual only | CAMS monthly Silver -> monthly Gold -> ranking snapshot | 27 unique governorates, 324 Gold fact rows, validated atomic snapshot |
| `eaqi_cams_eac4_gold_refresh` | Manual only | Qualified CAMS EAC4 hourly/daily/monthly Gold -> independent monthly verification -> Streamlit snapshot | Exact pre-created Job/task contract, no overlapping run, exact product row-count checks |
| `eaqi_databricks_ml_training` | Manual only (`schedule=None`) | Candidate training orchestration | Fail-closed preconditions; training is not launched unless release evidence and approvals pass |

All seven current DAGs are unpaused. Manual-only DAGs are intentionally not scheduled automatically. Old legacy DAG rows still visible in Airflow metadata are paused; their source files are no longer in the active DAG folder and their metadata is retained to preserve prior run history.

## Project health checks

The existing `eaqi_platform_health` DAG executes independent checks in parallel (maximum four concurrent health tasks):

1. Airflow metadata database, scheduler, triggerer and DAG processor health endpoint.
2. Main Streamlit application's native `/_stcore/health` endpoint.
3. Required topics on the local development Kafka broker.
4. Required production topics on Event Hubs through a Kafka metadata-only request.
5. Seven configured Databricks Jobs: Bronze, Silver, AQI Gold, AQI export, CAMS monthly Silver, monthly Gold and monthly export. Only Jobs API GET requests are used.
6. AQI dashboard snapshot: 27 unique current governorates, a fresh source retrieval, and the first 48 consecutive complete future hourly instants shared by all 27 governorates.
7. Monthly ranking snapshot: 27 unique governorates and 324 Gold fact rows.
8. CAMS EAC4 snapshot: passed validation, passed independent monthly verification, and exact hourly/daily/monthly row counts.
9. ML release policy: report disabled-by-policy unless explicitly configured; a health check never enables training.

The production Event Hubs check reads metadata only. It authenticates using the existing Airflow connection and never publishes messages, creates/deletes topics, or returns credentials. Databricks readiness checks inspect only existing Job definitions; they do not call `jobs/run-now`.

## AQI publication gate

The AQI snapshot is not considered ready merely because its JSON says `validation_status=passed`. The shared validator also:

- requires exactly 27 unique governorates in the current product;
- counts complete forecast timestamps separately for every governorate;
- requires the first 48 consecutive hourly forecast instants after the latest common model hour to be present for all 27 governorates;
- rejects source retrievals older than the snapshot's freshness threshold (default 180 minutes);
- normalizes timestamps to UTC before comparing provider/model time and retrieval age.

The same validator is used by the hourly export task and the project health DAG. This prevents a valid-but-short, non-contiguous, or stale historical snapshot from being republished as the current 48-hour product.

## ML release boundary

The operational five-day PM forecast remains a separately gated research-to-production transition. It is not part of the hourly AQI publication chain. `eaqi_databricks_ml_training` is manual-only (`schedule=None`) and fail-closed; its precondition task must pass the exact approved dataset manifest, hashes, task scope and owner approval before any candidate training job can be submitted. A failed precondition is an intentional safety stop, not permission to bypass the gate.

The separate `eaqi_five_day_research_forecast` DAG performs inference and publication only. It does not train models, change the release status, write to production Forecast Gold, or imply operational/health-advisory approval. The CatBoost models remain `TRAINED_RESEARCH_ONLY_NOT_OPERATIONAL`; their targets are CAMS EAC4 model-derived values rather than station measurements. The research dashboard must keep those limitations visible.

## Runtime and deployment

The Airflow stack uses LocalExecutor with a dedicated metadata database. The scheduler executes Python orchestration tasks; the DAG processor parses definitions; the API server serves Airflow; and the triggerer handles deferred work. The DAG folder is read-only bind-mounted into the scheduler and DAG processor, so code-only DAG edits do not require an image rebuild.

The daily forecast task runs in a dedicated virtual environment inside the Airflow image, isolated from Airflow's own Python dependencies. It receives only the required project code/model/analytics mounts; model and source assets are read-only, while the validated research output, dashboard publication folder and task logs are writable. The Windows Task Scheduler entry `EAQI Daily Five-Day Research Forecast` is disabled; Airflow is now the single scheduler for this daily workflow.

Docker Compose owns service lifecycle and container health checks. Airflow coordinates data and analytics workflows and monitors platform health; it is not granted unrestricted Docker control and is not intended to start/stop the entire Compose platform or cross the network boundaries of the OLTP/OLAP services.

## Verification performed — 11 December 2026

- Airflow 3.0.6 discovered all seven current DAGs with **zero import errors**. Scheduler, DAG processor, API server, triggerer and both PostgreSQL services are healthy.
- Airflow API health returned HTTP 200. The main Streamlit app (`localhost:18501`) and Operations Center (`localhost:18502`) both returned HTTP 200.
- The forecast virtual environment successfully imported NumPy, pandas, scikit-learn, CatBoost, ecCodes, OpenPyXL and Shapely. Both PM2.5/PM10 model artifacts loaded and the bundle retained its `TRAINED_RESEARCH_ONLY_NOT_OPERATIONAL` status. Required read-only assets were visible and the forecast, publication and log mounts were writable.
- `eaqi_five_day_research_forecast` was manually triggered and succeeded. It revalidated/reused the current published research batch; the next scheduled run is **12 December 2026 at 06:30 Africa/Cairo**. The legacy Windows Scheduled Task was verified as **Disabled**, leaving Airflow as the single scheduler for this workflow.
- `eaqi_local_ingestion` manual run succeeded. The same-day manual runs of `eaqi_monthly_pm25_analytics` and `eaqi_cams_eac4_gold_refresh` both succeeded. The manual and latest scheduled `eaqi_platform_health` runs passed.
- `eaqi_databricks_ml_training` stopped at `verify_training_preconditions`; no candidate training job was submitted. This is the intended fail-closed behavior while the research model lacks production release approval.
- The canonical-root `eaqi_databricks_data_pipeline` run was still executing its Event Hubs source-publication task at the last check; a previous scheduled run had failed in that same source-publication task. Do not treat the full cloud pipeline as green until the current run reaches snapshot export and the resulting health check passes.
- The full repository unit suite passed **731 tests**, with **14 integration/data-fixture tests intentionally skipped** because they require containerized Spark workers, an isolated PostgreSQL DSN, or optional local research datasets. One non-blocking Joblib CPU-core detection warning remains on Windows. Ruff checks, Python AST validation, Docker Compose configuration validation and `git diff --check` passed.
- The only active EAQI project directory is the canonical V2 repository. Other local project copies, backups, workspace artifacts and temporary audit files were consolidated under the ignored `.local_archive/` directory inside that repository. `.local_archive/` is excluded from both Git and Docker build contexts.

Docker Compose remains responsible for container lifecycle; Airflow orchestrates scheduled data/analytics workflows and monitors platform health. Historical project Docker volumes were preserved rather than pruned because they may contain persistent state.

An AQI health failure is intentionally visible when the published snapshot is stale, incomplete, or non-contiguous. This is a product-data warning, not an Airflow service failure. A healthy scheduler alone must never be presented as proof that the full cloud data pipeline has completed successfully.
