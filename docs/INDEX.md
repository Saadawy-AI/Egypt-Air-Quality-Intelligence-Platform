# Documentation Index

Use this index as the entry point for the active architecture, implementation guidance, operations, and acceptance evidence.

## Current architecture and DWH

- [Approved target architecture and component placement](architecture/TARGET_ARCHITECTURE_APPROVED_2026-12-07.md)
- [DWH implementation decision (2026-12-08)](architecture/DWH_IMPLEMENTATION_DECISION_2026-12-08.md) — Databricks Serverless, PySpark, Delta Lake, Unity Catalog
- [Active Gold domain contract](architecture/GOLD_DOMAIN_CONTRACT_2026-12-08.md)
- [Monthly governorate PM2.5 Star Schema](architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md)
- [Machine-readable Gold contract](architecture/gold_domain_contract_v1.yaml)
- [DWH architecture ERD index](architecture/erd/README.md)
- [Broker transport: Kafka / Event Hubs](architecture/BROKER_TRANSPORT_2026-12-07.md)
- [Gate 0 closure decision register](architecture/GATE0_CLOSURE_DECISION_REGISTER_2026-12-08.md) — scope, owner decisions and remaining platform gates
- [OpenAQ and CAPMAS source-data rights review](architecture/dwh/SOURCE_DATA_RIGHTS_REVIEW_2026-12-08.md)

## Historical and superseded architecture records

- [Retired PostgreSQL OLAP separation design (superseded 2026-12-08)](architecture/OLTP_OLAP_SEPARATION.md)
- [Historical full-project PostgreSQL OLAP audit](architecture/OLTP_OLAP_FULL_PROJECT_AUDIT_2026-12-05.md)
- [Historical Airflow process-isolation proposal (superseded)](architecture/AIRFLOW_PROCESS_ISOLATION_DESIGN_2026-12-05.md)
- [Historical Airflow Celery cutover record](architecture/AIRFLOW_CELERY_PRODUCTION_CUTOVER_2026-12-06.md)
- [Forecasting implementation gap and required production workflow](architecture/FORECASTING_IMPLEMENTATION_GAP.md)
- [Forecast provider vintage and ingestion semantics audit](architecture/FORECAST_PROVIDER_VINTAGE_AUDIT_2026-12-05.md)
- [Historical database schema and Silver logical flow](architecture/DATABASE_SCHEMA_AND_ERD.md)
- [Azure streaming architecture decision](architecture/AZURE_STREAMING_ARCHITECTURE_DECISION_2026-11-24.md)

## Guides

- [Platform guide](guides/PLATFORM_GUIDE.md)
- [Cloudflare R2 backup setup](guides/R2_BACKUP_SETUP.md)

## Operations

- [Legacy-to-V2 repository and local runtime cutover (2026-12-11)](operations/LEGACY_TO_V2_CUTOVER_2026-12-11.md)
- [Direct Spark-to-Azure Bronze ingestion implementation (2026-12-08)](operations/DIRECT_AZURE_BRONZE_INGESTION_IMPLEMENTATION_2026-12-08.md)
- [Local hardening and Azure readiness gate (2026-12-07)](operations/LOCAL_HARDENING_AND_CLOUD_READINESS_2026-12-07.md)
- [Databricks orchestration runbook](operations/DATABRICKS_ORCHESTRATION.md)
- [Database migration and schema bootstrap](operations/DATABASE_MIGRATIONS.md)
- [Active OLTP operations database and Streamlit dashboard architecture](architecture/OLTP_OPERATIONS_DASHBOARD.md)
- [Current Airflow LocalExecutor orchestration architecture](operations/AIRFLOW_ORCHESTRATION_2026-11-25.md)
- [Operations, recovery and backup runbook](operations/OPERATIONS_RECOVERY_AND_BACKUP_RUNBOOK.md)
- [Security and recovery remediation](operations/SECURITY_AND_RECOVERY_REMEDIATION_2026-11-24.md)

## Reports and acceptance evidence

- [OLTP implementation closeout and dashboard validation (2026-12-11)](reports/OLTP_IMPLEMENTATION_CLOSEOUT_2026-12-11.md)
- [Implementation remediation and live verification (2026-12-09)](reports/IMPLEMENTATION_REMEDIATION_2026-12-09.md)
- [Local platform remediation audit](reports/LOCAL_PLATFORM_REMEDIATION_2026-12-08.md)
- [Master architecture audit](reports/MASTER_ARCHITECTURE_AUDIT_2026-12-08.md)
- [P0 remediation status](reports/P0_REMEDIATION_STATUS_2026-12-08.md)
- [OpenAQ Silver schema union probe](reports/OPENAQ_SILVER_SCHEMA_UNION_PROBE_2026-12-08.md)
- [Azure readiness review](reports/AZURE_READINESS_REVIEW_2026-11-25.md)
- [Azure remaining gates](reports/AZURE_REMAINING_GATES_2026-11-24.md)
- [Local infrastructure readiness audit](reports/LOCAL_INFRASTRUCTURE_READINESS_AUDIT_2026-11-24.md)
- [Pipeline soak acceptance](reports/PIPELINE_SOAK_ACCEPTANCE_2026-11-24.md)
- [Git history cleanup record](reports/GIT_HISTORY_CLEANUP_2026-11-24.md)

## Infrastructure

- [Azure Bicep and deployment guardrails](../12_Infrastructure_DevOps/Azure/README.md)
