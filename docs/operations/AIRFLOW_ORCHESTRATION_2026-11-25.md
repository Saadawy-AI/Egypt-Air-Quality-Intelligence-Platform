# Airflow Orchestration Architecture

**Updated:** 2026-12-07
**Airflow version:** 3.0.6
**Executor:** LocalExecutor
**Runtime status:** Cutover completed; integrated Docker stack is running on LocalExecutor.

> **Historical note — 12 December 2026:** This runbook predates the latest orchestration cleanup. The dedicated candidate-training DAG has since been removed from the Airflow DAG folder. The current inventory has six DAGs; the existing research-forecast DAG performs inference only. Candidate training remains outside Airflow and is protected by the ML training release gate. The older runbook content below is retained for migration history and should not be treated as the current runtime schedule.\n\n> **Current inventory reconciliation (2026-12-09): The active repository now defines six DAGs. The Databricks data pipeline is hourly; monthly CAMS analytics and CAMS EAC4 Gold refresh are manual. Local ingestion, platform health, and ML training remain paused. AQI and monthly export tasks retrieve Databricks notebook output, validate it, and atomically publish dashboard snapshots. The ML DAG remains paused. Five historical paused DAG records may still appear in Airflow metadata; they are not active repository DAGs.

## 1. Responsibility boundary

Airflow coordinates work; it is not a data-processing engine.

- Local Airflow schedules and invokes the Python ingestion entry point that publishes source data to local Kafka during development.
- Cloud Bronze, Silver, Gold and ML processing are executed by pre-created Azure Databricks Jobs.
- Airflow submits Databricks Jobs through the workspace Jobs API and waits for terminal status.
- Spark transformations, feature engineering, model training and inference do not run inside Airflow containers.
- Airflow DAGs do not connect directly to OLTP or OLAP PostgreSQL.
- Airflow metadata is stored in its own dedicated PostgreSQL database and named volume.
- Kafka is the local development broker; Azure Event Hubs is the production event-ingestion target.
- Wokwi/IoT simulation and all backup workflows are outside this platform design.

## 2. Runtime topology

The active Airflow services are:

| Service | Responsibility |
|---|---|
| airflow-api-server | Airflow UI and REST API |
| airflow-scheduler | Scheduling and LocalExecutor task execution |
| airflow-dag-processor | DAG file parsing |
| airflow-triggerer | Deferrable task support |
| airflow-init | Metadata schema migration and initial admin creation |
| airflow-meta-postgres | Dedicated Airflow metadata store |

The integrated stack no longer uses CeleryExecutor, Redis, Celery workers, queue routing or a backup worker. The four active DAGs are created paused by default. LocalExecutor parallelism is constrained for a developer workstation.

The previous Celery worker and Redis containers were stopped and removed after confirming there were no active or reserved Celery tasks. Their named data volumes were not deleted. The old Redis volume, project-data volume and ML-candidates volume remain present. No Docker volume was removed or pruned.

The dedicated Airflow metadata PostgreSQL container was recreated as part of Compose reconciliation, but it reattached the existing named volume `egypt-air-quality_airflow_meta_postgres_data`. The Airflow 3.0.6 metadata migration completed successfully, and the existing administrator account was retained. The metadata database was not reset or dropped.

Two Compose entry points are retained:
- docker-compose.yml: integrated project stack; Airflow UI on 127.0.0.1:8082.
- Historical note: the former isolated local Airflow + Kafka stack is retired and preserved at archive/compose_legacy/docker-compose.local.yml. Use the canonical root docker-compose.yml for the active runtime.

Both use LocalExecutor and create DAGs paused by default. DAG files are mounted read-only in the local Compose profile and baked into the Airflow image for the integrated profile.

## 3. Active DAG inventory

| DAG ID | Schedule | Responsibility | Initial state |
|---|---|---|---|
| eaqi_local_ingestion | Hourly | Run the ingestion entry point and publish source data to local Kafka. | Paused |
| eaqi_databricks_data_pipeline | Manual | Submit Bronze, then Silver, then Gold Databricks Jobs; wait for each to succeed. | Paused |
| eaqi_databricks_ml_training | Sunday 03:00 UTC | Submit the candidate training/evaluation Databricks Job. | Paused |
| eaqi_platform_health | Every 10 minutes | Read-only validation of the required local Kafka topics. | Paused |

The Databricks pipeline remains manual until the workspace, identity permissions, job definitions and numeric job IDs are configured and verified. No job is created by Airflow.

Five legacy DAG records remain in the metadata database, all paused, to preserve their historical metadata. Their old Python source files are no longer present in the active DAG directory. No backup DAG was triggered during this cutover; its legacy metadata remains paused. One legacy monitoring DagRun remains marked `running` in metadata, but all four of its task instances are `scheduled`; Celery inspection showed no active or reserved tasks. This stale historical run was not deleted or rewritten during cutover.

## 4. Databricks integration

`airflow/dags/databricks_jobs.py` is a small Jobs API client:
- Uses Azure Identity `DefaultAzureCredential` and the Azure Databricks resource audience.
- Calls the workspace Jobs API `POST /api/2.1/jobs/run-now`.
- Polls `GET /api/2.1/jobs/runs/get`.
- Fails the Airflow task if the Databricks run does not terminate successfully or exceeds its configured timeout.
- Uses deterministic idempotency tokens on Airflow retries.
- Does not use a Databricks personal access token or the Azure Resource Manager endpoint for Jobs API calls.

Required runtime settings:
- DATABRICKS_WORKSPACE_URL
- DATABRICKS_BRONZE_JOB_ID
- DATABRICKS_SILVER_JOB_ID
- DATABRICKS_GOLD_JOB_ID
- DATABRICKS_ML_JOB_ID

A usable Azure identity must be made available to the Airflow scheduler. For local Docker development, configure `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET` in the ignored local environment file. In an Azure-hosted execution environment, prefer managed or workload identity. The Airflow image does not bundle Azure CLI. Validate identity acquisition and required Databricks workspace permissions before enabling the cloud DAGs.

## 5. Image dependencies and security

- The Airflow image is based on `apache/airflow:3.0.6`.
- `airflow/requirements-orchestration.txt` contains only the lightweight libraries needed by the scheduler: kafka-python, python-dotenv and azure-identity.
- Image dependencies are installed against the official Airflow 3.0.6 / Python 3.12 constraints file.
- Spark, pandas, PyArrow, ML training libraries and historical batch-processing dependencies are not installed in the Airflow image.
- Airflow uses a dedicated metadata database and must not receive OLTP or OLAP application credentials.
- The local ingestion task receives only the Kafka client configuration and source-ingestion settings it needs.
- The integrated scheduler has access to the local Kafka network; it is not attached to OLTP or OLAP application networks.
- Airflow secrets remain in ignored environment files or a future managed-identity/secret-store integration.
- Keep all schedules paused until their targets and side effects have been reviewed.

## 6. Operational safety

- Do not add backup DAGs, database dump tasks, lake snapshots, R2 upload tasks, or Docker lifecycle control to Airflow.
- Do not run local Spark jobs or ML training from Airflow.
- Do not let Airflow write to OLTP or OLAP directly.
- Do not trigger ingestion or Databricks DAGs until their external effects, idempotency and credentials have been checked.
- Do not remove or recreate the existing Airflow metadata volume.
- Do not use `docker compose down -v`, volume removal, pruning, or metadata database resets as part of Airflow maintenance.
- Do not deploy Azure resources or create Databricks Jobs without separate approval.

## 7. Cutover and validation record — 2026-12-07

Completed:
- Rebuilt the Airflow image using official Airflow 3.0.6 constraints.
- Verified `pip check`: no broken requirements.
- Verified imports for Airflow, kafka-python, python-dotenv and Azure Identity.
- Verified `from ingestion.main import run_ingestion` imports successfully in the scheduler image; ingestion was not executed.
- Reconciled the metadata database using `airflow db migrate`; migration completed and existing admin account remained.
- Started the API server, scheduler, DAG processor and triggerer; all four containers report healthy.
- Confirmed scheduler configuration `LocalExecutor` and `dags_are_paused_at_creation=true`.
- `airflow dags list-import-errors` returned an empty list.
- Confirmed all four new DAGs are present and paused.
- Ran `airflow dags test eaqi_platform_health 2026-12-07`; the read-only Kafka health task succeeded and authenticated to the local SASL_SSL broker, confirming the four required topics.
- Removed stopped legacy Celery/Redis/model-volume-init containers only after confirming no active or reserved Celery tasks. No volumes were removed.
- Docker Compose configuration validation, Ruff, Python compilation and `git diff --check` passed. The latest offline suite recorded 205 passed and 6 Spark tests deselected on Windows.

Not performed:
- No local ingestion DAG was triggered; no new source data was ingested.
- No Databricks data or ML Job was submitted; Azure identity and job IDs are not yet live-verified.
- No ML training, model promotion, backup, lake snapshot or R2 upload was run.
- No Spark tests were run on Linux/Docker as part of this cutover.
- No production readiness certification is implied.

The legacy monitoring DagRun described above remains a metadata-only cleanup item. Its task instances are not running, and the old DAG is paused. Preserve it unless a separately reviewed metadata-cleanup action is approved.
