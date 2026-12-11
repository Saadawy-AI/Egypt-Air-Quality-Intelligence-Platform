> **SUPERSEDED — 2026-12-08:** This is a historical audit/runbook for the former PostgreSQL OLAP architecture. PostgreSQL OLAP has been removed. The active DWH is Databricks Serverless + PySpark + Delta Lake on ADLS Gen2 + Unity Catalog. See README.md and docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md.

# Full-Project OLTP / OLAP Separation Audit
Date: 2026-12-05

## Approved target

- OLTP database: `egypt_air_operations` on its own PostgreSQL server, volume and internal network.
- OLAP database: `egypt_air_warehouse` on a different PostgreSQL server, volume and internal network.
- OLTP owns operational state, service monitoring, batch processing status, reconciliation workflow, notifications and alert lifecycle.
- OLAP owns analytical dimensions/facts, weather and air-quality analytics, forecasting, ML training/evaluation metadata and analytics views.
- No cross-database foreign keys, cross-server surrogate-key joins, or direct application coupling. Any required handoff must be an explicit API or data pipeline using stable natural identifiers and reconciliation.

## Project-wide findings

### Database and schema ownership

- The Compose stack provisions two independent PostgreSQL 16 services: `postgres` and `postgres-olap`.
- Persistent volumes are separate: `postgres_data` and `olap_postgres_data`.
- Both servers have internal-only networks and no published PostgreSQL host ports.
- Canonical DDL is split into `postgres/oltp/schema.sql` and `postgres/olap/schema.sql`.
- OLTP migrations are under `postgres/migrations`; OLAP migrations are under `postgres/olap/migrations`.
- OLTP's 11 operational tables are not analytical fact/dimension tables.
- OLAP contains 37 analytical table relations and 15 analytics views; operational event, service-control, notification-delivery and retry tables are absent.
- Application roles are server-local: `operations_app` exists on OLTP only; `warehouse_app` exists on OLAP only.
- No cross-database foreign keys are used. Gold handoff uses the batch natural ID and a warehouse-side committed-batch registry.

### Application and service ownership

| Component | Database access | Boundary classification |
|---|---|---|
| Analytics/ML Streamlit | OLAP only | Analytics consumer |
| Platform Operations Streamlit | OLTP only | Operations consumer |
| ML trainer | OLAP only | Analytics workload |
| Notification worker | OLTP only | Operations workload |
| Platform collector | OLTP only | Operations workload |
| OLTP migrations | OLTP only | Operations schema lifecycle |
| OLAP bootstrap/migrations | OLAP only | Warehouse schema lifecycle |
| Gold loader | OLTP + OLAP | Explicit batch ETL bridge |
| Anomaly detector | OLAP read + OLTP write | Explicit analytics-to-alert pipeline |
| Airflow platform/monitoring DAGs | OLTP only at task level | Operational orchestration |
| Airflow ML/backup workflows | Selected OLAP pipeline/backup access plus Airflow metadata | Explicit orchestration/backup bridge |

The Gold loader, anomaly detector, Airflow ML workflow and backup workflow are intentional boundary bridges, not shared operational/analytical databases. They must remain narrowly scoped; they must not create cross-database foreign keys or move OLTP tables into OLAP / OLAP tables into OLTP. The operational DAG code paths no longer use OLAP, but production Airflow process-level credential isolation is not yet complete: its shared Compose anchor still injects both credential sets and joins both private database networks. A live inspection confirmed that the production API server has both OLTP and OLAP connection variables and both private networks. A separate opt-in Celery staging overlay has been created and its independent metadata database, Redis broker and Airflow control-plane services have been initialized; queued-task execution and production cutover remain pending.

## Changes made in this pass

1. Removed OLAP database queries from `egypt_air_quality_platform.py`. Its preflight now verifies the OLTP database identity only; its health summary reads only the OLTP batch ledger.
2. Removed OLAP database queries from `egypt_air_quality_monitoring.py`. Operational monitoring now checks only OLTP's processing ledger. Warehouse freshness belongs to the warehouse-side pipeline/service, not the operational DAG.
3. Removed the OLAP connection factory from the general `platform_common.py` module.
4. Added `olap_pipeline_common.py` as an explicitly named OLAP pipeline connector. It validates the expected warehouse database identity and is imported only by the ML registry DAG.
5. Updated database separation contract tests to enforce that platform/monitoring DAGs do not query OLAP and that OLAP connection access is isolated in the explicit pipeline helper.
6. Expanded `scripts/verify_db_separation.py` to check that application roles are not superusers/role administrators and that neither server has dblink/postgres_fdw extensions or foreign database objects.

## Validation performed

- Separation contract, Gold loader schema and schema snapshot tests: 13 passed.
- Python compilation for all changed Airflow modules and the verifier: passed.
- `docker compose config -q`: passed.
- Live expanded database separation verification re-run: all 18 checks passed, including application-role privilege flags, absence of `dblink` / `postgres_fdw`, and zero foreign servers/tables; 11 OLTP operational tables, 37 OLAP analytical table relations and 15 analytics views.
- Staged Celery Compose overlay validation: `docker compose ... config -q` passed.
- Staged Airflow isolation contract tests: 6 passed; existing database separation contract tests: 6 passed.
- Staged metadata PostgreSQL migration and admin-user initialization completed; staged Redis and Airflow API/scheduler/DAG-processor/triggerer containers started.
- Celery task execution is not yet verified: after staged control-plane startup, Docker Desktop's backend began returning HTTP 500 for Engine API requests; its log reports `no route to host` to `192.168.65.7:2376`. No queue worker was started, and Docker Desktop/WSL was not restarted because the existing Kafka, Spark and database workloads were active.
- Python compilation and `git diff --check`: passed (Git emitted line-ending normalization warnings only).

## Remaining boundaries / deployment gates

1. Rebuild/recreate Airflow containers so the updated DAG modules are loaded; this pass did not restart live services.
2. Complete process-level Airflow isolation. The opt-in staged CeleryExecutor overlay and isolated metadata/Redis/control-plane are prepared, but its workers have not passed queued-task tests and production still runs LocalExecutor with both business credential sets and both private DB networks. Resolve the Docker Engine HTTP 500 inspection error, execute the operations/OLAP/backup smoke tasks, migrate metadata with a verified backup/restore, update backup metadata-dump settings and task queues, then cut over in a maintenance window. Do not remove `.env.olap` or `olap-private` from production Airflow until all queue and rollback gates pass. See `AIRFLOW_PROCESS_ISOLATION_DESIGN_2026-12-05.md`.
3. Keep the OLTP and OLAP bootstrap/migration runners independent in deployment automation and Azure.
4. Keep the bridge services explicit and documented. Do not let ordinary Streamlit pages, notification workers or collectors acquire both credential sets.
5. Separate Azure PostgreSQL servers, private networking, Key Vault secrets and backup/restore policies at deployment time; local Compose separation does not itself provision Azure.
6. Preserve the legacy combined `airquality` database until operational history migration and reconciliation are formally accepted. Do not drop it as part of this separation work.

## Safety / change control

No source-transport files were changed during that historical audit.
