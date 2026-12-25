# EAQI Project Map and Runtime Boundaries

Last reviewed: **2026-12-25**
Primary timezone: Africa/Cairo

This is the navigation map for the repository. It separates the deployed analytics path, local development stack, research-only ML work, and the blocked five-day operational forecast.

## 1. System at a glance

~~~text
External providers
  ├── Open-Meteo Air Quality / Weather
  ├── CAMS Global Forecast / CAMS EAC4
  ├── OpenAQ station observations
  └── CAPMAS governorate geometry and metadata
          |
          v
Python ingestion (Airflow tasks / local development)
          |
          v
Azure Event Hubs (Kafka protocol)
          |
          v
Azure Databricks jobs (PySpark, AvailableNow)
          |
          v
ADLS Gen2 / Delta Lake
  Bronze -> Silver -> Gold
                    |
                    +--> Monthly PM2.5 analytics snapshot
                    |
                    +--> Hourly governorate AQI snapshot
                    |
                    +--> [Future, gated] ML Forecast Gold
                                  |
                                  v
                              Streamlit
~~~

Airflow coordinates source publishing, Databricks job submission/observation, and validated snapshot handoff. Spark and Delta transformations run in Databricks for the cloud analytics path. Local Kafka/Spark services are development and diagnostic infrastructure; they are not interchangeable with cloud Event Hubs, Databricks jobs, or ADLS checkpoints.

PostgreSQL is reserved for operational OLTP and Airflow metadata. It is not the analytical warehouse. A fresh authenticated Databricks Workspace API read and the 11 December Azure ARM response both confirm that Unity Catalog is enabled and attached to the live workspace (`isUcEnabled=true`, default catalog `eaqi_databricks_workspace`). The earlier ARM `false` observation was stale and is superseded.

## 1.1 Source roles and evidence boundaries

The three implemented external API adapters are not three equivalent ground-observation feeds:

- **OpenAQ API v3:** per-sensor station measurements. The normal collector calls /measurements; only the separate /hours method requests hourly means. This optional adapter is skipped when OPENAQ_API_KEY is empty. Its last qualified Egypt sensor inventory is dated 10 December 2026 and had zero sensors approved as ground-truth labels.
- **Open-Meteo Air Quality (domains=cams_global):** CAMS Global model output. EAQI requests 15 variables, including seven U.S.-AQI fields. us_aqi is not an Egyptian regulatory AQI. A forecast_days=7 request does not guarantee seven complete CAMS Global days; the documented product length is five days.
- **Open-Meteo Weather:** hourly gridded model forecasts with default Best Match selection; no explicit models parameter is sent. It is not station-observed weather.
- **Direct CAMS Global Forecast, CAMS EAC4, NOAA GFS:** separate archive/research routes. CAMS EAC4 is retrospective reanalysis, not a forecast vintage. Open-Meteo CAMS Global and the direct CAMS Global route share a model-family independence group.
- **CAPMAS:** 27-governorate spatial reference data, not a pollution observation source.
- **CHMESR / EEAA:** partner station data intake is registered but actual measurement deliveries remain pending.

The 25 December 2026 live Open-Meteo check returned all 27 locations for both APIs. Weather had 163 complete future hourly rows across all six fields at each point. Air Quality returned all 15 requested variable names but only 104 common complete future rows across all 15 fields per point; the 7-day request is therefore not a complete 7-day AQ forecast in that observed run. CAMS latest metadata reported data_end_time=2026-12-29T13:00:00Z, but was not bound to the exact response. The 3600-second metadata value describes the hourly API output/interpolation and does not invalidate the 3-hourly native CAMS Global product specification. See [live source probe](reports/EAQI_LIVE_SOURCE_PROBE_2026-12-25.json).

The 27 governorates describe EAQI's reporting scope, not complete coverage for every provider. The 26/27 result is specific to the qualified 0.4° direct CAMS Global grid pilot; it does not exclude Damietta from the platform or from other providers. Current source eligibility, response-vintage limitations and attribution rules are in the [source correction audit](reports/EAQI_SOURCE_CATALOG_CORRECTION_2026-12-25.md).

## 2. Main repository areas

The numbered root folders (01_Data_Sources/ through 12_Infrastructure_DevOps/) are the canonical capability-based navigation layer. They now own the governed source registry, provider API adapters, collection package, Kafka transport/security clients, Spark processing, Airflow DAGs, ML packages, Streamlit applications, Control API, notifications, monitoring and infrastructure definitions. Small compatibility namespaces preserve established imports where needed. The tests/ folder contains the executable pytest suites. See the [repository reorganization record](architecture/REPOSITORY_REORGANIZATION_2026-12-11.md) and [migration path map](architecture/V2_MIGRATION_PATH_MAP.md) for exact ownership and compatibility boundaries.

| Path | Responsibility | Keep in mind |
|---|---|---|
| 05_Orchestration/Airflow/dags/ | EAQI orchestration and cross-layer health control plane | Coordinates ingestion, cloud Databricks workflows, validated snapshots and gated ML; does not execute Spark/Delta itself |
| 12_Infrastructure_DevOps/PostgreSQL/ | Operational OLTP schema, bootstrap and migrations only | Databricks Delta Lake remains the analytical DWH |
| 10_Notifications/notifications/ | Telegram notification worker and Docker telemetry collector | Container module namespace is assembled as monitoring.notifications.* |
| 11_Monitoring_Quality/monitoring/ | Operational health, anomaly rules and OLTP read models | Separate from ML model monitoring under 07_Machine_Learning/Evaluation/monitoring/ |
| 12_Infrastructure_DevOps/Docker/ | Dockerfiles and build-time patches | Root Compose files retain their required entry-point location |
| 01_Data_Sources/Registry/ | Governed source catalog and runtime source registry | Catalog membership does not imply runtime or training eligibility |
| 02_Data_Ingestion/Source_Adapters/ | OpenAQ and Open-Meteo API clients | Preserve request/response metadata and provider lineage |
| 02_Data_Ingestion/Collectors/ingestion/ | Collectors, normalization, lineage, backfills and publishing orchestration | Source-specific contracts and response-vintage metadata matter |
| 03_Data_Transport/Kafka/ | Runtime Kafka producer and consumer clients | Topic names, record keys and consumer groups are compatibility contracts |
| 03_Data_Transport/Security/ | Kafka SASL/TLS and Azure Event Hubs authentication helpers | Secrets stay outside source control |
| 04_Big_Data_Processing/Bronze/ and Silver/ | PySpark Bronze ingestion and Silver validation/curation | Preserve batch lineage, source schemas and checkpoint compatibility |
| 04_Big_Data_Processing/Gold/AQI/ and Gold/Monthly/ | Independent hourly AQI and monthly PM2.5 Delta Gold publishers | Keep AQI monitoring separate from monthly concentration analytics; preserve both product contracts |
| 08_Analytics/AQI_Analytics/ | Validated AQI Gold consumer snapshot exporter | Freshness and publication manifest gates must pass before export |
| 08_Analytics/Aggregations/ | Monthly ranking and CAMS EAC4 Gold snapshot exporters plus descriptive CAMS analytics | Snapshot export is not a model-training or production-forecast approval |
| 04_Big_Data_Processing/DWH/ and Shared_Components/ | DWH helpers and common Spark/lake path utilities | Preserve Unity Catalog contracts, Delta identifiers and checkpoints |
| 07_Machine_Learning/Datasets/contracts/ | Versioned forecast, source-vintage and supervised-data contracts | Contracts are versioned interfaces |
| 07_Machine_Learning/Evaluation/ | Source audits, PIT joins, research cohort builders and validation | Research artifacts are not automatically operationally eligible |
| 07_Machine_Learning/Training/ | Research trainers and task-scoped training gates | The legacy ml_train_pm25.json Databricks definition is deprecated |
| 07_Machine_Learning/Inference/ | Forecast product validation and gated snapshot publication | Published Forecast Gold requires separate approval |
| 07_Machine_Learning/Evaluation/monitoring/ | Drift, performance and retraining recommendation calculations | Monitoring code does not automatically retrain |
| 09_Consumption/Streamlit/ | Analytics, AQI, operations, research and forecast UI | Forecast UI consumes an approved snapshot; it does not run a research model |
| 12_Infrastructure_DevOps/Azure/ | Azure Bicep foundation | Deployment flags default to false; network topology is incomplete |
| 12_Infrastructure_DevOps/Databricks/jobs/ | Local Databricks Jobs API JSON definitions | Not proof every JSON file is currently deployed |
| scripts/ | Audits, builders, validators, research runners and maintenance tools | Read arguments and side effects before execution |
| data/ | Local snapshots, cached datasets, research panels and staging | Data snapshots/manifests are not disposable build output |
| docs/architecture/ | Durable architecture and data contracts | Prefer these over old ad-hoc notes |
| docs/reports/ | Dated evidence and experiment records | Older versions are retained as research lineage |
| archive/, backups/ | Historical iterations, backups, exported workspace state | Preserve; not a cleanup target |

More navigation: [scripts/README.md](../scripts/README.md), [07_Machine_Learning/README.md](../07_Machine_Learning/README.md), [12_Infrastructure_DevOps/Databricks/README.md](../12_Infrastructure_DevOps/Databricks/README.md), [12_Infrastructure_DevOps/PostgreSQL/README.md](../12_Infrastructure_DevOps/PostgreSQL/README.md), and [reports/README.md](reports/README.md).

## 3. Deployed Azure resource observations

Read-only ARM inspection on 2026-12-10 found the following in the active subscription. These are configuration observations, not a deployment or security certification.

| Resource | Observed state |
|---|---|
| Azure Databricks workspace | Premium SKU, uaenorth, ARM provisioning state Succeeded |
| ADLS Gen2 storage account | StorageV2, HNS enabled, Standard_LRS, TLS 1.2, blob public access disabled, public network access enabled |
| ADLS filesystems | bronze, silver, gold, checkpoints, research |
| Event Hubs namespace | Standard SKU, Active, TLS 1.2, public network access enabled |
| Event Hubs | air-quality, openaq-measurements, weather; each Active with 4 partitions and 1-day retention |
| Key Vault | Standard SKU, soft-delete and purge protection enabled; public network access enabled; RBAC authorization disabled (access-policy model) |
| Databricks Access Connector | Azure resource exists; workspace-level Unity Catalog credential binding was not revalidated |

### Live Databricks Workspace confirmation — 2026-12-11

A fresh authenticated Databricks Workspace API inspection on 11 December confirmed an attached metastore (`metastore_azure_uaenorth`) and default catalog `eaqi_databricks_workspace`. The catalog has two visible schemas (`default` and `information_schema`) and 16 tables in `default` (15 external Delta tables and one managed Delta table). The 10 December detailed audit also recorded one managed `cams_staging` volume, five external locations, and two storage credentials.

The 11 December Workspace API and Azure ARM reads both confirm that Unity Catalog is enabled and attached (`isUcEnabled=true`). This supersedes the earlier inconsistent ARM observation.

The authenticated identity is a workspace admin but not an account admin; the account-level `metastores list` operation is therefore denied while `metastores current` succeeds. The local `EAQI-READONLY` profile name does not enforce read-only permissions. The live inventory and permission boundary are documented in [the Databricks live audit](reports/EAQI_DATABRICKS_LIVE_AUDIT_2026-12-10.md).

### Network and cost observations

- Storage, Event Hubs and Key Vault reported publicNetworkAccess=Enabled; this is not the same as anonymous data access. Storage blob public access was disabled. Review firewall/private endpoint/private DNS policies before hardening, because workloads may depend on current connectivity.
- Databricks workspace ARM provisioning success does not prove every workspace service, identity, catalog attachment, quota, or job is ready.
- The regional quota required to explain the portal's reduced-default-compute warning remains unverified. The ARM resource inventory confirms workspace provisioning only; it does not establish the available compute quota or successful cluster/serverless startup.
- The local Bicep template differs from the inspected live resources: it declares four lake filesystems (live also has research), four Event Hubs with 3 partitions/7-day retention (live has three with 4 partitions/1-day retention), public networking disabled by default (live Storage/Event Hubs/Key Vault report enabled), and Premium as Event Hubs default (live uses Standard). These are recorded configuration drift, not an instruction to redeploy.
- The Bicep template compiles, but private endpoints, private DNS, identity bindings, and other production topology gaps remain documented in 12_Infrastructure_DevOps/Azure/README.md.

## 4. Databricks and Airflow dependency map

A read-only Databricks Workspace API audit on 10–11 December confirmed 21 live EAQI Jobs. The seven Jobs integrated with Airflow were resolved by exact ID/name; their latest listed runs were successful at the 11 December review. The Bronze and Silver incremental Jobs retain schedule definitions but both schedules are PAUSED. After the Airflow optional-ML import repair, the pre-existing 23:25 Cairo scheduled run completed all five tasks successfully at 23:44:30: source publishing, Bronze, Silver, AQI Gold and snapshot export. The refreshed AQI snapshot now passes 27-governorate validation with 48 common consecutive future hours (1,944 series rows); source age at the 23:45 health check was 22.1 minutes against a 180-minute threshold. The first 23:30 health run correctly flagged the old 46/48-hour snapshot; the 23:45 run then passed all nine checks after the scheduled refresh. No Databricks Job was manually triggered. See [the live audit](reports/EAQI_DATABRICKS_LIVE_AUDIT_2026-12-10.md), [the repair/horizon follow-up](reports/EAQI_AIRFLOW_INGESTION_REPAIR_AND_AQI_HORIZON_RECHECK_2026-12-10.md), and [the Airflow control-plane architecture](architecture/AIRFLOW_CONTROL_PLANE_2026-12-11.md).

### Current Airflow control-plane design

The Airflow control plane now has six active DAGs: `eaqi_databricks_data_pipeline` runs hourly at minute 25 and coordinates source publishing -> Bronze -> Silver -> AQI Gold -> snapshot export; `eaqi_local_ingestion` runs hourly against the local development Kafka broker only; `eaqi_platform_health` checks the platform every 15 minutes; and `eaqi_five_day_research_forecast` runs daily at 06:30 Africa/Cairo using a dedicated inference environment to validate and publish the research-only five-day dashboard snapshot. The legacy Windows scheduled task for that forecast is disabled. Monthly PM2.5 and CAMS EAC4 workflows remain manual-only. Candidate ML training is not exposed as an Airflow DAG. Research trainers remain available through explicit task-scoped entrypoints guarded by immutable manifest checks and the authoritative training release gate. Broker and Databricks health probes are read-only. The AQI export uses the same 27-governorate, fresh-source, 48-consecutive-hour validator as the health DAG. Docker Compose continues to own container lifecycle; Airflow orchestrates data workflows and monitors service health.

The exact task inventory, safety boundaries and validation contracts are documented in [the Airflow control-plane architecture](architecture/AIRFLOW_CONTROL_PLANE_2026-12-11.md).

Local orchestration code:
- 05_Orchestration/Airflow/dags/databricks_jobs.py: Jobs API client; uses DefaultAzureCredential.
- 05_Orchestration/Airflow/dags/databricks_retry.py: retry/idempotency support.
- 05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py: source publishing -> Bronze -> Silver -> AQI Gold -> snapshot export.
- 05_Orchestration/Airflow/dags/eaqi_monthly_pm25_analytics.py: monthly analytics workflow.
- 05_Orchestration/Airflow/dags/eaqi_cams_eac4_gold_refresh.py: EAC4 Gold refresh workflow.
- 05_Orchestration/Airflow/dags/eaqi_platform_health.py and platform_health_checks.py: read-only cross-layer checks and product-contract validation.
- 05_Orchestration/Airflow/dags/eaqi_local_ingestion.py: hourly local development-broker ingestion.
- 05_Orchestration/Airflow/dags/eaqi_five_day_research_forecast.py: daily research-only forecast inference and dashboard publication.
- 05_Orchestration/Airflow/dags/ml_training_preconditions.py: shared, fail-closed policy preflight used by platform health checks; candidate training is not an active Airflow DAG.

**Do not rename or move Workspace notebooks or Spark modules as a filesystem-only cleanup.** Any path change must update all Databricks task references and Airflow dependencies together. Preserve run history, Unity Catalog objects, external locations, storage credentials, volumes, secrets, staged CAMS files, and checkpoints.

The local JSON definitions in 12_Infrastructure_DevOps/Databricks/jobs/ are maintained configuration artifacts. They are not guaranteed to be a complete or current mirror of the live Jobs inventory. ml_train_pm25.json is marked deprecated/forbidden and must not be deployed.

## 5. ML status — five-day PM forecast

The product contract is a rolling five-local-day window starting tomorrow in Africa/Cairo, for 27 governorates, three periods per day and PM2.5/PM10:

- Morning: 06:00–12:00
- Midday: 12:00–18:00
- Evening/Night: 18:00–06:00 next local date

A fully complete date needs 162 values (27 × 3 × 2); a fully complete batch needs 810 values. Incomplete dates are hidden/quarantined rather than filled.

Local implementation now includes:
- 07_Machine_Learning/Datasets/contracts/governorate_3period_5day_forecast_v2.yaml
- 07_Machine_Learning/Inference/forecast_product.py
- 07_Machine_Learning/Inference/publish_forecast_snapshot.py
- 07_Machine_Learning/Evaluation/monitoring/forecast_monitoring.py
- 09_Consumption/Streamlit/forecast_dashboard.py
- 09_Consumption/Streamlit/pages/05_AI_Air_Quality_Forecast.py

The published dashboard accepts only a validated, separately approved Forecast Gold snapshot. No operational Forecast Gold snapshot was available in the 12 December review. The separate daily Airflow research DAG publishes only the explicitly labelled research forecast snapshot; it does not approve or publish Forecast Gold.

### Why the model remains blocked for operations

- The NOAA GFS -> CAMS EAC4 emulator targets modeled reanalysis, not independent station observations.
- The five-day held-out slice did not beat the seasonal-governorate baseline on both MAE and RMSE for either pollutant.
- Archived CAMS Global local panels covered 24/48-hour leads, 26/27 governorates, and lacked verified provider-availability/run-vintage rows.
- Existing Open-Meteo coverage evidence did not demonstrate complete PM2.5 and PM10 periods for all 27 governorates over five days.
- OpenAQ currently has zero stations passing the strict independent-label gate in the latest project audit. CHMESR/EEAA are not a prerequisite for continuing engineering, but their absence does not make other modeled data equivalent to station truth.

Canonical evidence:
- [EAQI_FIVE_DAY_ML_IMPLEMENTATION_PROGRESS_2026-12-10.md](reports/EAQI_FIVE_DAY_ML_IMPLEMENTATION_PROGRESS_2026-12-10.md)
- [EAQI_FIVE_DAY_LOCAL_SOURCE_READINESS_2026-12-10.md](reports/EAQI_FIVE_DAY_LOCAL_SOURCE_READINESS_2026-12-10.md)
- [NOAA_GFS_EAC4_EMULATION_FIVE_DAY_HOLDOUT_2026-12-10.md](reports/NOAA_GFS_EAC4_EMULATION_FIVE_DAY_HOLDOUT_2026-12-10.md)
- [ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V9_2026-12-10.md](reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V9_2026-12-10.md)
- [OPENAQ_STATION_LABEL_GATE_V2_2026-12-10.md](reports/OPENAQ_STATION_LABEL_GATE_V2_2026-12-10.md)

## 6. Repository hygiene rules

1. Do not move active Airflow DAGs, Databricks workspace paths, job JSONs, Spark modules, contracts, or source clients without updating references and tests.
2. Keep data snapshots, training cohorts, model artifacts, checksums, manifests, backup exports, Git stashes, and worktrees.
3. Do not commit .env files, .databrickscfg, tokens, connection strings, or secret values.
4. Remove only reproducible local caches and disposable experiment logs after backup.
5. Use README.md for the entry point, this document for architecture navigation, and dated reports for evidence.
6. No Git staging/commit/push, cloud deployment, Databricks job execution, compute startup, or ingestion run is part of repository housekeeping.
