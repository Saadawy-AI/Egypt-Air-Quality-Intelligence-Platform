# EAQI v2 Repository Architecture and Migration Map

## Objective

This document records the canonical ownership of application code and runtime contracts in the independent Egypt-Air-Quality-Intelligence-Platform-v2 repository. The migration moves source code and documentation into the approved 12-layer architecture while preserving external contracts and leaving runtime state in place.

## Snapshot provenance

The v2 repository began as an independent snapshot of the non-ignored working tree from audit/streamlit-platform-hardening-2026-12-11. Local Git history is independent of the original repository. Local environment files, credentials, ignored datasets, model binaries, caches and runtime data were excluded. The original repository and its restored main branch were not changed.

## Canonical ownership map

| Layer | Canonical location | Responsibilities |
|---|---|---|
| 01 Data Sources | 01_Data_Sources/Registry/ and provider folders | Governed source catalog, source IDs, provider documentation and source contracts. |
| 02 Data Ingestion | 02_Data_Ingestion/Collectors/ingestion/ and 02_Data_Ingestion/Source_Adapters/ | Collection pipelines, backfills, normalization, lineage, provider HTTP clients and ingestion-side publishers. |
| 03 Data Transport | 03_Data_Transport/Kafka/, 03_Data_Transport/Azure_Event_Hubs/, 03_Data_Transport/Security/ | Kafka producer/consumer, transport documentation and shared authentication/security helpers. |
| 04 Big Data Processing | 04_Big_Data_Processing/{Bronze,Silver,Gold,DWH,Shared_Components}/ | Spark Bronze/Silver pipelines, DWH helpers, Gold publication and common Spark/lake utilities. |
| 05 Orchestration | 05_Orchestration/Airflow/ | Airflow DAGs, configuration and orchestration dependency manifests. |
| 06 Lakehouse Storage | 06_Lakehouse_Storage/ | Layer navigation, source intake templates, schemas and data contracts; runtime data and checkpoint locations are separate. |
| 07 Machine Learning | 07_Machine_Learning/{Datasets,Feature_Engineering,Training,Evaluation,Inference}/ | Dataset qualification, feature construction, model training/evaluation, inference contracts and release gates. |
| 08 Analytics | 08_Analytics/{AQI_Analytics,Aggregations,Reports}/ | AQI snapshot export, rankings, CAMS EAC4 analytics and downstream analytical reports. |
| 09 Consumption | 09_Consumption/{Streamlit,APIs,Dashboards}/ | Streamlit consumer dashboards and internal platform control API. |
| 10 Notifications | 10_Notifications/notifications/ | Notification delivery and notification worker. |
| 11 Monitoring & Quality | 11_Monitoring_Quality/ | Platform health, monitoring, logging, data-quality rules and validation. |
| 12 Infrastructure & DevOps | 12_Infrastructure_DevOps/{Azure,Databricks,Docker,CI_CD,Deployment,PostgreSQL}/ | IaC, Databricks job configuration, Docker runtime definitions, CI/CD documentation and operational PostgreSQL infrastructure. |

The only intentional root-level project entry points are .github/workflows/, root docker-compose*.yml files, pytest.ini, Ruff configuration, scripts/, tests/, docs/ and README.md. Historical material is under docs/archive/; tracked lakehouse placeholders live under 06_Lakehouse_Storage/.

## Important physical moves completed

| Previous ownership/path | Canonical path | Compatibility and constraints |
|---|---|---|
| Ingestion package | 02_Data_Ingestion/Collectors/ingestion/ | The package is physically in the Collectors layer; test/runtime PYTHONPATH includes its parent. |
| Source catalog and registry modules | 01_Data_Sources/Registry/ | ingestion.sources resolves the new registry path. |
| OpenAQ/Open-Meteo provider clients | 02_Data_Ingestion/Source_Adapters/ | Legacy adapter imports remain compatible. |
| Kafka producer/consumer clients | 03_Data_Transport/Kafka/ | Existing topics, keys, schemas and consumer-group behavior retained. |
| Common Kafka/Event Hubs security helper | 03_Data_Transport/Security/ | Authentication behavior retained. |
| Bronze/Silver/DWH and shared Spark modules | 04_Big_Data_Processing/ | spark.* namespace routes callers to the canonical packages. |
| Airflow DAGs and requirements | 05_Orchestration/Airflow/ | DAG IDs/task IDs and container runtime destinations retained. |
| Official station intake templates and raw placeholder | 06_Lakehouse_Storage/ | No generated or ignored runtime datasets/checkpoints moved. |
| ML packages and contracts | 07_Machine_Learning/ | Legacy ml.* paths retained. Feature modules live in Feature_Engineering/; former ml.evaluation.* imports alias the canonical implementations. |
| Gold publishers | 04_Big_Data_Processing/Gold/ | Hourly AQI and monthly PM2.5 products remain separate. |
| Snapshot exporters and analytics | 08_Analytics/ | scripts/run_cams_analytics.py remains a compatibility launcher. |
| Streamlit dashboard | 09_Consumption/Streamlit/ | Pages, UI, product snapshots and app behavior retained. |
| Platform control API | 09_Consumption/APIs/control_api/ | API auth and allowlisted service-control contracts retained. |
| Notification code | 10_Notifications/notifications/ | Monitoring image assembles its expected runtime import path without duplicating the source package. |
| Monitoring package | 11_Monitoring_Quality/monitoring/ | Runtime repository and operational monitoring contracts retained. |
| Azure Bicep, Databricks Jobs, Dockerfiles, PostgreSQL OLTP | 12_Infrastructure_DevOps/ | Relative module references and Compose build contexts reviewed. OLTP remains operational-only, separate from DWH. |

## Compatibility namespaces

- ingestion.* resolves to 02_Data_Ingestion/Collectors/ingestion/.
- spark.* resolves to Bronze, Silver, DWH and shared modules under 04_Big_Data_Processing/.
- ml.* resolves to the packages under 07_Machine_Learning/.
- ml.feature_engineering.* is the canonical import surface for feature-engineering code. Former ml.evaluation.multisource_asof_join and ml.evaluation.build_eac4_research_feature_candidate imports are thin aliases.
- scripts/run_cams_analytics.py forwards to 08_Analytics/Aggregations/run_cams_analytics.py.

Small import namespaces for ml, spark, eaqi_source_adapters and eaqi_transport are physically housed inside their owning architecture layers, not at repository root. pytest.ini and container PYTHONPATH settings expose those packages. The root ingestion package was removed because the canonical package is already directly under Collectors.

## Runtime paths and storage boundaries

06_Lakehouse_Storage/ documents the lakehouse architecture and owns tracked data contracts/templates. Active Spark path resolution remains in 04_Big_Data_Processing/Shared_Components/spark/lake_paths.py because Bronze, Silver, containers and Databricks jobs import it. The helper resolves local layer paths or explicit Azure layer URIs and keeps checkpoints on a dedicated checkpoint URI.

Generated datasets, snapshots, Delta files, checkpoints, local logs and research/model artifacts remain in their existing ignored runtime paths. Their absence from a clean clone is expected. They must not be moved as a side effect of repository reorganization.

## External contracts deliberately preserved

- Source IDs, source registry semantics, provider adapter behavior and provenance contracts.
- Kafka topic names, message schemas, keys, consumer groups, SASL/TLS and Event Hubs authentication behavior.
- Bronze/Silver deduplication keys, record/fingerprint identity, watermarking and checkpoint paths.
- Delta table locations, Unity Catalog identifiers, Gold product grains, schemas and publication manifests.
- DWH/OLTP separation: PostgreSQL stores operational records and metadata; analytical warehouse products remain in Databricks/Delta.
- Streamlit snapshot names, contracts, consumer paths and page entry points.
- Databricks Workspace notebook paths, live Job IDs, job schedules, cloud storage locations and deployed workspace copies.

A local source-file move does not update a Databricks Workspace notebook or live Job. Cloud sync/deployment is a separately reviewed operation.

## Validation performed on the current local v2 worktree

- Full Windows pytest suite: 704 passed, 16 skipped, 1 non-blocking warning.
- Isolated Linux Spark-worker integration: 22 passed, 5 skipped.
- Ruff lint and full formatting checks passed; Python compileall passed.
- Tracked JSON/YAML syntax and active Markdown relative links passed.
- All 12 architecture layers exist; no tracked secret-like paths were found; .env is Git-ignored.
- Main, developer and Spark-test Compose configurations validate.
- Airflow, Notification Worker, Spark, Streamlit and Streamlit Operations Docker images build successfully.
- Streamlit and Control API local smoke tests passed.

See MIGRATION_STATUS.md for the validation scope, expected skips, non-blocking warning and remaining operational gates.

## Explicit non-goals of this migration

No Azure or Databricks deployment, workspace synchronization, job run, resource mutation, storage move, PostgreSQL migration, production-volume operation, model training, model approval or forecast release was performed. The repository migration does not resolve regional Databricks quota/default-compute-size warnings or production security/networking gaps.
