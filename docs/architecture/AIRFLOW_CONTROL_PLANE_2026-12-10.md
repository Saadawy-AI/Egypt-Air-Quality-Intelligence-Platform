# EAQI Airflow Control Plane

**Reviewed:** 10 December 2026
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
| `eaqi_platform_health` | Every 15 minutes | Cross-layer read-only health of Airflow, Streamlit, local Kafka, Event Hubs, Databricks Job definitions, product snapshots and ML release policy | No Kafka publishing, no Databricks run-now, no compute startup |
| `eaqi_monthly_pm25_analytics` | Manual only | CAMS monthly Silver -> monthly Gold -> ranking snapshot | 27 unique governorates, 324 Gold fact rows, validated atomic snapshot |
| `eaqi_cams_eac4_gold_refresh` | Manual only | Qualified CAMS EAC4 hourly/daily/monthly Gold -> independent monthly verification -> Streamlit snapshot | Exact pre-created Job/task contract, no overlapping run, exact product row-count checks |
| `eaqi_databricks_ml_training` | Manual only; paused | Candidate training orchestration | Disabled by default; fail-closed preconditions; no operational forecasting release is implied |
| `eaqi_local_ingestion` | Hourly definition; paused | Local development broker ingestion | Paused to avoid duplicating the production Event Hubs ingestion path |

Old legacy DAG rows still visible in Airflow metadata are paused. Their source files are no longer in the active DAG folder. They are retained as historical metadata rather than deleted, preserving prior run history.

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

The operational five-day PM forecast remains a separately gated research-to-production transition. It is not part of the hourly AQI publication chain. The ML DAG stays manual and paused, and its environment flag remains disabled. Do not copy the entire research `ml/` tree into the slim Airflow image or enable training merely to make a health check green. The authoritative task-scoped release gate runs in the Databricks training workload and requires the exact approved dataset manifest, hashes, task scope and owner approval.

## Runtime and deployment

The Airflow stack uses LocalExecutor with a dedicated metadata database. The scheduler executes Python orchestration tasks; the DAG processor parses definitions; the API server serves Airflow; and the triggerer handles deferred work. The DAG folder is read-only bind-mounted into the scheduler and DAG processor, so code-only DAG edits do not require an image rebuild. The shared image remains intentionally slim and excludes Spark and the ML research package.

Docker Compose owns service lifecycle and container health checks. Airflow coordinates data and analytics workflows; it is not intended to start/stop the entire Docker Compose platform or to cross the network boundaries of the OLTP/OLAP services.

## Verification performed

The Airflow-specific unit suite passes **59 tests**. The complete repository unit suite passes **661 tests**, with **13 intentionally skipped** for containerized Spark/Python-worker integration or an isolated PostgreSQL DSN; one non-blocking Joblib CPU-core detection warning remains. Ruff check, Ruff format check, Docker Compose configuration validation, and `git diff --check` pass. Airflow reports no DAG import errors.

Runtime checks from the scheduler container confirmed all Airflow components healthy, the main Streamlit endpoint HTTP 200, required local Kafka topics present, production Event Hubs metadata accessible, all seven configured Databricks Job definitions matching, and the Monthly/CAMS EAC4 snapshots passing validation. The ML health status remains disabled-by-policy.

The first scheduled health run at 23:30 Cairo correctly flagged the then-published AQI product at 46/48 future hours while the hourly refresh was pending. The pre-existing scheduled 23:25 core pipeline then completed source publishing, Bronze, Silver, AQI Gold and snapshot export successfully at 23:44:30 Cairo. The refreshed product passed 27-governorate validation with 48 common consecutive future hours (1,944 series rows) and a 22.1-minute source age against a 180-minute limit. The 23:45 health run passed all nine health tasks.

The core refresh was the already-scheduled Airflow run, not a manual Databricks run initiated during this review. No Databricks Jobs, warehouses, clusters, or SQL workloads were manually started for health checks.

An AQI health failure is intentionally visible when the published snapshot is stale, incomplete, or non-contiguous. This is a product-data warning, not an Airflow service failure. A healthy scheduler alone must never be presented as proof that the full cloud data pipeline has completed successfully.
