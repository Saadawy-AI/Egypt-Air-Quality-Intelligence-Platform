# Databricks Workspace and Job Configuration

Last read-only workspace review: **11 December 2026**
Workspace: `eaqi-databricks-workspace` (UAE North)
Default catalog: `eaqi_databricks_workspace`

## Purpose and scope

This directory documents the boundary between locally maintained Databricks Jobs API JSON and the live Azure Databricks workspace.

- `12_Infrastructure_DevOps/Databricks/jobs/*.json` contains selected local declarative job payloads.
- These JSON files are not a complete export of the workspace and are not guaranteed to match every live task definition.
- The live workspace is authoritative for deployed Job IDs, current task settings, workspace paths, permissions, and run history.
- The workspace export from 9 December is preserved under `backups/databricks_workspace_audit_20261209/`; it is configuration evidence, not a backup of ADLS/Delta data.

## Live workspace verification

A read-only authenticated Databricks Workspace API session on 11 December confirmed:

| Item | Observed state |
|---|---|
| Workspace identity | Authenticated using the workstation's Azure CLI identity |
| Workspace | `adb-7405605579692678.18.azuredatabricks.net` |
| Metastore assignment | Attached; metastore `metastore_azure_uaenorth` |
| Default catalog | `eaqi_databricks_workspace` |
| Catalog schemas | `default`, `information_schema` |
| Tables in default schema | 16 (15 external Delta, 1 managed Delta) |
| Live EAQI Jobs | 21 |
| Bronze incremental Job | `958782656785206`, schedule configured but PAUSED |
| Silver incremental Job | `68058165618266`, schedule configured but PAUSED |

The seven Jobs integrated with the current Airflow health/control plane were resolved by exact ID and name. Their latest listed run states were successful during this inspection:

| Job | Job ID |
|---|---:|
| `eaqi-bronze-serverless-incremental` | `958782656785206` |
| `eaqi-silver-serverless-incremental` | `68058165618266` |
| `eaqi-governorate-aqi-gold-publish-once` | `1002054200749385` |
| `eaqi-governorate-aqi-snapshot-export-once` | `720727514352538` |
| `eaqi-cams-hourly-to-monthly-silver-v2` | `246058908267391` |
| `eaqi-governorate-monthly-analytics-publish-once` | `823616020007830` |
| `eaqi-governorate-ranking-snapshot-export-once` | `15471607376558` |

The Bronze and Silver Jobs have Databricks schedules, but both are paused. The hourly Airflow DAG is the current orchestration path for the AQI product. The other five Jobs are one-time/manual definitions; Airflow invokes them as part of their approved workflows. A successful latest run is point-in-time evidence, not a guarantee for future executions.

The workspace API and current Azure ARM resource response both now report Unity Catalog enabled/attached. The earlier `isUcEnabled=false` observation was stale/inconsistent and is superseded by the 11 December ARM response (`isUcEnabled=true`) plus the authenticated Workspace API metastore/catalog read.

## Local job definitions

| File | Purpose / status |
|---|---|
| `aqi_gold_serverless.json` | AQI Gold publisher |
| `aqi_snapshot_export_serverless.json` | AQI consumer snapshot export |
| `bronze_serverless_incremental.json` | Bronze AvailableNow incremental workload |
| `silver_serverless_incremental.json` | Silver AvailableNow incremental workload |
| `cams_analytics_silver.json`, `cams_analytics_silver_v2.json` | CAMS analytics Silver variants; compare with the live Job before deployment |
| `silver_validation.json` | Silver quality validation |
| `gold_aggregation.json` | Legacy/alternate Gold aggregation definition; verify dependencies before use |
| `ml_source_readiness_profile.json` | Research source readiness/profile workload |
| `azure_bronze_ml_history_audit_once.json` | Historical Bronze audit |
| `bronze_stream.json` | Older streaming definition; not the current cloud AvailableNow contract |
| `bronze_to_silver_ml_source_replay_once.json` | Research replay workload |
| `silver_ml_temporal_profile_once.json` | Research temporal profiling workload |
| `ml_train_pm25.json` | **DEPRECATED — DO NOT DEPLOY**; obsolete cluster/OLAP assumptions |

Always inspect the full JSON before deployment. Check the job name, notebook path, task graph, parameters, libraries, compute mode, schedule, tags, and permissions.

## Local notebook source ownership

- Bronze AvailableNow reader: 12_Infrastructure_DevOps/Databricks/Notebooks/bronze_available_now.py → /Shared/eaqi/notebooks/bronze_available_now.
- Silver AvailableNow reader: 12_Infrastructure_DevOps/Databricks/Notebooks/silver_available_now.py → /Shared/eaqi/notebooks/silver_available_now.
- Silver transformation module: 04_Big_Data_Processing/Silver/silver/ingestion.py → /Shared/eaqi/spark/silver/ingestion.py.
- Hourly AQI Gold publisher: 04_Big_Data_Processing/Gold/AQI/publish_governorate_aqi_gold.py → /Shared/eaqi/notebooks/governorate_aqi_gold_v1.
- Monthly PM2.5 Gold publisher: 04_Big_Data_Processing/Gold/Monthly/publish_governorate_monthly_gold.py.
- AQI consumer snapshot exporter: 08_Analytics/AQI_Analytics/export_governorate_aqi_snapshot.py → /Shared/eaqi/notebooks/export_governorate_aqi_snapshot.
- Monthly ranking and CAMS EAC4 exporters: 08_Analytics/Aggregations/.

The Bronze and Silver workspace source files listed above are maintained in this repository and were deployed to the matching live workspace paths during the V2 runtime cutover. The Gold publisher and snapshot exporter remain separately managed deployments: review their workspace copies and source hashes before syncing changes. Existing /Shared/eaqi/notebooks/... paths, Job IDs, payloads and run history remain unchanged.

## Workspace path contract

The live jobs depend on workspace paths under:

- `/Shared/eaqi/notebooks`
- `/Workspace/Shared/eaqi/spark`

These paths are external deployment dependencies. Do not rename, move, or delete notebooks/Spark files as part of a local repository cleanup. Any path change must be coordinated with every dependent Job definition and Airflow DAG in a reviewed release.

Preserve Unity Catalog objects, external locations, storage credentials, volumes, secrets, staged CAMS files, ADLS data, checkpoints, and Job run history.

## Airflow relationship

- `05_Orchestration/Airflow/dags/databricks_jobs.py`: Databricks Jobs API client and submission/observation helpers.
- `05_Orchestration/Airflow/dags/databricks_retry.py`: retry and idempotency handling.
- `05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py`: source publishing → Bronze → Silver → AQI Gold → snapshot export.
- `05_Orchestration/Airflow/dags/eaqi_monthly_pm25_analytics.py`: monthly PM2.5 analytics workflow.
- `05_Orchestration/Airflow/dags/eaqi_cams_eac4_gold_refresh.py`: CAMS EAC4 Gold workflow.
- `05_Orchestration/Airflow/dags/eaqi_platform_health.py` and `platform_health_checks.py`: read-only cross-layer health and publication-contract validation.

The platform health DAG inspects Job definitions using read-only API calls. It does not start Jobs or compute. The production data pipeline may submit Jobs when its scheduled Airflow workflow executes.

## Operational safety

1. Do not manually trigger Databricks Jobs, start compute, or start a SQL Warehouse during repository review.
2. Do not deploy local JSON merely because it exists; reconcile it with the live Job first.
3. Keep the Bronze/Silver recurring Databricks schedules paused while Airflow owns the production cadence.
4. Do not copy the full research `ml/` package into the slim Airflow image.
5. Never commit Databricks profiles, tokens, client secrets, SAS keys, or storage credentials.
6. Never treat a Job definition check as proof that Gold data or the Streamlit snapshot is fresh; validate the published product contract.

## Evidence

- [Live Databricks workspace audit](../../docs/reports/EAQI_DATABRICKS_LIVE_AUDIT_2026-12-10.md)
- [Airflow ingestion repair and AQI horizon recheck](../../docs/reports/EAQI_AIRFLOW_INGESTION_REPAIR_AND_AQI_HORIZON_RECHECK_2026-12-10.md)
- [Airflow control-plane architecture and runtime verification](../../docs/architecture/AIRFLOW_CONTROL_PLANE_2026-12-10.md)
- [Azure infrastructure and configuration drift](../azure/README.md)

All observations above are read-only. No Databricks Job, cluster, warehouse, SQL statement, Azure deployment, or resource mutation was initiated for this review.
