# EAQI v2 Migration Status

## Snapshot provenance

- Source repository: `Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform`
- Source branch at snapshot: `audit/streamlit-platform-hardening-2026-12-11`
- Source HEAD at snapshot: `2e65114a2fb74d07dd85194d09472cdbe2395940`
- Snapshot includes tracked files and non-ignored working-tree additions/modifications as of 2026-12-11.
- 952 project files were copied into the independent v2 workspace.
- Local secrets, environment files (except `.env.example`), credentials, certificates, `.git`, virtual environments, caches, and ignored runtime data were excluded.
- The original repository was not modified by the copy operation.

## Completed physical subsystem migrations

### 1. Test suites

- `testing/unit/` -> `tests/unit/`
- `testing/integration/` -> `tests/integration/`
- `testing/acceptance/` -> `tests/acceptance/`
- `testing/end_to_end/` -> `tests/end_to_end/`
- `testing/performance/` -> `tests/performance/`
- `postgres/tests/` -> `tests/postgres/`
- Updated `pytest.ini`, Spark and developer Compose overlays, VS Code tasks, maintenance scripts, active documentation and navigation.
- Historical dated reports retain original paths as historical evidence.

### 2. Control API

- Moved `control_api/` to `09_Consumption/APIs/control_api/`.
- Updated main Compose build context, developer bind mount, `scripts/configure_source_control.py`, regression-test file resolution and layer documentation.
- Kept the Dockerfile beside `app.py`, preserving its relative `COPY app.py` contract.

### 3. Streamlit applications

- Moved the complete dashboard package from `streamlit/` to `09_Consumption/Streamlit/`, including pages, shared UI, helpers, assets and components.
- Updated Compose host bind mounts, both Streamlit Dockerfile COPY sources, CI Ruff formatting path, project audit script, ML consumer contract, active architecture guides and analytics-layer navigation.
- Updated page-path regression checks and Python module imports.
- Added `09_Consumption/Streamlit` to pytest's import path. The third-party `streamlit` package remains unshadowed.
- Updated the daily forecast publisher to import its app helper from the new location.

## Completed physical migration: Azure Bicep foundation

- Moved `infra/azure/` to `12_Infrastructure_DevOps/Azure/`, preserving relative Bicep module references and the detailed Azure README.
- Updated CI Bicep compilation path, root README commands/links, docs index/project map, approved target-architecture path, and related layer navigation.
- No Azure deployment, resource mutation, or cloud-side action was performed.

## Completed physical migration: Docker runtime definitions

- Moved all Dockerfiles and Docker-specific patches from `infra/docker/` to `12_Infrastructure_DevOps/Docker/`.
- Updated all root Compose Dockerfile references, test contracts, the OLTP operations architecture guide, the root FIX_REPORT, and Streamlit/Dashboards layer navigation.
- Kept Compose build contexts at repository root; Dockerfile COPY source paths remain root-relative and unchanged.
- No images were built and no containers were started or restarted.

## Completed physical migration: Databricks job definitions

- Moved local Databricks job JSON definitions and their detailed README from `infra/databricks/` to `12_Infrastructure_DevOps/Databricks/`.
- Updated root documentation, project map, operational orchestration guide, numbered layer navigation, and the three maintenance scripts that resolve job JSON paths.
- Preserved job IDs, workspace notebook paths, job payload contents and deployment semantics. No Databricks Workspace reads/writes, deployments or job runs were performed.

## Completed physical migration: Airflow orchestration

- Moved DAGs, configuration notes and orchestration requirements from `airflow/` to `05_Orchestration/Airflow/`.
- Updated Compose host mounts, Airflow Dockerfile COPY sources, test contracts, project map, audit script, Databricks orchestration guide and all active layer navigation.
- Container destinations remain `/opt/airflow/dags` and `/opt/airflow/logs`; DAG IDs, task IDs and Databricks job IDs were not changed.
- No Airflow containers were restarted and no DAGs were triggered.

## Completed physical migration: PostgreSQL OLTP infrastructure

- Moved PostgreSQL bootstrap, OLTP schema, active migrations, audit utilities, dependency file and archived legacy schema material from `postgres/` to `12_Infrastructure_DevOps/PostgreSQL/`.
- Updated Compose host mounts, Python runtime dependencies, CI install paths, bootstrap/ERD scripts, regression tests and current OLTP documentation.
- Archived the unused PostgreSQL Gold-loader Dockerfile because its referenced loader modules are absent and no Compose service builds it.
- Preserved the OLTP-only boundary; no PostgreSQL OLAP schema was created or moved into the DWH layer. No database, container or volume was touched.

## Completed physical migration: Monitoring and notifications

- Split `monitoring/` into `11_Monitoring_Quality/monitoring/` and `10_Notifications/notifications/`.
- Updated Compose host bind mounts and developer mounts, monitoring/runtime Dockerfile sources, CI dependency installation, pytest import paths, audit script, API tests, PostgreSQL OLTP documentation and project map.
- Preserved the container runtime import path `monitoring.notifications.*` by assembling notification source under `/app/monitoring/notifications` in the monitoring image.
- No images were built; no containers were started, restarted or run.

## Completed physical migration: Ingestion package

- Moved the full Python ingestion package from `ingestion/` to `02_Data_Ingestion/Collectors/ingestion/`.
- Updated CI dependency paths, ingestion and Python-runtime Dockerfile sources, Airflow image source, developer and Spark-test Compose mounts, maintenance-script file paths, root README and project map.
- Preserved the import namespace `ingestion.*` with a temporary root package shim that points to the new package location; this avoids a broad simultaneous rewrite of application imports and DAG contracts.
- Confirmed `import ingestion`, `import ingestion.main`, and `import ingestion.openaq.pipeline` resolve to the new package location; package compileall passed.
- Full regression suite after the move: 694 passed, 16 skipped, 1 non-blocking joblib warning. Added a compatibility-path regression test. No containers or cloud jobs were started.

## Completed physical migration: Spark processing

- Moved Bronze jobs to `04_Big_Data_Processing/Bronze/bronze/`, Silver jobs to `04_Big_Data_Processing/Silver/silver/`, DWH helpers to `04_Big_Data_Processing/DWH/dwh/`, and shared helpers/jobs to `04_Big_Data_Processing/Shared_Components/`.
- Updated Spark module imports, Docker image COPY sources, runtime requirements path, Ruff per-file configuration, path-based regression tests and active layer navigation.
- Kept the legacy `spark.*` namespace through a compatibility package whose search path routes to the new layer locations; this preserves deployed module identifiers while callers are migrated.
- Preserved Databricks Workspace paths and checkpoint/data contracts; no cloud synchronization or Workspace mutation was performed.
- Focused Spark and implementation-contract tests: 29 passed. Full regression suite: 694 passed, 16 skipped, 1 non-blocking joblib warning.
- Ruff lint/format and all three Docker Compose configuration checks passed. No containers were started.

## Completed physical migration: Machine Learning

- Moved ML contracts to `07_Machine_Learning/Datasets/contracts/`, evaluation to `07_Machine_Learning/Evaluation/`, training and release gates to `07_Machine_Learning/Training/`, inference to `07_Machine_Learning/Inference/`, and ML-specific monitoring to `07_Machine_Learning/Evaluation/monitoring/`.
- Moved ML dependency manifest and project guide into `07_Machine_Learning/`.
- Preserved `ml.*` Python imports through a compatibility namespace. Updated Docker build sources, CI dependency path, Streamlit inference source, compose mount and Airflow training-gate paths.
- Kept ignored `ml/models/` local artifacts in place; no model files, training approvals, datasets or runtime outputs were moved or deleted.
- ML unit tests: 207 passed, 1 skipped (requires local git-ignored research artifacts).

## Completed physical migration: Machine Learning

- Moved ML contracts to `07_Machine_Learning/Datasets/contracts/`, evaluation to `07_Machine_Learning/Evaluation/`, training and release gates to `07_Machine_Learning/Training/`, inference to `07_Machine_Learning/Inference/`, and ML monitoring to `07_Machine_Learning/Evaluation/monitoring/`.
- Moved the ML dependency manifest and workspace guide into `07_Machine_Learning/`.
- Preserved legacy `ml.*` imports with small forwarding packages. Updated CI, Docker build sources, Streamlit inference source, compose bind mount and Airflow gate paths.
- Left ignored `ml/models/` artifacts in place; no datasets, model files or runtime outputs were moved or deleted.
- ML unit tests: 207 passed, 1 skipped (requires git-ignored local research artifacts).

## Completed physical migration: Lakehouse intake assets

- Moved the official-station intake templates into `06_Lakehouse_Storage/Data_Contracts/official_station_reference/`.
- Moved the tracked raw-storage placeholder into `06_Lakehouse_Storage/Bronze_Storage/raw/`.
- Updated the ingestion source catalog and Egyptian sources guide; validated the catalog JSON.
- Did not move ignored runtime datasets, logs, references, checkpoints or model artifacts. These require separate dependency, retention and storage-contract validation.

## Validation evidence after the current physical migrations

| Check | Result | Scope |
|---|---|---|
| Full pytest suite | 694 passed, 16 skipped, 1 non-blocking warning | Windows / Anaconda Python 3.13.5; local CI-only Kafka SASL placeholders supplied |
| Control API focused suite | 5 passed | `tests/unit/control_api/test_app.py` |
| Ruff lint | Passed | `ruff check .` after monitoring/notifications migration |
| Ruff formatting | Passed | `ruff format --check .` (8 pre-existing formatting differences corrected) |
| Ruff formatting | Passed | `ruff format --check 09_Consumption/Streamlit/ tests/unit/control_api` |
| Streamlit syntax | Passed | `python -m compileall -q 09_Consumption/Streamlit` |
| Azure Bicep | Passed | `12_Infrastructure_DevOps/Azure/main.bicep` |
| Main Compose config | Passed | `docker compose config --quiet` |
| Developer Compose config | Passed | `docker compose -f docker-compose.devtools.yml config --quiet` |
| Spark test overlay config | Passed | `docker compose -f docker-compose.spark-test.yml config --quiet` |
| API Compose build context | Updated | Points to `09_Consumption/APIs/control_api`; image not built |
| Streamlit Dockerfile sources | Updated | Both Dockerfiles copy from `09_Consumption/Streamlit`; images not built |
| Container/runtime checks | Not run | No containers started or restarted |

The test run required CI-only placeholder values for both Kafka SASL environment variables because the local ignored `.env` file contains a placeholder password but no username. No secret values were printed or committed. Sixteen tests were skipped for the documented reasons: Spark-in-Docker execution, isolated PostgreSQL DSN, and absent git-ignored research artifacts. One non-blocking joblib physical-core detection warning occurred.

## Current repository state

- Local v2 repository: branch `main`, independent of the legacy repository.
- Baseline commit: `b4630b96dad545775fb92baa1420b876373185b7`.
- Migration-map/test-portability commit: `3ff0ac8`.
- Baseline validation documentation commit: `effcad7`.
- Test-suite migration commit: `c9d2e8d`.
- Control API migration commit: `7c3a723`.
- Streamlit migration commit: `ffd388b`.
- Remaining runtime packages (`04_Big_Data_Processing/` + `spark/` compatibility namespace and `ml/`) have not yet been physically relocated.
- The approved 12-layer directory skeleton exists.
- Local `.env` placeholders are ignored by Git and were used only for local Compose/test configuration.
- No v2 GitHub repository has been created or published yet.
- No Azure or Databricks deployment was performed.

## Remaining acceptance gates

1. Commit and review the ingestion migration and its compatibility shim.
2. Continue with Data/Lakehouse storage and Data Sources/Transport migrations.
3. Update all Python imports, Dockerfiles, Compose mounts, Airflow DAG paths, CI workflows, Databricks packaging paths, scripts and tests for each moved subsystem.
4. Keep PostgreSQL OLTP separate from the analytical DWH assets.
5. Reconcile local Spark code with Databricks Workspace code before any cloud upload or job-path change.
6. Build and run the local Docker services, then verify Streamlit/API endpoints and service health.
7. Run cloud Azure/Databricks validation and a complete source-to-dashboard end-to-end test.
8. Complete rollback/recovery validation and obtain explicit production approval.
9. Publish the v2 repository and only then consider archiving the legacy repository. Do not delete the legacy repository during migration.

This repository remains a migration staging workspace, not yet production-ready or a replacement for the legacy repository.

## Completed physical migration: source registry, provider adapters and transport

- Moved the governed source runtime registry and full source catalog into 01_Data_Sources/Registry/. The legacy ingestion.sources package discovers the new registry path and preserves ingestion.sources.catalog imports.
- Moved OpenAQ, Open-Meteo Air Quality/CAMS Global and Open-Meteo Weather API clients into 02_Data_Ingestion/Source_Adapters/. Legacy client import paths remain aliases to the relocated module objects, preserving monkeypatch behavior and call sites.
- Moved the Kafka producer and consumer clients into 03_Data_Transport/Kafka/, and shared Kafka/Event Hubs security helpers into 03_Data_Transport/Security/. The legacy ingestion.producers, ingestion.consumers and ingestion.config.kafka_security module paths remain compatibility aliases.
- Updated the runtime source registry module references, provider and transport layer READMEs, active provenance contract path, architecture path map, root README and Project Map.
- Updated ingestion and Airflow Docker image inputs and developer Compose bind mounts to include all relocated runtime modules.
- Added regression tests that verify both the old import surface and the new physical module locations.
- No Kafka topic names, source codes, message schemas, record-key behavior, Event Hubs consumer groups, authentication semantics, Databricks job payloads, checkpoints, credentials or live cloud resources were changed.
- No containers or cloud jobs were started during this migration.

- Final validation: 698 passed, 16 expected skips, 1 non-blocking Windows/joblib CPU-detection warning. Ruff lint and formatting checks passed; `git diff --check` passed; default, devtools and Spark-test Docker Compose configurations validated successfully. The full test suite ran with isolated local-Kafka environment variables; no `.env` or secret files were modified.


## Completed physical migration: Gold publishers and analytics products

- Moved the hourly AQI Delta Gold publisher to 04_Big_Data_Processing/Gold/AQI/ and the monthly PM2.5 Star Schema publisher to 04_Big_Data_Processing/Gold/Monthly/.
- Moved the hourly AQI consumer snapshot exporter to 08_Analytics/AQI_Analytics/.
- Moved the monthly ranking and CAMS EAC4 Gold snapshot exporters, plus the CAMS EAC4 descriptive analytics/reporting utility, to 08_Analytics/Aggregations/.
- Preserved scripts/run_cams_analytics.py as a backwards-compatible launcher; moved notebook sources are maintained only in their canonical architecture folders.
- Updated static contract tests, current architecture docs, DWH/Gold/Analytics navigation, scripts inventory and Databricks local-source ownership documentation. Historical dated reports remain unchanged as evidence of the previous source layout at their report dates.
- Databricks deployed notebook paths, Job IDs, Job JSON, Airflow orchestration, schemas, Delta storage locations, manifests, checkpoints and Streamlit snapshot paths were not changed. No Workspace sync, Job execution, cloud mutation, container build or container start was performed.


- Final validation for this migration: 702 passed, 16 skipped, and one non-blocking Windows/joblib CPU-detection warning. Ruff lint passed; 807 files passed Ruff formatting. All six relocated notebook/analytics sources passed Python syntax compilation. `git diff --check` passed, and the default, devtools, and Spark-test Docker Compose configurations validated successfully.
- Added file-specific Ruff F821 allowances for the five Databricks notebook-source files that intentionally resolve `spark` and `dbutils` from the managed Databricks runtime. Ordinary Python analytics code remains subject to the normal undefined-name checks.
- No Docker image build/container start, Databricks Workspace sync, Job run, Azure mutation, or cloud deployment was performed.
