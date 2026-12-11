# EAQI Repository, Databricks and Azure Review

Review date: 2026-12-10
Repository: Egypt-Air-Quality-Intelligence-Platform
Local branch: main
HEAD: 4c12b069c51afea008d14b09c55e29185fe0ef49
Local origin/main at review start: same SHA

## Executive summary

The repository contains a working analytics architecture, separate Gold products, Airflow orchestration code, Azure infrastructure definitions, extensive research data lineage, and a newly added but gated five-day ML forecast product.

The review organized project navigation, documented the architecture and cloud observations, corrected an Azure Event Hubs SKU misconception in the local Bicep definitions, removed only generated caches and one unused malformed one-off patch helper, and validated the active code paths.

A fresh authenticated Databricks CLI v1.30.0 Workspace/Unity Catalog read was completed on 2026-12-10 after the user configured OAuth. It confirmed 21 live Jobs, current run outcomes, compute state, an attached Unity Catalog metastore, 16 tables, a managed volume, external locations and storage credentials. The live findings and the current AQI Gold publisher failure are recorded in [EAQI_DATABRICKS_LIVE_AUDIT_2026-12-10.md](EAQI_DATABRICKS_LIVE_AUDIT_2026-12-10.md).

## 1. Repository state and preservation

- The local main branch and origin/main pointed to the same commit at review start.
- Existing local work was preserved; no reset, clean, checkout, rebase, staging, commit, or push was performed.
- Two existing Git stashes and two locked Kepler worktrees were preserved.
- A pre-cleanup backup was created outside the repository at:
  D:\Projects\EAQI_REPO_REVIEW_BACKUP_20261210
- The backup contains the tracked working-tree patch, a ZIP of the 421 untracked files present before this review's new documentation, a backup manifest, and the removed CatBoost experiment logs.
- The original patch and untracked ZIP remain available even after the local code formatting changes made during this review.

Backup integrity:
- working_tree.patch: 53,786 bytes; SHA-256 b1eb16b36d567a513d3ba59d5267d45d4ff389fa823c7610a4fabf280a7a9169
- untracked_worktree.zip: 33,692,319 bytes; SHA-256 52df8d2d32d2fda118b489990b7008e4bdddd0b52eb1bcf245e3a1d1bbd7f738
- backup_manifest.json SHA-256 6595eea12024f9d1ff1b964400c84f1b1ed8de9d22b24962a38f90829fd10703

The backup ZIP contains the pre-existing untracked source, reports, tests, fixtures, and research artifacts. New navigation documents created after the backup are not part of that original ZIP; they are generated documentation and remain in the working tree.

## 2. Repository architecture reviewed

The platform flow is:

External providers -> Python ingestion -> Azure Event Hubs (Kafka protocol) -> Databricks PySpark Jobs -> ADLS Gen2 / Delta Lake -> Bronze -> Silver -> Gold -> validated Streamlit snapshots.

Airflow orchestrates ingestion/publishing, Databricks Jobs, retries/idempotency, and snapshot handoff. PostgreSQL remains operational OLTP and Airflow metadata only; it is not the analytical warehouse.

Two distinct Gold products are maintained:
- Monthly CAMS PM2.5 analytics.
- Hourly governorate AQI monitoring.

These products have different grains, source semantics, freshness rules and consumer snapshots; they must not be collapsed into one fact table.

Local Kafka/Spark and Docker services are development/runtime components. They are not interchangeable with cloud Event Hubs, Databricks Jobs, ADLS data, or Spark checkpoints.

## 3. Databricks review

### Local orchestration and job definitions

Reviewed:
- airflow/dags/databricks_jobs.py
- airflow/dags/databricks_retry.py
- airflow/dags/eaqi_databricks_data_pipeline.py
- airflow/dags/eaqi_monthly_pm25_analytics.py
- airflow/dags/eaqi_cams_eac4_gold_refresh.py
- airflow/dags/eaqi_databricks_ml.py
- infra/databricks/jobs/*.json

Airflow's Databricks client has read and write methods, including a Jobs run-now path. No DAG or Jobs API method was executed during this review.

The local job JSON folder contains definitions, not a verified mirror of all live jobs. The legacy ml_train_pm25.json is explicitly deprecated/forbidden: it references retired OLAP/DBFS/classic-cluster assumptions and has no current training approval gate. It must not be redeployed.

### Archived Workspace audit

The exported audit dated 2026-12-09 recorded:
- 21 Databricks Jobs.
- Bronze and Silver incremental schedules paused at that time.
- One Serverless Starter SQL Warehouse in STOPPED state.
- One EAQI catalog, a default schema, 16 tables, one cams_staging volume, five external locations, two storage credentials, and a Key Vault-backed secret scope.
- Jobs reference shared notebook and Spark paths beneath /Shared/eaqi/notebooks and /Shared/eaqi/spark.
- The workspace export is not a backup of Unity Catalog table data or ADLS contents.

The notebook/Spark paths were not moved. Job history, catalogs, tables, volumes, storage credentials, external locations, secrets, staged source files and checkpoints were not deleted or modified.

### Fresh live Workspace audit — 2026-12-10

The live Databricks CLI audit confirmed 21 Jobs, 17 successful / 3 canceled / 1 failed latest runs, zero active runs, two paused incremental schedules, seven terminated cluster objects and one stopped Serverless Starter Warehouse. Live job definitions still depend on `/Shared/eaqi/notebooks` and `/Workspace/Shared/eaqi/spark/bronze/ingestion.py`.

The authenticated Workspace API confirmed that a Unity Catalog metastore is attached and that `eaqi_databricks_workspace` is the default catalog. Its default schema contains 16 tables (15 external Delta and 1 managed Delta), plus one managed `cams_staging` volume, five external locations and two storage credentials. The earlier ARM `isUcEnabled=false` property conflicts with this direct Workspace API result; UC is active in the workspace.

The AQI Gold publisher has had 17 consecutive failures; the latest failed because the 48-hour forecast gate found only 38 future hourly instants per governorate. A direct ADLS read confirmed the Gold manifest remains `publishing`, and the last successful consumer snapshot contained only 46 future hours per governorate rather than 48. The local Airflow source-ingestion task then failed on 11 hourly runs with `ModuleNotFoundError: No module named 'ml'`, caused by an unconditional optional-ML import in an Airflow image that intentionally excludes `ml`. The deployed notebook was exported and its normalized source matches local `scripts/publish_governorate_aqi_gold.py`. Full evidence is recorded in [EAQI_DATABRICKS_LIVE_AUDIT_2026-12-10.md](EAQI_DATABRICKS_LIVE_AUDIT_2026-12-10.md).

The workspace identity is a workspace admin but not an account admin. The local `EAQI-READONLY` profile name does not itself restrict permissions; the authenticated identity controls authorization.

## 4. Azure read-only inspection

Azure ARM and selected resource configuration were inspected read-only.

| Component | Observed result |
|---|---|
| Databricks workspace | Premium SKU, UAE North, provisioning state Succeeded |
| ADLS Gen2 | StorageV2, hierarchical namespace enabled, Standard_LRS, TLS 1.2 |
| ADLS public access | Blob public access disabled; public network access enabled |
| ADLS filesystems | bronze, silver, gold, checkpoints, research |
| Event Hubs namespace | Standard SKU, Active, TLS 1.2, public network access enabled |
| Event Hubs | air-quality, openaq-measurements, weather; each Active, 4 partitions, 1-day retention |
| Key Vault | Standard; soft-delete and purge protection enabled; public network access enabled; RBAC authorization disabled (access-policy model) |

### Corrections made to local IaC

The local Azure Bicep documentation and parameter constraints incorrectly stated that Event Hubs Standard does not support Kafka. That claim was corrected: Kafka protocol is supported on Standard, Premium and Dedicated tiers; Basic does not support Kafka.

The local template now permits Standard, Premium and Dedicated for the Event Hubs Kafka SKU. Premium remains the template default. No deployed Event Hubs SKU was changed.

### Unity Catalog status

A fresh Databricks Workspace API read confirmed an attached metastore and the EAQI default catalog. Unity Catalog is active in the workspace. The earlier ARM `isUcEnabled=false` response remains a metadata discrepancy and should not override the direct Workspace API result. Account-level metastore listing is unavailable to this identity because it is not an account admin; the workspace-level `metastores current` call succeeded.

### Network and quota notes

Storage, Event Hubs and Key Vault returned publicNetworkAccess=Enabled. Storage blob public access was disabled. This is a network exposure/configuration point to review, not evidence of anonymous data access.

The portal's reduced-default-compute-size warning remains unresolved. A valid current UAE North compute quota reading was not obtained. ARM provisioning success does not prove that a compute size is currently available or that a Databricks job can start.

The local Bicep defaults and declarations differ from the deployed resources: live ADLS has a research filesystem not declared by the current template; Bicep declares four Event Hubs (including silver-batch-notifications) with 3 partitions/7-day retention while live has three hubs with 4 partitions/1-day retention; Bicep defaults public networking off while live Storage/Event Hubs/Key Vault report it enabled; Bicep defaults Event Hubs to Premium while live is Standard. These are documented as drift, not reconciled automatically.

Azure resources, networking, identities, Key Vault permissions, storage, Event Hubs and Databricks were not modified. No Bicep deployment, Databricks job, SQL query, cluster, warehouse or paid compute was started.

## 5. ML and five-day forecast product status

The current product contract is:
- 27 governorates.
- Five rolling Cairo-local dates beginning tomorrow.
- Morning 06:00–12:00.
- Midday 12:00–18:00.
- Evening/Night 18:00–06:00 on the next local date.
- PM2.5 and PM10.
- Up to 810 records for a fully complete five-day batch.

A complete day requires 162 governorate-period-pollutant values. Missing dates/periods are not filled or represented as complete.

The repository now contains a five-day contract, forecast product validation, gated snapshot publication, monitoring logic, and a Streamlit page. The Streamlit page reads only a validated, separately approved Forecast Gold snapshot. It does not call research model artifacts directly.

Operational ML remains blocked:
- The NOAA GFS -> CAMS EAC4 emulator learns modeled reanalysis values, not independent station truth.
- Its five-day held-out slice did not beat the seasonal-governorate baseline on both MAE and RMSE for either pollutant.
- CAMS Global local panels cover only 24/48-hour leads in 26 of 27 governorates and have no verified provider-availability vintage rows.
- Current Open-Meteo evidence does not establish complete valid PM2.5 and PM10 forecast coverage for 27 governorates across all five days and all three periods.
- OpenAQ's latest strict station-label gate found zero eligible station labels.
- No operational Forecast Gold snapshot or daily inference schedule was present.
- Production-calibrated prediction intervals and a production SHAP artifact bundle were not present.
- No independent nationwide station validation has been established.

CHMESR and EEAA are not treated as prerequisites for continuing engineering, but the absence of those files does not turn CAMS/Open-Meteo modeled outputs into ground-station truth.

## 6. Repository organization and cleanup performed

New navigation documents:
- docs/PROJECT_MAP.md
- docs/reports/README.md (index of dated reports)
- ml/README.md
- infra/databricks/README.md
- scripts/README.md (index of top-level scripts)

Updated:
- README.md with navigation and current operational ML boundary.
- infra/azure/README.md with read-only Azure observations and Unity Catalog discrepancy.
- infra/azure/main.bicep and infra/azure/modules/platform.bicep with the corrected Event Hubs Kafka tier statement/allowed values.
- .gitignore to exclude generated catboost_info output.

The report index now covers 126 dated Markdown/JSON files, including the live Databricks audit, dataset closeout records, and the Airflow/AQI horizon follow-up evidence. The scripts index covers 225 top-level Python scripts after removing the obsolete one-off helper.

Cleanup removed only:
- .pytest_cache
- .ruff_cache
- catboost_info (copied to the external backup first)
- generated __pycache__ directories, including bytecode caches inside the preserved .venv directory
- scripts/add_capmas_geometry_diagnostic_report.py

The removed helper had invalid Python syntax, no repository references, and its intended diagnostic JSON and Markdown outputs already existed. Its pre-cleanup copy remains in the untracked-worktree backup ZIP.

No data files, Parquet snapshots, raw data, staging data, model artifacts, reports, archives, backups, .env files, Databricks configuration, .venv environment, checkpoints, or active Airflow/Databricks paths were deleted or moved.

No mass relocation of scripts or notebooks was attempted because paths are referenced from Airflow, Databricks Jobs, tests, reports and research run instructions.

## 7. Validation results

Final local verification after formatting:
- Full unit suite: **622 passed, 13 skipped**, 1 non-blocking Joblib Windows physical-core detection warning.
- Ruff lint on 15 active Airflow/ingestion/Spark/ML inference/monitoring/Streamlit files: passed.
- Ruff format check on those 15 active files: passed.
- Those 15 active files were formatted with Ruff.
- Azure Bicep compilation: passed.
- Docker Compose configuration validation: passed; no container was started.
- Git diff whitespace check: passed (Git emitted line-ending normalization warnings only).
- Relative Markdown links across seven main documentation files: zero broken links.

A full repository-wide Ruff scan still reports 45 style findings outside the reviewed active code set:
- 31 E401 multiple imports on one line.
- 13 F401 unused imports.
- 1 E731 assigned lambda.
They are concentrated in exploratory/research scripts under ml/evaluation and scripts, plus one ML unit test. The malformed helper that generated invalid-syntax findings was removed after backup. These remaining findings were not auto-fixed because those one-off research artifacts were not fully revalidated for behavior.

## 8. Actions explicitly not performed

- No Databricks Jobs were launched.
- No Azure resource was created, changed, deleted, or redeployed.
- No SQL query, cluster startup, warehouse startup, ML training, inference or Forecast Gold publication was run.
- No source API ingestion/backfill was triggered.
- No secrets, tokens, connection strings or credential values were read or displayed.
- No Git staging, commit, push, reset, clean or branch switch was performed.

## 9. Recommended next technical gate

Before any cloud or operational forecast deployment:
1. Diagnose the 48-hour AQI Gold failure: verify the effective Open-Meteo ingestion horizon and the Silver event-time tail; do not weaken the exact 48-hour coverage gate.
2. Confirm the AQI Gold manifest state and the age of the last successful consumer snapshot through an approved low-cost read path.
3. Verify Azure regional compute quota and the reason for the default compute-size reduction.
4. Validate source freshness, point-in-time availability and full 27 × 5 × 3 × 2 five-day PM forecast coverage without weakening data-quality gates.
5. Replace the research-only EAC4 emulator with a model that passes the five-day temporal backtest against appropriate baselines and independent labels before considering a separately approved inference schedule and Forecast Gold release.

This report records a repository and configuration review; it is not a production release approval.
