# Approved Target Architecture — Updated 2026-12-08

> **Implementation reconciliation (2026-12-09):** The current implementation includes an hourly AQI Gold monitoring product in addition to the monthly CAMS PM2.5 analytics mart. The analytics and operations Streamlit services have been separated from the dormant Control API; the operations dashboard uses a dedicated Airflow Viewer account. See `docs/reports/IMPLEMENTATION_REMEDIATION_2026-12-09.md` for the verified status and explicit remaining gates.

**Original approval:** 2026-12-07  
**Current status:** Approved baseline, with DWH placement updated on 2026-12-08  
**Authority:** The 2026-12-08 Databricks/PySpark/Delta decision supersedes all earlier PostgreSQL OLAP placement.

This document describes the active target architecture. For the detailed DWH contract, use docs/architecture/DWH_IMPLEMENTATION_DECISION_2026-12-08.md, docs/architecture/GOLD_DOMAIN_CONTRACT_2026-12-08.md, and docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md.

## 1. Two environments

### Local environment — Docker Desktop

| Component | Responsibility |
|---|---|
| Airflow | Local orchestration using LocalExecutor |
| Kafka | Local development and testing |
| Python | Source ingestion and application code |
| Spark | Local development/testing for Bronze and Silver |
| PostgreSQL | Operational OLTP only |
| Airflow metadata PostgreSQL | Airflow metadata only |
| Streamlit | Analytics dashboard and Platform Operations UI |

### Azure cloud — data and processing

| Service | Responsibility |
|---|---|
| Azure Event Hubs | Kafka-compatible event transport |
| ADLS Gen2 | Bronze raw data, Silver curated data, Gold Delta Analytics products, checkpoints |
| Azure Databricks Serverless | Distributed Spark compute and DWH transformations |
| PySpark DataFrame API | Cleaning, standardization, joins, aggregations, dimensional modeling, ranking, validation |
| Delta Lake | Durable analytical storage |
| Unity Catalog | Metadata, discovery, governance and access control |
| Azure PostgreSQL Flexible Server | Operational OLTP only |
| Azure Container Apps | Optional future hosting for Streamlit |

There is no PostgreSQL OLAP database, no standalone Hive Server/Metastore, no Databricks Classic Compute, and no Databricks SQL Warehouse in the active design.

## 2. Component placement

| Component | Active placement |
|---|---|
| Airflow | Local Docker, LocalExecutor |
| Kafka | Local Docker for development; Event Hubs for cloud transport |
| Source ingestion | Python and Event Hubs |
| Spark DWH compute | Azure Databricks Serverless |
| Bronze / Silver / Gold | ADLS Gen2 |
| Gold Analytics | Delta Lake tables registered in Unity Catalog |
| Operational database | PostgreSQL OLTP |
| Airflow metadata | Separate PostgreSQL service and volume |
| ML training | Parked; no active ML Gold publication |
| Streamlit Analytics | Local container reading a validated Delta-derived snapshot |
| Platform Operations | Separate local container with OLTP access |
| Source code and CI/CD | GitHub |

PostgreSQL is reserved for operational state. The analytical warehouse is Delta Lake on ADLS Gen2, processed by Databricks Serverless and governed by Unity Catalog. No cross-database joins or PostgreSQL analytical tables are used.

## 3. Active Gold Analytics product

The current Gold deliverable is monthly only:

- Fact: fact_governorate_air_quality_monthly
- Dimensions: dim_date, dim_governorate, dim_metric, dim_data_source
- Grain: Month × Governorate × Metric × Source
- Metric: PM2.5 in μg/m³
- Period: 2025-12-01 through 2026-11-30
- 27 governorates and 324 monthly fact rows
- 27 ranking rows

The 12-month mean is day-weighted. Eligibility requires all 12 months and at least 95% temporal and spatial coverage per month. Ranking is calculated with a PySpark Window function.

Delta Gold root:

abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/analytics/governorate_pollution_monthly/v1/

Unity Catalog namespace: eaqi_databricks_workspace.default.

CAMS Global is atmospheric model output, not ground-station observation or regulatory-certified data.

**Input boundary:** The current Databricks publisher consumes a validated monthly CAMS CSV. DWH cleaning/casting, deduplication, dimension/fact construction, joins, 12-month aggregation, ranking, quality checks and Delta publication are PySpark transformations. The raw CAMS cell-time-series to daily means and CAPMAS area-weighted monthly preparation was performed upstream before the CSV was uploaded. Moving that raw-to-monthly preparation into PySpark requires landing raw cell-level batches and spatial mapping in ADLS first.

## 4. Databricks execution and orchestration

- Publisher notebook: /Shared/eaqi/notebooks/governorate_monthly_analytics_v1
- Publisher job ID: 823616020007830
- Successful publisher run: 257298275057471
- Snapshot export job ID: 15471607376558
- Successful export run: 292612265324619
- Six Delta products are registered in Unity Catalog.
- Read-after-write validation confirmed 324 fact rows, dimensions with 12/27/1/1 rows, and 27 ranking rows.

Both jobs executed on Databricks Serverless without a Classic cluster. The local Databricks CLI profile EAQI is verified. Airflow's DefaultAzureCredential bridge is not yet verified for the monthly DWH jobs, so publisher and snapshot export remain manually triggered; no schedule has been created.

The current workspace principal can create tables in the existing default schema but lacks CREATE_SCHEMA on the catalog. The six tables are therefore registered in eaqi_databricks_workspace.default with eaqi_ prefixes. A dedicated schema can be created after the appropriate grant is provided.

## 5. Secure local-to-Azure connection

The intended identity model is Microsoft Entra ID with workload identities and least-privilege RBAC:

- ADLS access should use Entra identities or Databricks Access Connector managed identity, not storage account keys or SAS tokens.
- Databricks workspace authentication is verified through the local CLI profile EAQI.
- Airflow's Databricks adapter uses DefaultAzureCredential; the local Airflow credential bridge is not yet verified for the monthly DWH jobs.
- Azure runtime identities should use managed identity/workload identity and narrowly scoped RBAC.
- Secrets that cannot be replaced with identity must be held in Key Vault or secure deployment inputs and never committed.

Do not enable scheduled DWH publishing until the Airflow identity path is validated.

## 6. Azure infrastructure as code

12_Infrastructure_DevOps/Azure/main.bicep is a subscription-scope template. It creates a shared platform resource group and, when explicitly enabled, one isolated operational OLTP resource group. It does not provision PostgreSQL OLAP.

The PostgreSQL module is instantiated once for egypt_air_operations. The Databricks platform module defines the workspace and Access Connector. Deployment switches default to false.

The Bicep template compiles successfully. No paid Azure resources have been deployed from this repository's Bicep. The ADLS storage account egypthairqualitylake and Databricks workspace were provisioned through earlier cloud work.

## 7. Current state and remaining gates

| Component | Verified state |
|---|---|
| Airflow | Local LocalExecutor runtime is healthy; monthly Databricks DWH jobs are manually triggered |
| Kafka | Local development broker is healthy |
| Event Hubs | Kafka-compatible transport configured; live ingestion automation is separate from the monthly backfill publication |
| Databricks | Workspace reachable; monthly PySpark publisher and snapshot export jobs succeeded on Serverless |
| ADLS Gen2 | egypthairqualitylake exists with HNS; monthly Analytics Delta products are published in Gold |
| Unity Catalog | Six external Delta tables registered in the default schema |
| PostgreSQL OLTP | Preserved locally; cloud OLTP Bicep module is prepared but not deployed |
| Airflow metadata | Separate local PostgreSQL service and volume, healthy |
| ML | Parked |
| Hourly Gold | Local Spark Gold service removed; original code archived and existing data paths preserved |
| Streamlit | Analytics and Operations containers healthy locally; cloud Container Apps not deployed |
| Private networking | Incomplete for full cloud production deployment |

The local Spark Silver container is currently exited from an earlier run; the published monthly Analytics backfill was validated independently from its curated source CSV. The full live ingestion-to-Silver-to-Databricks monthly DWH path is not yet an automated end-to-end workflow.

## 8. Approval and deployment guardrails

- This document fixes the target placement; it does not authorize creating or modifying paid Azure resources.
- Each Azure deployment requires explicit owner approval after cost, quota, identity and security review.
- Keep deployment switches disabled until private networking, DNS, identity and outbound connectivity are implemented and verified.
- Preserve operational PostgreSQL data, Airflow metadata, unrelated Bronze/Silver/Gold data, raw files and checkpoints.
- Do not reintroduce PostgreSQL OLAP, hourly Gold analytics, hourly anomaly detection, or ML until explicitly approved.
- Do not commit or push changes without explicit instruction.

## 9. Related documents

- docs/architecture/DWH_IMPLEMENTATION_DECISION_2026-12-08.md
- docs/architecture/GOLD_DOMAIN_CONTRACT_2026-12-08.md
- docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md
- docs/architecture/gold_domain_contract_v1.yaml
- docs/architecture/OLTP_OLAP_SEPARATION.md (superseded historical design)
- 12_Infrastructure_DevOps/Azure/README.md
