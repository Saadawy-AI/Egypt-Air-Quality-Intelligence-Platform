# EAQI v2 Repository Migration Map

## Objective

Move the complete, current EAQI codebase into the approved 12-layer repository layout while preserving application behavior, cloud contracts, data lineage, runtime state compatibility, and reproducibility.

## Snapshot provenance

The v2 staging repository was copied from the working tree of `audit/streamlit-platform-hardening-2026-12-11`, not from `main` alone. The snapshot includes tracked files plus non-ignored local additions and modifications. It intentionally excludes `.git`, local `.env` files/secrets, virtual environments, caches, ignored generated datasets, model binaries, checkpoints, and runtime logs. The source repository has not been modified.

## Target placement map

| Current source path | Target path | Notes / dependencies |
|---|---|---|
| `ingestion/` | `02_Data_Ingestion/Collectors/ingestion/` | COMPLETED: source package physically moved; Compose mounts, Docker COPY paths, CI dependencies, maintenance scripts and active docs updated. A temporary root `ingestion` import shim preserves existing Python imports until downstream consumers are migrated. |
| `ingestion/producers/` and producer entry points | `02_Data_Ingestion/Producers/` | Keep shared ingestion utilities with the package; avoid duplicate producer implementations. |
| `ingestion/sources/`, source clients and adapters | `01_Data_Sources/<provider>/` and `02_Data_Ingestion/Source_Adapters/` | Separate provider metadata/contracts from executable adapters; do not duplicate clients. |
| Kafka transport configuration and security | `03_Data_Transport/Kafka/` and `03_Data_Transport/Security/` | Broker runtime remains configured through Compose; update mounts and certificates paths. |
| Event Hubs configuration | `03_Data_Transport/Azure_Event_Hubs/` | Keep secret values out of Git; preserve managed identity and namespace contracts. |
| `spark/bronze/` | `04_Big_Data_Processing/Bronze/bronze/` | COMPLETED locally; import namespace preserved. Reconcile local and Workspace copies before syncing. |
| `spark/silver/` | `04_Big_Data_Processing/Silver/silver/` | COMPLETED locally; preserve checkpoint names, schemas, deduplication keys, and watermark semantics. |
| Spark Gold jobs / AQI logic | `04_Big_Data_Processing/Gold/` | Map only actual production logic; research-only prototypes remain explicitly labeled. |
| `spark/dwh/` and warehouse models | `04_Big_Data_Processing/DWH/dwh/` | COMPLETED locally; distinguish production DWH assets from prototypes and PostgreSQL OLTP. |
| `spark/*.py` and `spark/jobs/` | `04_Big_Data_Processing/Shared_Components/spark/` and `spark_jobs/` | COMPLETED locally; imports, Docker sources and tests updated. |
| `airflow/` | `05_Orchestration/Airflow/` | Update DAG discovery, Docker mounts, image build context, and deployment paths. |
| `data/` runtime assets | `06_Lakehouse_Storage/` | Split Bronze/Silver/Analytics/Forecasts/Contracts; generated data remains external/local, not committed by default. |
| `07_Machine_Learning/Datasets/contracts/` | `07_Machine_Learning/Datasets/contracts/` | COMPLETED locally; versioned contracts preserved. |
| `07_Machine_Learning/Evaluation/` | `07_Machine_Learning/Evaluation/` | COMPLETED locally; research and validation scripts preserved. |
| `07_Machine_Learning/Training/` | `07_Machine_Learning/Training/` | COMPLETED locally; release gates and approval records preserved. |
| `07_Machine_Learning/Inference/` | `07_Machine_Learning/Inference/` | COMPLETED locally; import namespace preserved. |
| `07_Machine_Learning/Evaluation/monitoring/` | `07_Machine_Learning/Evaluation/monitoring/` | COMPLETED locally; ML monitoring remains distinct from platform monitoring. |
| `07_Machine_Learning/requirements.txt` and `07_Machine_Learning/README.md` | `07_Machine_Learning/` | COMPLETED locally. |
| AQI calculations and aggregation scripts | `08_Analytics/` | Move reusable logic, not every one-off audit script; preserve script entry points until callers migrate. |
| `streamlit/` | `09_Consumption/Streamlit/` | COMPLETED: Compose bind mounts, Dockerfile COPY sources, CI formatting path, active docs, ML consumer contract and regression-test path updated. |
| `control_api/` | `09_Consumption/APIs/control_api/` | COMPLETED: Docker Compose build context, developer bind mount, source-control configuration script, API tests and root navigation updated. |
| `monitoring/notifications/` | `10_Notifications/notifications/` | COMPLETED: notification workers separated; Docker image preserves the `monitoring.notifications` runtime namespace. |
| Remaining `monitoring/` | `11_Monitoring_Quality/monitoring/` | COMPLETED: Compose/Docker/CI/test imports and current architecture paths updated. |
| `infra/azure/` | `12_Infrastructure_DevOps/Azure/` | COMPLETED: Bicep module-relative references preserved; CI, root docs, approved architecture and layer navigation updated. |
| `infra/databricks/` | `12_Infrastructure_DevOps/Databricks/` | COMPLETED: local JSON/job maintenance script paths and active docs updated; Workspace notebook paths and job IDs deliberately unchanged. |
| `infra/docker/` | `12_Infrastructure_DevOps/Docker/` | COMPLETED: all Compose dockerfile paths, test contracts and active documentation updated; root Compose entry points intentionally remain at root. |
| `.github/workflows/` | `12_Infrastructure_DevOps/CI_CD/` | GitHub Actions requires workflows under root `.github/workflows`; retain this mandatory GitHub path and document it in the CI/CD layer. |
| `postgres/` | `12_Infrastructure_DevOps/PostgreSQL/` | COMPLETED: OLTP schema/bootstrap/migrations, Compose mounts, Docker dependencies, scripts, tests and active docs updated. PostgreSQL OLAP remains retired; DWH stays Databricks Delta. |
| `testing/` and `postgres/tests/` | root `tests/` and `tests/postgres/` | COMPLETED: suites moved; pytest, Compose overlays, developer mounts, maintenance scripts and active navigation paths updated. Historical dated evidence keeps its original paths as historical records. |

## Non-negotiable compatibility constraints

1. GitHub Actions workflow definitions must remain under `.github/workflows/`; the requested `12_Infrastructure_DevOps/CI_CD/` is their documentation/configuration home, not a replacement for GitHub's required path.
2. Do not move or rename active Bronze/Silver checkpoints until checkpoint schema and state compatibility are proven.
3. Reconcile local Spark code against Databricks Workspace code before any cloud upload or job-path change.
4. Preserve Azure resource identifiers, Event Hubs consumer groups, table names, Delta locations, DWH contracts, and Airflow DAG IDs unless a separately reviewed migration changes them.
5. Never commit `.env`, credentials, certificates, tokens, local databases, model binaries, or generated runtime datasets by default.
6. Keep OLTP PostgreSQL separate from the analytical warehouse. The folder name `DWH` must not imply that operational tables are warehouse facts/dimensions.
7. Avoid a permanent duplicate source tree. Temporary compatibility shims must have an owner, tests, and a removal condition. The ingestion shim is owned by the v2 migration; remove it only after all application imports, Airflow DAGs, maintenance scripts, test imports, and container runtime paths have been migrated to the new package namespace.

## Migration sequence

1. Establish the clean v2 baseline and inventory every path dependency.
2. Migrate one subsystem at a time, with path rewrites and compatibility tests in the same commit.
3. Validate Python imports, unit tests, lint, Docker builds, Compose config, service health, and application HTTP endpoints after each subsystem.
4. Validate Azure/Databricks integrations separately; local tests do not prove cloud execution.
5. Run a full source-to-dashboard end-to-end acceptance test and recovery/rollback drill.
6. Only after sign-off, publish the v2 repository as canonical and archive the legacy repository. Do not delete the legacy repository as part of the migration.

## Current status

- [x] New local v2 staging directory created.
- [x] Snapshot copied from the complete non-ignored working tree, including uncommitted work.
- [x] Original working tree left untouched.
- [x] Local secrets, virtual environments, caches, and ignored runtime artifacts excluded.
- [x] Clean-checkout test corrected to skip the optional research-artifact integration check when its ignored local artifacts are not provisioned.
- [x] Test subsystem migrated: all executable test suites consolidated from `testing/` and `postgres/tests/` into `tests/` and `tests/postgres/`; active configuration and references updated.
- [x] Control API migrated from `control_api/` to `09_Consumption/APIs/control_api/`; Compose build context, developer mount, maintenance script and regression tests updated.
- [x] Streamlit applications migrated from `streamlit/` to `09_Consumption/Streamlit/`; Dockerfile COPY paths, Compose bind mounts, CI, tests and active navigation updated.
- [x] Azure Bicep, Docker, Databricks job definitions, Airflow orchestration, PostgreSQL OLTP infrastructure, and monitoring/notifications physically migrated into their approved layers.
- [x] Ingestion package physically moved to `02_Data_Ingestion/Collectors/ingestion/`; runtime package imports preserved by a temporary compatibility shim.
- [x] Spark Bronze, Silver, DWH, shared helpers and Spark jobs physically moved into their approved layers; legacy `spark.*` imports preserved by a tested namespace shim.
- [ ] Machine Learning package migration and dependency/path rewrites.
- [ ] Remaining runtime subsystem migrations and path rewrites.
- [ ] Full local Docker and application validation on the migrated layout.
- [ ] Azure/Databricks validation on the migrated layout.
- [ ] End-to-end acceptance and production approval.
- [ ] Legacy repository archival.


## Source adapters and transport relocation (2026-12-11)
- ingestion/openaq/client.py -> 02_Data_Ingestion/Source_Adapters/openaq/client.py
- ingestion/open_meteo_air_quality/client.py -> 02_Data_Ingestion/Source_Adapters/open_meteo_air_quality/client.py
- ingestion/open_meteo_weather/client.py -> 02_Data_Ingestion/Source_Adapters/open_meteo_weather/client.py
- ingestion/sources catalog and runtime registry -> 01_Data_Sources/Registry/
- ingestion/producers/kafka_producer.py -> 03_Data_Transport/Kafka/producer.py
- ingestion/consumers/kafka_consumer.py -> 03_Data_Transport/Kafka/consumer.py
- ingestion/config/kafka_security.py -> 03_Data_Transport/Security/kafka_security.py
- Legacy ingestion.* module imports remain available through module aliases.


## Gold and analytics product relocation (2026-12-11)
- scripts/publish_governorate_aqi_gold.py -> 04_Big_Data_Processing/Gold/AQI/publish_governorate_aqi_gold.py.
- scripts/publish_governorate_monthly_gold.py -> 04_Big_Data_Processing/Gold/Monthly/publish_governorate_monthly_gold.py.
- scripts/export_governorate_aqi_snapshot.py -> 08_Analytics/AQI_Analytics/export_governorate_aqi_snapshot.py.
- scripts/export_governorate_ranking_snapshot.py -> 08_Analytics/Aggregations/export_governorate_ranking_snapshot.py.
- scripts/export_cams_eac4_gold_snapshot.py -> 08_Analytics/Aggregations/export_cams_eac4_gold_snapshot.py.
- scripts/run_cams_analytics.py -> 08_Analytics/Aggregations/run_cams_analytics.py; the old CLI path remains a forwarding launcher.
- Local source moves do not alter Databricks Workspace paths, Job IDs, payloads, schemas, Delta locations or checkpoints.
