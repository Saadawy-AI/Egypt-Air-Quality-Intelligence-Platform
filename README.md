# Egypt Air Quality Intelligence (EAQI)

An end-to-end data engineering and analytics platform for collecting, processing, validating, and presenting air-quality and weather information across Egypt's 27 governorates. The platform combines Python ingestion, Azure Event Hubs, Azure Databricks, PySpark, Delta Lake, Apache Airflow, and Streamlit. A separate research workspace evaluates multi-source pollutant forecasting without presenting unvalidated research models as production forecasts.

> **Implementation snapshot — 11 December 2026**
> The hourly governorate AQI monitoring path is operational and has completed a scheduled end-to-end refresh. Monthly PM2.5 analytics and CAMS EAC4 products are independently published and validated. The five-day ML forecast remains research-only and release-gated.

---

## Contents

- [Platform capabilities](#platform-capabilities)
- [Architecture and data flow](#architecture-and-data-flow)
- [Products and release status](#products-and-release-status)
- [Technology stack](#technology-stack)
- [Repository structure](#repository-structure)
- [Cloud environment: Azure and Databricks](#cloud-environment-azure-and-databricks)
- [Local development](#local-development)
- [Data contracts and quality controls](#data-contracts-and-quality-controls)
- [Testing and validation](#testing-and-validation)
- [Security and operational guardrails](#security-and-operational-guardrails)
- [Documentation index](#documentation-index)
- [Current limitations and next engineering gates](#current-limitations-and-next-engineering-gates)

## Platform capabilities

- Ingests air-quality, weather, and station-observation data from Open-Meteo/CAMS Global, OpenAQ, and research sources including CAMS EAC4.
- Uses Azure Event Hubs' Kafka endpoint as the cloud event transport.
- Runs cloud Spark transformations as Databricks Jobs using PySpark and Delta Lake.
- Implements a medallion data layout: **Bronze → Silver → Gold**.
- Models monthly analytics and hourly AQI monitoring as separate Gold domains with distinct fact grains and quality contracts.
- Uses Apache Airflow as the orchestration and cross-layer health-control plane.
- Publishes validated, read-only consumer snapshots for Streamlit.
- Provides a separate PostgreSQL OLTP operations console for service telemetry, alert/notification lifecycle, delivery attempts, Airflow DAG visibility, database diagnostics, and audit history.
- Collects Docker service state through a restricted read-only socket proxy and records freshness-aware service history in OLTP.
- Maintains point-in-time source lineage, data qualification, reproducible research cohorts, temporal validation, and fail-closed ML release gates.
- Keeps PostgreSQL limited to operational OLTP and Airflow metadata; it is not the analytical warehouse.

## Architecture and data flow

### Cloud production/analytics path

```text
External data providers
  ├── Open-Meteo Air Quality / CAMS Global
  ├── Open-Meteo Weather
  ├── OpenAQ station measurements
  └── CAMS EAC4 reanalysis (qualified research / analytics workflows)
                |
                v
      Python ingestion services
      (normalization, validation,
       response-vintage and lineage)
                |
                v
      Azure Event Hubs (Kafka)
                |
                v
      Apache Airflow orchestration
      ├── source publishing
      ├── Databricks job sequencing
      ├── publication contract gates
      └── platform health checks
                |
                v
       Azure Databricks Serverless
           PySpark + Delta Lake
                |
                v
       ADLS Gen2 / Delta tables
         Bronze -> Silver -> Gold
                |
        +-------+--------------------+
        |                            |
        v                            v
  Monthly PM2.5 Gold            Hourly AQI Gold
  Star Schema / ranking        current + 48h view
        |                            |
        v                            v
  Validated JSON snapshot      Validated JSON snapshot
        |                            |
        +-------------+--------------+
                      |
                      v
               Streamlit dashboards
```

### Local development and control plane

The local Docker Compose environment provides development Kafka/Spark services, application services, Airflow, its dedicated metadata PostgreSQL database, operational OLTP PostgreSQL, the control API, and Streamlit. Local Kafka and Spark are for development, diagnostics, and tests; they are **not** the production Event Hubs/Databricks/ADLS path.

Airflow orchestrates the workflows; Docker Compose owns container lifecycle. The Streamlit analytics containers consume validated snapshots and do not query a PostgreSQL OLAP database.

### Layer responsibility

| Layer | Main technology | Responsibility | Runtime boundary |
|---|---|---|---|
| Source adapters | Python | Provider API access, normalization, source metadata, lineage | Local/Airflow |
| Event transport | Azure Event Hubs (Kafka protocol) | Durable cloud ingestion topics | Azure |
| Orchestration | Apache Airflow | Scheduling, retries, job sequencing, health and publication gates | Docker |
| Distributed processing | Azure Databricks Serverless / PySpark | Bronze, Silver, Gold transformations and validation | Azure |
| Analytical storage | ADLS Gen2 / Delta Lake | Durable lakehouse tables and checkpoints | Azure |
| Catalog/governance | Unity Catalog | Table discovery, metadata and governed access | Databricks workspace |
| Operational data | PostgreSQL | Application operations and Airflow metadata only | Docker/local |
| Consumer interface | Streamlit | Read-only validated analytics and monitoring | Docker/local |

## Products and release status

### 1. Governorate hourly AQI monitoring — operational

- Provider: Open-Meteo Air Quality API, CAMS Global domain.
- Geography: 27 Egyptian governorates.
- Measures: provider-supplied US AQI and PM2.5, PM10, NO2, CO, O3, and SO2 sub-indices.
- Gold fact grain: event instant × governorate × source × AQI standard.
- Consumer contract: common model timestamp and the first 48 consecutive future hourly instants available for all 27 governorates.
- Publication guard: 27 unique governorates, contiguous 48-hour coverage, and source retrieval age within the configured freshness limit (default 180 minutes).
- Dashboard: `09_Consumption/Streamlit/pages/01_AQI_Monitoring.py`.
- Snapshot: `06_Lakehouse_Storage/Analytics_Data/aqi_snapshot.json` (curated consumer artifact, versioned through Git LFS and refreshed by the validated export job).

**Latest verified recovery:** the already-scheduled Airflow run on 10 December completed source publishing, Bronze, Silver, AQI Gold, and snapshot export successfully. The refreshed snapshot contained 27 governorates and 1,944 series rows (27 × 48 × 1), with 48 common consecutive future hours. The subsequent scheduled health run passed all nine health checks. The 22.1-minute source age was the observed value at that validation time, not a permanent freshness guarantee. See [Airflow control-plane evidence](docs/architecture/AIRFLOW_CONTROL_PLANE_2026-12-10.md).

**Interpretation caveat:** these AQI values are atmospheric model output, not ground-station observations or regulatory-certified measurements. The platform preserves the provider-supplied AQI; it does not derive an arithmetic national AQI from pollutant concentrations.

### 2. Monthly governorate PM2.5 analytics — published analytics product

- Metric: PM2.5 concentration (µg/m³), based on CAMS Global model output.
- Fact grain: month × governorate × metric × source.
- Dimensions: date, governorate, metric, and data source.
- Coverage in the validated published snapshot: 27 governorates × 12 months = 324 fact rows and 27 ranking rows.
- Eligibility: all 12 months and at least 95% temporal and spatial coverage per month.
- Ranking: computed using a PySpark window; it is not stored as a fact attribute.
- Streamlit consumer: monthly analytics dashboard.

**Interpretation caveat:** CAMS Global is atmospheric model output, not a ground monitoring station network or regulatory-certified observation.

### 3. CAMS EAC4 analytics — independently validated workflow

CAMS EAC4 reanalysis supports separate hourly/daily/monthly analytics and research datasets. Its Gold refresh and monthly verification are independent of the hourly AQI product and monthly CAMS Global ranking product. The current health workflow validates the exported EAC4 snapshot and its independent monthly verification before treating it as healthy.

### 4. Seasonal CAMS EAC4 analytics — research / exploratory view

- Dashboard: `09_Consumption/Streamlit/pages/07_Seasonal_Analytics.py`.
- Shared analytics logic: `09_Consumption/Streamlit/seasonal_analytics.py`.
- Uses the versioned 2024–2025 CAMS EAC4 research extract and provenance manifest from `06_Lakehouse_Storage/Analytics_Data/`.
- Exposes governorate/season/period comparisons and seasonal profiles. The view is descriptive reanalysis analytics, not an operational forecast or station-observation product.

### 5. Five-day PM2.5/PM10 forecast — research only; not production

The repository contains research source qualification, point-in-time joins, feature engineering, temporal holdouts, candidate training, inference contracts, monitoring, and a gated Streamlit forecast interface.

The operational release is **blocked by policy** until all required evidence gates pass, including complete five-day coverage, independent validation labels, acceptable holdout performance, a reproducible approved dataset manifest, and explicit release approval. A research model, research snapshot, or UI page does not imply an operational forecast. ML training remains disabled by default and its Airflow DAG is paused/manual.

The current five-day research emulator is a separate 26-governorate experiment (Damietta excluded) with 104 archived weekly forecast origins and 81,120 cohort rows. Separate CatBoost models were trained for PM2.5 and PM10. Its held-out five-day smoke fixture contains 780 rows (26 × 5 × 3 periods × 2 pollutants) and is reproduced in CI from the real Git LFS artifacts.

The targets are CAMS EAC4 modeled reanalysis values, not station measurements. Historical NOAA GFS provider publication/availability timestamps are not verified; point-in-time and operational forecast eligibility remain false. The model is therefore suitable for reproducible research evaluation only. It must not be advertised as a live five-day forecast or deployed to Forecast Gold. The production forecast dashboard continues to require its independent release-approved snapshot.


## Technology stack

| Area | Technologies |
|---|---|
| Languages | Python, SQL, YAML, JSON, Bicep |
| Ingestion | Requests/HTTP clients, OpenAQ and Open-Meteo adapters, Kafka producer |
| Streaming / messaging | Azure Event Hubs (Kafka protocol), local Kafka for development |
| Processing | Azure Databricks Serverless, Apache Spark, PySpark |
| Lakehouse | ADLS Gen2, Delta Lake, Bronze/Silver/Gold |
| Governance | Unity Catalog |
| Orchestration | Apache Airflow |
| Application | Streamlit, Python HTTP control API |
| Operational persistence | PostgreSQL |
| Infrastructure | Docker Compose, Azure Bicep |
| Quality | Pytest, Ruff, schema/data-contract validation |

## Repository structure

The numbered folders below are the canonical architecture navigation layer. Each folder links to the implementation, runtime configuration, datasets or evidence currently responsible for that capability.

~~~text
.
├── .github/
│   └── workflows/
├── 01_Data_Sources/
├── 02_Data_Ingestion/
├── 03_Data_Transport/
├── 04_Big_Data_Processing/
├── 05_Orchestration/
├── 06_Lakehouse_Storage/
├── 07_Machine_Learning/
├── 08_Analytics/
├── 09_Consumption/
├── 10_Notifications/
├── 11_Monitoring_Quality/
├── 12_Infrastructure_DevOps/
├── docs/                    # Architecture, guides, operations and dated evidence
├── scripts/                 # Audits, builders, validators and maintenance tools
├── tests/                   # Executable unit, integration, acceptance and PostgreSQL tests
├── docker-compose*.yml      # Root Compose entry points
├── pytest.ini               # Test configuration
├── ruff.toml                # Lint/format configuration
├── requirements-*.txt      # Root dependency sets
└── README.md
~~~

### Runtime implementation paths

The numbered capability folders own the active implementation. Small Python import namespaces are located inside their corresponding layers (for example, the Spark namespace is under 04_Big_Data_Processing/Shared_Components and the ML namespace is under 07_Machine_Learning); no application compatibility package is kept at repository root.

| Runtime path | Role |
|---|---|
| 01_Data_Sources/Registry/ | Governed source catalog and implemented-source registry |
| 02_Data_Ingestion/Source_Adapters/ | OpenAQ and Open-Meteo provider API clients |
| 02_Data_Ingestion/Collectors/ingestion/ | Collection pipelines, backfills, normalization, lineage and provider publishers |
| 03_Data_Transport/Kafka/ | Runtime Kafka producer and consumer clients; topic/schema documentation |
| 03_Data_Transport/Security/ | Shared Kafka SASL/TLS and Event Hubs authentication helpers |
| 04_Big_Data_Processing/Bronze/ and Silver/ | PySpark Bronze ingestion and Silver validation/curation |
| 04_Big_Data_Processing/Gold/AQI/ and Gold/Monthly/ | Separate hourly AQI and monthly PM2.5 Delta Gold publishers |
| 04_Big_Data_Processing/DWH/ and Shared_Components/ | DWH helpers and common Spark/lake utilities |
| 06_Lakehouse_Storage/ | Tracked storage contracts and placeholders; generated data/checkpoints are runtime state |
| 07_Machine_Learning/ | ML contracts, research datasets, training, evaluation, inference and ignored local model outputs |
| 08_Analytics/ | AQI, monthly and CAMS analytics/exporters |
| 09_Consumption/Streamlit/ | Consumer dashboards and visualisation |
| 09_Consumption/APIs/control_api/ | Internal platform operations API |
| 10_Notifications/notifications/ | Notification delivery and platform telemetry workers |
| 11_Monitoring_Quality/monitoring/ | Platform health, quality and telemetry repository |
| 12_Infrastructure_DevOps/ | Azure, Databricks Jobs, Docker and PostgreSQL OLTP definitions |
| docs/archive/ | Retired code, historical configuration and research manifests; not active runtime code |
| Local data/ (Git-ignored) | Runtime snapshots, logs, staging inputs and reference data; not committed to the repository |
| tests/ | Executable unit, integration, acceptance, end-to-end, performance and PostgreSQL tests |

Docker Compose, CI, pytest, Python imports and Airflow discovery use the owning-layer paths. The numbered folders contain the maintained implementations. Broker names, payload schemas, consumer groups, source contracts, cloud checkpoint paths and runtime data locations were not changed by this repository-layout cleanup.

Historical research iterations, audit evidence, and retired workspace configuration are intentionally retained under docs/archive/ and docs/reports/. They preserve traceability and must not be treated as active production code.

## Cloud environment: Azure and Databricks

### Read-only live resource observations — 11 December 2026

The following state was inspected through the selected Azure subscription and authenticated Databricks Workspace API. These checks did not deploy, modify, or start cloud resources.

| Resource | Observed state |
|---|---|
| Azure Databricks workspace | `eaqi-databricks-workspace`, Premium, UAE North, ARM provisioning state `Succeeded` |
| Unity Catalog | ARM `isUcEnabled=true`; Workspace API confirms attached metastore and default catalog `eaqi_databricks_workspace` |
| Catalog | `eaqi_databricks_workspace`; schemas `default` and `information_schema` |
| Default schema | 16 tables observed: 15 external Delta tables and one managed Delta table |
| ADLS Gen2 | `egypthairqualitylake`, StorageV2, HNS enabled, Standard_LRS, TLS 1.2 |
| Event Hubs | `eaqi-eventhubs-uaenorth-01`, Standard, Active, Kafka enabled |
| Event Hub topics | `air-quality`, `openaq-measurements`, `weather` |
| Key Vault | Existing Standard vault; see the Azure audit for access model and network observations |

The storage, Event Hubs, and Key Vault resources reported public network access enabled at inspection time. Storage blob public access was disabled. Public network access being enabled is not the same as anonymous data access; it is nevertheless a network-hardening item. The local Bicep defaults and live resources have documented configuration drift. **Do not redeploy Bicep simply to make the live resources match the template.**

### Databricks Jobs and schedules

The live workspace contained 21 EAQI-related Jobs at inspection time. The seven Jobs referenced by the current Airflow health/control plane were resolved by ID and name. The Bronze and Silver incremental Jobs retain Databricks schedule definitions but their schedule pause status is **PAUSED**; the hourly Airflow DAG owns the current production orchestration path. The AQI Gold, AQI export, monthly Silver, monthly Gold, and monthly export Jobs are one-time/manual definitions.

The latest listed runs for the seven Airflow-integrated Jobs were successful during the read-only review. A Job definition check is not a promise that every future run will succeed; Airflow validates the actual product snapshot after publication.

| Workload | Live Job ID |
|---|---:|
| Bronze incremental | `958782656785206` |
| Silver incremental | `68058165618266` |
| AQI Gold publisher | `1002054200749385` |
| AQI snapshot export | `720727514352538` |
| CAMS EAC4-to-monthly Silver | `246058908267391` |
| Monthly PM2.5 Gold publisher | `823616020007830` |
| Monthly ranking snapshot export | `15471607376558` |

The local JSON files in `12_Infrastructure_DevOps/Databricks/jobs/` are maintained deployment/configuration artifacts, not a complete or guaranteed-current export of the workspace. Review notebook paths, task definitions, compute mode, and permissions before deploying any JSON.

### Azure Infrastructure as Code status

`12_Infrastructure_DevOps/Azure/` contains an initial Bicep foundation. Deployment switches default to `false`; it is not a complete production landing zone. Private endpoints/DNS, Databricks network injection, workload identity bindings, full Key Vault RBAC/rotation, Container Apps application deployment, and end-to-end disaster-recovery validation remain open architecture/security work.

The previous portal warning about reduced default Databricks compute size is **not resolved by the resource inventory**. A current regional quota/compute-startup investigation is still required. No compute, SQL Warehouse, or Databricks Job was started during this repository review.

See [Azure infrastructure notes](12_Infrastructure_DevOps/Azure/README.md), [Databricks job/workspace notes](12_Infrastructure_DevOps/Databricks/README.md), and the [project runtime map](docs/PROJECT_MAP.md).

## Local development

### Prerequisites

- Git
- Git LFS (`git lfs install`)
- Docker Desktop with Docker Compose v2
- Python 3.11+ (the project has also been exercised with Python 3.13 in the current workstation)
- A local `.env` created from `.env.example`

Some optional research scripts require additional dependencies or source credentials. Install only the dependency set required for the workflow being run.

### Setup

```cmd
git lfs install
git clone https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform-v2.git
cd Egypt-Air-Quality-Intelligence-Platform-v2
git lfs pull
copy .env.example .env
```

Edit `.env` locally and replace all placeholder secrets. Do not commit it.

### Curated data and model artifacts

Selected consumer snapshots, CAMS EAC4 analytical extracts, CAPMAS map assets,
and research model bundles are versioned through Git LFS under
`06_Lakehouse_Storage/Analytics_Data/` and `07_Machine_Learning/Models/`.
After cloning, run `git lfs pull`; without Git LFS the repository contains small
pointer files rather than the underlying data/model objects. New generated
runtime outputs, checkpoints, and unapproved model artifacts remain local and
are not automatically committed.

Validate and start the canonical local stack:

```cmd
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
```

Common local endpoints:

| Service | URL |
|---|---|
| Analytics dashboard | http://localhost:18501 |
| Platform Operations | http://localhost:18502 |
| Airflow | http://localhost:8082 |

Useful commands:

```cmd
docker compose logs -f streamlit
docker compose logs -f airflow-scheduler
docker compose ps -a
```

Optional developer/test overlays are `docker-compose.devtools.yml` and `docker-compose.spark-test.yml`. Use them only for their documented development/test purpose.

**Data safety:** never use `docker compose down -v` for routine cleanup. Named volumes may contain operational PostgreSQL data, Airflow metadata, Kafka state, or other runtime state.

### Databricks access

Cloud access is not required to run the local unit tests. For approved cloud operations, authenticate using the organization's configured Azure/Databricks identity and the least-privilege permissions required. Never place PATs, client secrets, SAS tokens, storage keys, or connection strings in source files or notebooks.

The local snapshot refresh scripts call pre-created Jobs and therefore have cloud-side effects. Inspect their arguments and confirm the intended Job before running them.

## Data contracts and quality controls

- **Time:** Africa/Cairo is the reporting and operational timezone. UTC is retained for canonical event instants and source lineage.
- **Geography:** governorate identity and coordinates are centralized in the ingestion configuration; CAPMAS geometry/metadata is retained as reference evidence.
- **Source lineage:** provider retrieval time, event/model time, source identifiers, and response-vintage metadata are kept distinct.
- **AQI product:** provider-supplied US AQI is not mixed with concentration measures; publication requires 27 governorates and 48 contiguous future hours.
- **Monthly PM2.5:** the fact grain is month × governorate × metric × source; eligibility and coverage checks precede ranking publication.
- **Research ML:** training datasets require explicit source eligibility and point-in-time joins. Research models cannot publish an operational forecast without an approved release artifact.
- **Database separation:** PostgreSQL stores operational records and Airflow metadata only. Delta Lake/Databricks is the analytical warehouse.

## Testing and validation

Install the development, test, and research dependencies in a development environment (not in a production/runtime container):

```cmd
python -m pip install -r 02_Data_Ingestion/Collectors/ingestion/requirements.txt -r 12_Infrastructure_DevOps/PostgreSQL/requirements.txt -r 07_Machine_Learning/requirements.txt -r 11_Monitoring_Quality/monitoring/requirements.txt -r requirements-dev.txt -r requirements-noaa-gfs.txt -r requirements-research.txt pyyaml "streamlit==1.67.0"
```

Run the full unit suite from the repository root:

```cmd
python -m pytest -q
```

Run Spark Python-worker integration tests in the isolated Linux Spark test image:

```cmd
docker compose -f docker-compose.spark-test.yml --profile spark-tests run --build --rm spark-tests
```

Run style checks:

```cmd
ruff check .
ruff format --check .
```

Validate Compose and Bicep templates:

```cmd
docker compose config --quiet
az bicep build --file 12_Infrastructure_DevOps/Azure/main.bicep --stdout
```

The 11 December 2026 local validation of this v2 worktree completed with **704 passed, 16 skipped, 1 non-blocking warning**. The isolated Linux Spark worker suite completed **22 passed, 5 skipped**. Skips include retired legacy Gold tests, PostgreSQL/Spark registry integration tests that require a dedicated disposable test DSN, and checks that require git-ignored research datasets or snapshots. These results apply to the validated local revision; they do not prove the GitHub Actions workflow is green. Re-run the suites after code changes and review the matching CI run after publishing.

## Security and operational guardrails

1. Keep `.env`, `.env.*` (except `.env.example`), `.databrickscfg`, tokens, connection strings, private keys, and cloud credentials out of Git.
2. Do not store raw secrets in reports, notebooks, screenshots, test fixtures, or CI logs.
3. Do not start Databricks compute, SQL Warehouses, Jobs, Azure deployments, or paid resources without explicit approval.
4. Keep the Bronze/Silver/Gold/checkpoint paths and Unity Catalog dependencies stable; never delete production data or checkpoints as repository cleanup.
5. Keep ML training disabled until all task-specific release gates and approvals pass.
6. Treat local research panels, experiment outputs, and forecast snapshots as non-production unless explicitly validated and released.
7. Preserve workspace notebook paths referenced by live Jobs. A local filesystem rename does not update Databricks workspace paths.
8. Use the root `docker-compose.yml` as the canonical local runtime entrypoint.

## Documentation index

| Document | Purpose |
|---|---|
| [Project map](docs/PROJECT_MAP.md) | Detailed end-to-end flow, component boundaries, live observations and ML status |
| [Airflow control plane](docs/architecture/AIRFLOW_CONTROL_PLANE_2026-12-10.md) | DAGs, health checks, safety boundaries and latest runtime verification |
| [AQI methodology](docs/architecture/AQI_METHODOLOGY_AND_PIPELINE.md) | AQI semantics, data model and publication flow |
| [Timezone policy](docs/architecture/TIMEZONE_POLICY.md) | Cairo-local reporting and UTC event-time rules |
| [DWH star schema](docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md) | Monthly analytical model and aggregation rules |
| [ML workspace guide](07_Machine_Learning/ML_WORKSPACE_GUIDE.md) | Contracts, training, inference, monitoring and release gates |
| [Databricks workspace guide](12_Infrastructure_DevOps/Databricks/README.md) | Job definitions, workspace paths and live configuration |
| [Azure infrastructure guide](12_Infrastructure_DevOps/Azure/README.md) | Bicep modules, deployment switches, drift and readiness |
| [Scripts index](scripts/README.md) | Audit, builder, validation and operational scripts |
| [Evidence index](docs/reports/README.md) | Dated audits, source qualification and research reports |

## Current limitations and next engineering gates

- Investigate the Azure Databricks regional quota/default-compute-size warning using current quota and workspace diagnostics.
- Close private networking, DNS, identity, and Key Vault governance gaps before production hardening.
- Reconcile the Bicep desired state with the live Azure environment only after a reviewed drift decision and cost assessment.
- Keep the hourly AQI pipeline under scheduled monitoring and verify sustained freshness across multiple cycles.
- Complete independent ground-station label acquisition and validation before promoting PM forecasts.
- Require a successful five-day holdout against a seasonal baseline, complete 27-governorate/three-period coverage, and signed task-scoped release approval before operational ML publication.
