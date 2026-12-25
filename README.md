<!-- Project identity -->
<p align="center">
  <img src="docs/assets/eaqi-banner.svg" alt="Egypt Air Quality Intelligence — Air-quality data engineering platform for Egypt" width="100%">
</p>
<p align="center">
  <img src="docs/assets/eaqi-mark.svg" alt="EAQI mark" width="76">
</p>

<h1 align="center">Egypt Air Quality Intelligence</h1>
<p align="center"><strong>EAQI · End-to-end air-quality data engineering for Egypt</strong></p>
<p align="center">
  Ingest · Stream · Process · Govern · Analyze · Monitor
</p>
<p align="center">
  <a href="https://egypt-air-quality-intelligence-platform-kzg4nyxhvzpkcgmgjqpzvg.streamlit.app/"><strong>Launch the live dashboard ↗</strong></a>
  &nbsp;·&nbsp;
  <a href="docs/PROJECT_MAP.md">Explore the architecture</a>
</p>

<p align="center">
  <a href="https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform/actions/workflows/ci.yml"><img src="https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform/actions/workflows/ci.yml/badge.svg?branch=main" alt="Continuous Integration"></a>
  <a href="https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform/actions/workflows/security-secrets.yml"><img src="https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform/actions/workflows/security-secrets.yml/badge.svg?branch=main" alt="Secret scanning"></a>
  <img src="https://img.shields.io/github/license/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform?color=blue" alt="MIT License">
  <img src="https://img.shields.io/github/last-commit/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform/main" alt="Last commit">
  <img src="https://img.shields.io/badge/governorates-27-0f9d8a" alt="27 governorates">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Apache_Airflow-3.x-017CEE?logo=apacheairflow&logoColor=white" alt="Apache Airflow">
  <img src="https://img.shields.io/badge/Apache_Spark-PySpark-E25A1C?logo=apachespark&logoColor=white" alt="Apache Spark">
  <img src="https://img.shields.io/badge/Kafka-Azure_Event_Hubs-231F20?logo=apachekafka&logoColor=white" alt="Kafka and Event Hubs">
  <img src="https://img.shields.io/badge/Azure-Databricks-0078D4?logo=databricks&logoColor=white" alt="Azure Databricks">
  <img src="https://img.shields.io/badge/Delta_Lake-Lakehouse-00A36C" alt="Delta Lake">
  <img src="https://img.shields.io/badge/CatBoost-Research_Inference-FFCC00?logo=catboost&logoColor=black" alt="CatBoost research inference">
  <img src="https://img.shields.io/badge/Streamlit-Dashboards-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose">
</p>

---

## 🌍 Project overview

EAQI is an end-to-end data engineering and analytics platform that collects, validates, processes, and publishes air-quality and weather information for **Egypt's 27 governorates**.

The platform combines Python ingestion services, Kafka-compatible event transport, Azure Databricks, PySpark, Delta Lake, Apache Airflow, and Streamlit. It separates operational monitoring and published analytics from exploratory machine-learning work, with explicit data-quality contracts and release controls.

### What the platform delivers

- **Three implemented external API adapters:** OpenAQ v3 station/sensor measurements (optional API-key source), Open-Meteo Air Quality (CAMS Global model output), and Open-Meteo Weather (provider-selected model forecast). CAMS Global direct archives and CAMS EAC4 reanalysis are separate research routes.
- **Event-driven transport** through Azure Event Hubs using the Kafka protocol, with local Kafka reserved for development and diagnostics.
- **Distributed processing** in Azure Databricks using PySpark and Delta Lake.
- **Medallion lakehouse** organization: Bronze → Silver → Gold.
- **Workflow orchestration** with Airflow scheduling, retries, publication checks, and cross-layer health monitoring.
- **Governed consumer outputs** through validated snapshots and Streamlit dashboards.
- **Operational control plane** with service telemetry, notification lifecycle, audit history, and health visibility.
- **Research governance** with source qualification, temporal validation, reproducible cohorts, and fail-closed ML release gates.

> [!IMPORTANT]
> The five-day PM2.5 / PM10 model is a **research-only emulator**, not an approved operational forecast. Its targets are CAMS EAC4 modeled values rather than independent ground-station measurements. It is not promoted to Forecast Gold or represented as regulatory air-quality guidance.

### Source semantics and current eligibility

EAQI deliberately separates physical station measurements from atmospheric-model outputs:

| Source route | What the data represents | Current interpretation |
|---|---|---|
| OpenAQ API v3 | Measurements reported by individual station/sensor providers | Sparse station-point evidence. The default collector uses /measurements, not the hourly /hours aggregation route. Per-sensor parameters/units and location/provider/owner/license metadata are retained. OpenAQ requires OPENAQ_API_KEY; it is skipped when the key is empty. |
| Open-Meteo Air Quality (cams_global) | CAMS Global model output, including pollutant estimates and U.S. AQI indices | Model output, not ground truth. The requested 7 days do not guarantee 7 complete CAMS Global days; published product documentation says 5 days. us_aqi is a U.S. index, not an Egyptian regulatory AQI. |
| Open-Meteo Weather | Provider-selected hourly gridded weather forecast | Best Match is used because no models parameter is sent. Grid-cell forecasts are not station observations. |
| CAMS EAC4 / NOAA GFS / direct CAMS research | Retrospective reanalysis or archived forecast-vintage research | Separate research tracks; not automatically operational predictors or observation labels. |

The platform scope is 27 governorates; provider coverage is product-specific. A 10 December 2026 Open-Meteo AQ recheck found 48 complete future hours for the seven consumed U.S.-AQI fields at all 27 configured coordinates. The qualified direct CAMS Global gridded pilot covered 26/27 governorates, with no in-polygon grid-cell centre in Damietta for that particular 0.4° grid; this does not remove Damietta from the platform. The latest qualified OpenAQ inventory (10 December 2026) had zero sensors approved as ground-truth labels and must be treated as a historical snapshot, not a current live inventory.

A live Open-Meteo probe on 25 December 2026 returned HTTP 200 for all 27 governorate coordinates. Weather returned 163 complete future hours for all six configured fields. Air Quality returned the 15 requested variable names, but only 104 common future hours were non-null across all 15 fields at each point; it is not a seven-day complete AQ feed at that observation time. The latest CAMS metadata reported data_end_time=2026-12-29T13:00:00Z but was not bound to the exact response. See the [live source probe](docs/reports/EAQI_LIVE_SOURCE_PROBE_2026-12-25.json).

No current source is approved as a new operational PIT predictor or training label in the 25 December 2026 source review. See the detailed [source correction audit](docs/reports/EAQI_SOURCE_CATALOG_CORRECTION_2026-12-25.md) and the versioned [source catalog](01_Data_Sources/Registry/catalog.json).

## 📊 Products and release status

| Product | Status | Description |
|---|---|---|
| Governorate hourly AQI monitoring | Operational monitoring path | Provider-supplied AQI and pollutant sub-indices, with a validated 27-governorate / 48-hour consumer contract. |
| Monthly PM2.5 analytics | Published analytics product | CAMS Global concentration summaries, dimensional facts, coverage checks, and governorate rankings. |
| CAMS EAC4 historical analytics | Validated analytics workflow | Separate hourly, daily, and monthly reanalysis products. |
| Seasonal air-quality trends | Exploratory analytics | Descriptive seasonal patterns from versioned CAMS EAC4 research extracts. |
| Published AI forecast | Release-gated consumer | Displays only a separately validated and approved Forecast Gold snapshot. |
| Five-day AI forecast research | Research only | Reproducible PM2.5 / PM10 inference experiment; not production approved. |

### Interpretation and data quality

- AQI values from CAMS Global are atmospheric model output, not ground-station observations or regulatory-certified measurements.
- PM2.5 concentration and AQI are different measures and are not treated as interchangeable.
- Source event time, provider retrieval time, model/run vintage, and publication time remain distinct in lineage.
- The hourly AQI publication contract checks all 27 governorates and 48 consecutive future hours before export.
- Monthly analytics uses a month × governorate × metric × source fact grain with explicit completeness checks.

## 🏗️ Architecture

### Cloud data path

```mermaid
flowchart LR
    A[External providers<br/>Open-Meteo · OpenAQ · CAMS] --> B[Python ingestion<br/>Normalize · Validate · Lineage]
    B --> C[Azure Event Hubs<br/>Kafka protocol]
    C --> D[Azure Databricks<br/>PySpark]
    D --> E[ADLS Gen2<br/>Delta Lake]
    E --> F[Bronze → Silver → Gold]
    F --> G[Validated snapshots]
    G --> H[Streamlit dashboards]

    O[Apache Airflow<br/>Schedules · Retries · Gates · Health] -. orchestrates .-> B
    O -. submits and monitors .-> D
    O -. validates publication .-> G
    P[PostgreSQL OLTP] <--> Q[Operations API<br/>Telemetry · Alerts · Audit]
    Q --> R[Platform Operations UI]
```

### Runtime boundaries

| Component | Responsibility |
|---|---|
| Apache Airflow | Orchestrates ingestion and Databricks workflows, validates publication contracts, and monitors platform health. |
| Docker Compose | Owns the local container lifecycle. Airflow does not have unrestricted Docker control. |
| Azure Event Hubs | Cloud event transport using the Kafka protocol. |
| Local Kafka / Spark | Development, diagnostics, and isolated tests; not a substitute for the cloud production path. |
| Databricks + Delta Lake | Distributed transformations and analytical storage. |
| PostgreSQL | Operational OLTP and Airflow metadata only; it is not the analytical warehouse. |
| Streamlit | Read-only consumer interface for validated analytics and operational views. |

## 🖥️ Streamlit applications

The main analytics interface is split into focused pages:

| Page | Purpose |
|---|---|
| [AQI Snapshot & Hourly Outlook](09_Consumption/Streamlit/pages/01_Live_AQI_Monitoring.py) | Validated governorate-level US AQI snapshot, pollutant sub-indices, and hourly outlook. |
| [Experimental Five-Day PM2.5/PM10](09_Consumption/Streamlit/pages/02_Five_Day_AI_Air_Quality_Forecast.py) | Research-only five-day concentration experiment; not operationally approved. |
| [CAMS Model Research Explorer](09_Consumption/Streamlit/pages/04_CAMS_Global_Forecast_Explorer.py) | Archived CAMS forecast-vintage research models and held-out comparisons. |
| [Historical CAMS EAC4](09_Consumption/Streamlit/pages/05_Historical_CAMS_EAC4_Analysis.py) | Historical reanalysis, seasonal profiles, and monthly analytics. |
| [Cross-Source Analytics](09_Consumption/Streamlit/pages/06_Multi_Source_Air_Quality_Analytics.py) | Exploratory comparisons across station and atmospheric-model sources. |
| [Seasonal PM2.5 Trends](09_Consumption/Streamlit/pages/07_Seasonal_Air_Quality_Trends.py) | Seasonal and temporal patterns from versioned CAMS EAC4 extracts. |

The **Platform Operations Center** is a separate local application on port `18502`, not a page in the public analytics app on port `18501`. It uses private PostgreSQL and Airflow services and is intentionally excluded from Streamlit Community Cloud.

### Streamlit Community Cloud deployment

The Community Cloud deployment uses `streamlit_cloud/app.py` as its entrypoint and runs the **same canonical Streamlit code** as the local Docker dashboard at `http://127.0.0.1:18501/`. The original page implementations and visual system remain in `09_Consumption/Streamlit`; the cloud entrypoint only maps repository artifacts to the original runtime paths.

| Setting | Value |
|---|---|
| GitHub repository | Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform |
| Branch | main |
| Main file | streamlit_cloud/app.py |
| Dependencies | streamlit_cloud/requirements.txt |
| Python version | 3.13 |
| Public URL | https://egypt-air-quality-intelligence-platform-kzg4nyxhvzpkcgmgjqpzvg.streamlit.app/ |

The hosted app uses the same governorate-ranking landing view and seven canonical analytics pages listed above. The separate Platform Operations dashboard is excluded because it runs locally on port 18502 and requires private PostgreSQL/Airflow services. Cloud pages use versioned snapshots and research artifacts committed to the repository; Community Cloud does not start local Docker, Airflow, PostgreSQL, Spark, Kafka, or Databricks services. The Cloud runtime is configured for Python 3.13; see `streamlit_cloud/README.md` for deployment settings, dependency rationale, and the page/runtime boundaries.

## Operational PostgreSQL OLTP

The local operations runtime uses **PostgreSQL 16** in the egypt_air_operations database. This is an operational store, not the analytical warehouse. The canonical bootstrap defines **10 public tables**; the implementation closeout dated 11 December 2026 verified **6 foreign-key relationships**:

| Relationship | Cardinality |
|---|---|
| service_status_events.service_key → service_registry.service_key | One service to many status events |
| control_action_audit.service_key → service_registry.service_key | Optional service reference; one service to many audit records |
| notification_preferences.recipient_id → notification_recipients.recipient_id | One recipient to many preferences |
| notification_deliveries.notification_id → notification_events.notification_id | One event to many deliveries |
| notification_deliveries.recipient_id → notification_recipients.recipient_id | One recipient to many deliveries |
| notification_delivery_attempts.delivery_id → notification_deliveries.delivery_id | One delivery to many attempts |

The 10 tables cover the service registry and telemetry, control-action audit, stored anomaly-alert records, notification recipients/preferences/events/deliveries/attempt history, and the migration ledger. anomaly_alerts keeps source, governorate, and metric codes as descriptive values; it has no FK into analytical dimensions.

**System boundaries:** Airflow metadata is stored by its own PostgreSQL service. Analytics dimensions, facts, and Gold products belong to the Azure Databricks / PySpark / Delta Lake lakehouse on ADLS Gen2, not to this OLTP database. No cross-system foreign keys are used.

The separate local Platform Operations Center has six tabs for service telemetry, historical anomaly records, notifications, read-only Airflow visibility, database diagnostics, and audit. Its 11 December 2026 local closeout recorded a successful health check and a Streamlit AppTest with zero exceptions; this is local verification, not a claim of public/cloud deployment. Hourly pollutant anomaly scoring is currently parked, so stored anomaly records are historical.

**ERD:** [PNG](docs/architecture/erd/OLTP_OPERATIONS_ERD.png) · [Editable draw.io source](docs/architecture/erd/OLTP_OPERATIONS_ERD.drawio) · [Operations architecture](docs/architecture/OLTP_OPERATIONS_DASHBOARD.md)

---

## ⚙️ Airflow orchestration

The Airflow control plane currently discovers six EAQI DAGs:

| DAG | Schedule / mode | Role |
|---|---|---|
| <code>eaqi_databricks_data_pipeline</code> | Hourly | Coordinates cloud source publishing, Bronze / Silver / Gold processing, and AQI snapshot export. |
| <code>eaqi_local_ingestion</code> | Hourly | Local development-broker ingestion. |
| <code>eaqi_platform_health</code> | Every 15 minutes | Read-only infrastructure probes and product snapshot checks. |
| <code>eaqi_five_day_research_forecast</code> | Daily, 06:30 Africa/Cairo | Runs research inference and publishes the research dashboard snapshot. |
| <code>eaqi_monthly_pm25_analytics</code> | Manual | Monthly PM2.5 analytics workflow. |
| <code>eaqi_cams_eac4_gold_refresh</code> | Manual | CAMS EAC4 Gold refresh and validation. |

Airflow coordinates data workflows and health checks. Docker Compose remains responsible for container lifecycle; this separation is intentional.

## 🧰 Technology stack

<p align="center">
  <img src="https://skillicons.dev/icons?i=python,azure,docker,postgres,git,github" alt="Core platform technologies">
</p>

| Area | Technologies |
|---|---|
| Languages and formats | Python, SQL, YAML, JSON, Bicep |
| Ingestion and transport | Requests, OpenAQ, Open-Meteo, Apache Kafka, Azure Event Hubs |
| Distributed processing | Apache Spark, PySpark, Azure Databricks |
| Lakehouse and governance | Delta Lake, ADLS Gen2, Unity Catalog |
| Orchestration | Apache Airflow |
| Application and APIs | Streamlit, Python control API |
| Operational persistence | PostgreSQL |
| Infrastructure | Docker Compose, Azure Bicep |
| Quality and security | Pytest, Ruff, data-contract checks, Gitleaks |

## 🗂️ Repository structure

The numbered directories are the canonical capability map:

```text
.
├── 01_Data_Sources/              # Source registry and provider definitions
├── 02_Data_Ingestion/             # API adapters, collectors, validation, lineage
├── 03_Data_Transport/             # Kafka clients, schemas, security helpers
├── 04_Big_Data_Processing/        # PySpark Bronze / Silver / Gold processing
├── 05_Orchestration/              # Airflow DAGs and orchestration helpers
├── 06_Lakehouse_Storage/          # Lakehouse contracts and curated artifacts
├── 07_Machine_Learning/           # Research datasets, training, inference, evaluation
├── 08_Analytics/                  # Analytics logic and snapshot exporters
├── 09_Consumption/                # Streamlit applications and internal APIs
├── 10_Notifications/              # Notification and delivery workers
├── 11_Monitoring_Quality/         # Health checks, quality, telemetry
├── 12_Infrastructure_DevOps/      # Azure, Databricks, Docker, PostgreSQL
├── docs/                          # Architecture, operations, reports, evidence
├── scripts/                       # Audits, builders, validators, maintenance
├── tests/                         # Unit, integration, acceptance, runtime tests
├── docker-compose.yml             # Canonical local runtime
└── README.md
```

Additional navigation: [Project map](docs/PROJECT_MAP.md) · [Scripts index](scripts/README.md) · [ML workspace guide](07_Machine_Learning/ML_WORKSPACE_GUIDE.md) · [Databricks guide](12_Infrastructure_DevOps/Databricks/README.md) · [Azure guide](12_Infrastructure_DevOps/Azure/README.md).

## 🚀 Run locally

### Prerequisites

- Git and Git LFS
- Docker Desktop with Docker Compose v2
- Python 3.11+ for local development and tests
- A local environment file copied from <code>.env.example</code>

### Clone and configure

```cmd
git lfs install
git clone https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform.git
cd Egypt-Air-Quality-Intelligence-Platform
git lfs pull
copy .env.example .env
```

Edit <code>.env</code> locally and replace placeholders with your own credentials. Never commit environment files or secret values.

### Validate and start the local stack

```cmd
docker compose -p eaqi-v2-full config -q
docker compose -p eaqi-v2-full up -d --build
docker compose -p eaqi-v2-full ps -a
```

| Service | Local URL |
|---|---|
| Streamlit analytics | http://localhost:18501 |
| Platform Operations | http://localhost:18502 |
| Airflow UI | http://localhost:8082 |

Useful diagnostics:

```cmd
docker compose -p eaqi-v2-full logs -f streamlit
docker compose -p eaqi-v2-full logs -f airflow-scheduler
docker compose -p eaqi-v2-full ps -a
```

Optional developer overlays are <code>docker-compose.devtools.yml</code> and <code>docker-compose.spark-test.yml</code>. Use them only for the development and test scenarios documented in their files.

> [!CAUTION]
> Do not use <code>docker compose down -v</code> or volume-prune commands for routine cleanup. Named volumes may hold PostgreSQL data, Airflow metadata, Kafka state, or other runtime state.

## ✅ Tests and verification

Install the dependency sets required by the test areas you intend to run. The CI workflow contains the canonical dependency and test matrix.

```cmd
python -m pytest -q
ruff check .
ruff format --check .
docker compose -p eaqi-v2-full config -q
```

Useful focused regression suite:

```cmd
python -m pytest tests/unit/airflow tests/unit/ingestion -q
```

**Latest local verification (12 December 2026):**

- Full pytest suite: **743 passed, 14 skipped**.
- Repository-wide Ruff lint: **passed**.
- Ruff formatting check on the updated Streamlit modules: **passed**.
- The skips are environment-gated Spark/PostgreSQL integration checks and research-artifact tests that require separately provisioned local datasets.

The workstation suite is a local result, not a substitute for the hosted GitHub Actions matrix. CI separately exercises Python 3.11 and 3.12, the Spark runtime, PostgreSQL bootstrap/migrations, LFS-backed research artifacts, Docker images, and Compose validation. Use the live badges above for the current remote status.

## 🔐 Security, operations, and model guardrails

- Keep <code>.env</code>, <code>.env.*</code> (except <code>.env.example</code>), <code>.databrickscfg</code>, tokens, keys, connection strings, and cloud credentials out of source control.
- Do not paste secrets into reports, notebooks, screenshots, test fixtures, or CI logs.
- Review cloud-side effects before starting Databricks Jobs, compute, SQL Warehouses, or Azure deployments.
- Preserve Delta tables, Unity Catalog objects, external locations, storage credentials, volumes, checkpoints, Kafka state, and runtime databases.
- Do not promote research models or forecasts without independent labels, temporal validation, complete product coverage, reproducible evidence, and explicit release approval.
- Review Airflow and Docker changes together; Airflow is not granted unrestricted Docker socket access.
- Treat model-derived AQI and CAMS concentrations as modeled estimates, not station truth or regulatory certification.

## 📚 Documentation

| Document | What it covers |
|---|---|
| [Project map](docs/PROJECT_MAP.md) | Component ownership, runtime boundaries, and system navigation. |
| [Airflow control-plane architecture](docs/architecture/AIRFLOW_CONTROL_PLANE_2026-12-11.md) | DAG responsibilities, schedules, health checks, and control boundaries. |
| [AQI methodology](docs/architecture/AQI_METHODOLOGY_AND_PIPELINE.md) | AQI semantics, data model, and publication flow. |
| [Timezone policy](docs/architecture/TIMEZONE_POLICY.md) | Africa/Cairo reporting and UTC event-time rules. |
| [Monthly PM2.5 star schema](docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md) | Dimensional model and aggregation grain. |
| [ML workspace guide](07_Machine_Learning/ML_WORKSPACE_GUIDE.md) | Dataset contracts, research, inference, and release gates. |
| [Azure infrastructure guide](12_Infrastructure_DevOps/Azure/README.md) | Bicep foundation, configuration drift, and infrastructure limitations. |
| [Databricks guide](12_Infrastructure_DevOps/Databricks/README.md) | Workspace and Job configuration. |
| [Evidence index](docs/reports/README.md) | Dated audits, data qualification, and research reports. |

---

<p align="center">
  <strong>Built to make air-quality data traceable, testable, and useful.</strong><br>
  <sub>Egypt Air Quality Intelligence · EAQI</sub>
</p>

<!-- Profile repository ordering refresh: position 3 of 14 -->
