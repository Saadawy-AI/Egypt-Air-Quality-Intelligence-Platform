# EAQI v2 Repository Migration Status

**Status date:** 11 December 2026
**Repository:** Egypt-Air-Quality-Intelligence-Platform-v2
**Local branch:** main

## Executive status

The independent v2 repository has been migrated into the approved 12-layer architecture. Tracked application code, configuration, tests, architecture documentation and deployment definitions have been reconciled with the new paths. Legacy Python import surfaces are retained where they are dependencies of callers and runtime images.

The local codebase has passed the current Windows unit suite, an isolated Linux Spark-worker integration suite, static validation, application smoke tests and representative Docker image builds. This is a validated local repository state; it is not a claim that a new cloud deployment or a complete source-to-dashboard production rehearsal has been performed.

## Snapshot provenance and separation

- Initial snapshot source: Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform, branch audit/streamlit-platform-hardening-2026-12-11, source HEAD 2e65114a2fb74d07dd85194d09472cdbe2395940.
- The snapshot was created as an independent Git repository with baseline commit b4630b96dad545775fb92baa1420b876373185b7.
- Tracked files and non-ignored working-tree additions/modifications were retained. .git, secrets, local environment files (except .env.example), credentials, certificates, virtual environments, caches, ignored datasets, model binaries, checkpoints and runtime logs were excluded.
- The original repository and its restored main branch were not changed by the v2 work.

## Completed architecture migrations

| Layer | Current ownership | Migration notes |
|---|---|---|
| 01_Data_Sources/ | Provider documentation and governed source registry/catalog | Registry modules and catalog moved to Registry/; source IDs and contracts retained. |
| 02_Data_Ingestion/ | Collectors, reusable ingestion package and provider adapters | ingestion/ moved under Collectors/; OpenAQ and Open-Meteo clients moved to Source_Adapters/. |
| 03_Data_Transport/ | Kafka clients, Event Hubs transport documentation and shared security | Kafka producer/consumer moved to Kafka/; shared SASL/TLS/Event Hubs auth helper moved to Security/. |
| 04_Big_Data_Processing/ | Bronze, Silver, DWH, Gold and shared Spark components | PySpark packages and utilities moved to their respective processing layers. |
| 05_Orchestration/ | Airflow DAGs and orchestration dependencies | DAG IDs, task IDs, Job IDs and container destination paths retained. |
| 06_Lakehouse_Storage/ | Lakehouse navigation, data contracts, intake templates and tracked placeholders | Official-station templates and raw placeholder moved. Ignored runtime storage and checkpoint directories were intentionally not moved. |
| 07_Machine_Learning/ | Dataset contracts, feature engineering, training, evaluation and inference | ML package reorganized; feature-engineering modules now physically reside in Feature_Engineering/. |
| 08_Analytics/ | AQI analytics, aggregations and consumer snapshot exporters | Analytics exporters and reporting tools moved out of the generic scripts folder. |
| 09_Consumption/ | Streamlit dashboards and the platform control API | Both applications moved with their package structure and Docker sources updated. |
| 10_Notifications/ | Notification worker and notification delivery package | Kept separate from platform monitoring. |
| 11_Monitoring_Quality/ | Monitoring, health, logging, data-quality and validation capabilities | Monitoring package moved here; notification package split into Layer 10. |
| 12_Infrastructure_DevOps/ | Azure Bicep, Databricks job definitions, Dockerfiles, CI/CD documentation and PostgreSQL OLTP | PostgreSQL OLTP remains operational-only and separate from analytical DWH. |

Repository-root entry points intentionally remain in place: .github/workflows/, Compose files, pytest.ini, ruff.toml, scripts/, tests/, docs/ and README.md.

## Compatibility and runtime contracts retained

- ingestion.* resolves directly to the package physically stored in 02_Data_Ingestion/Collectors/ingestion/; pytest and containers expose the Collectors parent through PYTHONPATH.
- spark.* is exposed by the namespace initializer physically stored in 04_Big_Data_Processing/Shared_Components/spark/.
- ml.* is exposed by the namespace package stored inside 07_Machine_Learning/ml/, while implementation modules remain in the layer's Datasets, Feature_Engineering, Training, Evaluation and Inference folders.
- Former ml.evaluation.* feature-engineering module paths remain thin aliases to the canonical modules in 07_Machine_Learning/Feature_Engineering/.
- scripts/run_cams_analytics.py remains a compatibility launcher to the canonical analytics implementation.
- Existing source IDs, Kafka topics, schemas, consumer groups, auth behavior, deduplication/identity contracts, checkpoint names, Delta locations, DWH product grains, Streamlit snapshot contracts and PostgreSQL OLTP/DWH separation remain unchanged.
- Databricks Workspace notebook paths and deployed Job identifiers were not changed by local filesystem moves. A local code move does not synchronize or rewrite Workspace content.

## Current validation results

| Validation | Result |
|---|---|
| Full local pytest suite | 704 passed, 16 skipped, 1 non-blocking warning |
| Linux Spark-worker integration suite | 22 passed, 5 skipped |
| Ruff lint | Passed: ruff check . |
| Ruff formatting | Passed: ruff format --check . — 812 files already formatted |
| Python compilation | Passed: compileall over the numbered code layers, compatibility namespaces, scripts and tests |
| JSON / YAML syntax | All tracked JSON and YAML files parsed successfully |
| Active Markdown links | 0 broken relative links in active documentation |
| Architecture paths | All 12 required architecture layers and root support directories present |
| Secret-path audit | No tracked secret-like files (excluding .env.example); root .env is Git-ignored |
| Git whitespace validation | Passed: git diff --check |
| Compose configuration | Main, developer and Spark-test Compose configurations passed |
| Docker image builds | Airflow, Notification Worker, Spark, Streamlit and Streamlit Operations images built successfully |
| Streamlit runtime smoke | App server health endpoint returned HTTP 200; no page execution traceback detected |
| Control API smoke | /health returned HTTP 200; unauthenticated /v1/sources returned HTTP 401 as expected |

The 16 full-suite skips are expected and explicitly gated: Spark tests are run in the isolated Linux Spark image; PostgreSQL registry integration requires a dedicated disposable database DSN; and selected research/DWH checks require git-ignored datasets, snapshots or model artifacts. The Spark integration suite separately skipped three retired legacy Gold tests and two PostgreSQL-backed Spark registry tests that require EAQI_SPARK_REGISTRY_TEST_DSN. The single Windows warning is Joblib's non-blocking fallback from physical-core detection to logical-core count.

The Spark test overlay is isolated under a dedicated Compose project name, mounts only test inputs/source registry read-only, has no network, uses a read-only root filesystem and a temporary filesystem for /tmp. The test container runs with --rm. Existing Compose containers and named volumes were not stopped, removed or modified.

Docker images were built but the full application stack was not started. The Streamlit and Control API smoke tests were separate temporary local processes and were stopped after verification.

## Intentionally excluded from this repository migration

- Runtime data under local data/, generated snapshots, checkpoints, model binaries, logs, and temporary research outputs.
- Local .env files and all credentials, tokens, private keys and connection strings.
- Live Databricks Workspace notebooks, job definitions, running jobs, schedules and cluster/compute state.
- Azure resources, ADLS paths, Event Hubs, Key Vault, PostgreSQL databases, persistent volumes and production data.
- Model qualification or operational-release changes. The CAMS EAC4 lagged feature candidate remains retrospective research only; its point-in-time availability is unverified and it is not approved for operational inference.

These exclusions are deliberate. They prevent a source-layout migration from silently changing storage identity, retention, checkpoint recovery, cloud resources or model-release policy.

## Remaining operational gates

1. Re-run the full suite and Docker checks in CI after publication, then review the actual GitHub Actions result.
2. Create/configure the GitHub-hosted v2 repository and publish the reviewed local main history. No v2 GitHub remote or hosted repository has been created by this local migration.
3. Provision local runtime dependencies and .env values from the user's own approved configuration; data and model artifacts excluded from Git need separate provisioning.
4. Validate credentials, Kafka/Event Hubs access, PostgreSQL migrations and Airflow startup in an approved local or test environment before starting the complete Compose stack.
5. Reconcile the regional Databricks compute/quota warning and validate Azure networking, identity, Key Vault governance and IaC drift before any cloud deployment.
6. Complete an approved source-to-dashboard rehearsal and sustained scheduled freshness checks.
7. Keep PM2.5/PM10 forecasting research-only until independent ground labels, point-in-time evidence, temporal holdout performance and explicit release approval satisfy the documented gates.

## Local Git state

All v2 architecture changes are committed on local branch main. The repository is intentionally independent from the legacy repository. The local v2 folder is:

D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform-v2

No GitHub remote is configured in this local repository, and no cloud deployment was performed.
