> **SUPERSEDED — 2026-12-08:** This document describes the retired PostgreSQL OLAP design.
> The PostgreSQL OLAP database, schema, loaders, status API, service, volumes, and network
> have been removed. The active DWH is Databricks Serverless + PySpark + Delta Lake on ADLS Gen2,
> governed by Unity Catalog. PostgreSQL remains for operational OLTP and separate Airflow metadata.
> See README.md and docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md.

# OLTP / OLAP Separation — Architecture and Cutover Record

## 1. Non-negotiable database boundary

The platform runs two independent PostgreSQL server instances with separate persistent volumes, database names, application roles, and internal Docker networks.

| Boundary | OLTP | OLAP |
|---|---|---|
| Compose service | `postgres` | `postgres-olap` |
| Database | `egypt_air_operations` | `egypt_air_warehouse` |
| Application role | `operations_app` | `warehouse_app` |
| Persistent volume | `postgres_data` | `olap_postgres_data` |
| Network | `postgres-private` (internal) | `olap-private` (internal) |
| Host exposure | No published host port | No published host port |
| Canonical schema | `postgres/oltp/schema.sql` | `postgres/olap/schema.sql` |

No cross-database foreign keys are allowed. Database-local surrogate keys must never be joined across the boundary. The handoff uses stable natural codes, the Gold batch ID, explicit APIs/pipelines, and reconciliation records.

## 2. Table ownership

### OLTP — `egypt_air_operations`

Operational state only:

- `processed_gold_batches`: ingestion status, retries, source path, OLAP commit timestamp, loaded row count, and reconciliation outcome.
- `service_registry`, `service_status_events`, `control_action_audit`: service control and platform health.
- `anomaly_alerts`: alert lifecycle and alert context using natural source/governorate/metric codes.
- `notification_recipients`, `notification_preferences`, `notification_events`, `notification_deliveries`, `notification_delivery_attempts`: delivery state and retries.
- `platform_migrations`: operational schema migration ledger.

OLTP must not contain analytical dimensions, observation facts, model estimates, forecasts, model training/evaluation tables, or analytics views.

### OLAP — `egypt_air_warehouse`

Analytical data only:

- `core`: conformed dimensions, air-quality observation/aggregate/model facts, and the committed source-batch registry.
- `weather`: weather model outputs and weather analytical facts.
- `forecasting`: provider forecasts, platform forecasts, forecast runs, and verification.
- `ml`: model versions, training runs, dataset snapshots, features, evaluations, metrics, and artifacts.
- `analytics`: read-optimized views.

OLAP must not own service health, control actions, notification delivery state, alert delivery retries, or operational batch retry state.

Bronze/Silver/Gold remain data-lake layers outside both PostgreSQL databases.

## 3. Application access matrix

| Component | OLTP | OLAP | Reason |
|---|---:|---:|---|
| Gold loader | Write | Write | OLTP processing ledger; OLAP facts and idempotency registry |
| Anomaly detector | Write | Read | Read analytical observations; persist alert events |
| Notification worker | Read/write | No access | Delivery queue, preferences, retry history |
| Platform collector | Read/write | No access | Service registry and health events |
| ML trainer / evaluator | No access | Read/write | Training datasets, registry, metrics, artifacts |
| Streamlit analytics | No access | Read | Dedicated analytics container, OLAP-only credentials/network |
| Streamlit operations | Read/write | No access | Dedicated operations container, OLTP-only credentials/network |
| Airflow platform / monitoring DAGs | Metadata + operations | No direct access | Operational orchestration and health checks remain OLTP-scoped |
| Airflow ML workflow | Metadata + operations | Selected pipeline access | Explicit ML registry pipeline; no OLTP analytical queries or OLAP operational writes |
| Backup DAG | Backup | Backup | Separate pg_dump per database; backup-only bridge |

Ordinary application services receive only their assigned database credentials and network memberships. The PostgreSQL servers are not attached to the general Compose network and expose no host ports. The analytics Streamlit container is attached only to OLAP; the operations Streamlit container is attached only to OLTP. The ML trainer and `airflow-worker-olap` are OLAP-only; notification, platform collector, and `airflow-worker-operations` are OLTP-only. The Airflow common anchor contains no OLTP/OLAP credentials or business-database networks; database access is granted per worker service. The backup worker is the sole Airflow worker intentionally attached to both database networks and receives both credential sets because it creates independent dumps of both databases. The Gold loader and anomaly detector are also explicit, narrowly scoped pipeline bridges: the loader writes the OLTP processing ledger and OLAP facts/registry, while the detector reads OLAP and writes OLTP alert lifecycle records. These bridges are not shared application access: each is a named service with explicit dual-database configuration. Operational Airflow platform and monitoring DAGs use OLTP only; the ML registry workflow uses the dedicated OLAP helper and OLAP worker queue. Network-boundary probes from the operations worker to OLAP and from the OLAP worker to OLTP both fail to resolve the opposite database service, confirming that the worker networks are isolated.

The user-facing endpoints are `http://localhost:18501` for Analytics/ML (OLAP only) and `http://localhost:18502` for Platform Operations (OLTP only). The analytics image contains only the ML page; the operations image contains only the operations page.

## 4. Gold-to-warehouse handoff

1. Spark Gold writes immutable Parquet batches to the data lake.
2. The loader reads a committed Gold batch.
3. OLTP records `processing` state in `processed_gold_batches`.
4. OLAP writes facts and `core.source_batch_registry` in one warehouse transaction.
5. The loader reconciles input rows into four routed fact categories plus unmapped skip categories.
6. OLTP records `olap_committed_at`, `olap_row_count`, category counts, and `reconciliation_status`.
7. If the process stops after the OLAP commit, the warehouse registry makes the retry idempotent and the OLTP ledger is repaired from that registry.

The two PostgreSQL databases do not participate in a distributed transaction. The OLAP registry is the commit authority for analytical batch ingestion; the OLTP ledger is the operational status record.

## 5. Credentials and bootstrap

- `python scripts/create_oltp_env.py` creates ignored `.env.oltp` credentials.
- `python scripts/create_olap_env.py` creates ignored `.env.olap` credentials.
- `postgres/init/01-create-databases.sh` creates the Airflow metadata database and `egypt_air_operations` on a fresh OLTP volume.
- `postgres/oltp/schema.sql` bootstraps operational tables.
- `postgres/olap/schema.sql` and `seed_dimensions.sql` bootstrap the warehouse.
- Active OLTP migrations are isolated from historical combined-database migrations.

Never commit environment files or display their values.

## 6. Legacy cutover and data preservation

The former `airquality` database contains a combined legacy schema. It is not the target architecture and must not be used by application services.

Legacy schema dumps and migrations are retained under:
- `postgres/schemas/archive/`
- `postgres/migrations/legacy_archive/`

The destructive same-database migration that drops legacy analytical tables is archived and is not part of the active migration runner. The old database is retained until its operational data has been migrated and the DWH has been reconciled; do not delete it as part of routine deployment.

## 7. Validation requirements

A cutover is complete only after all checks pass:

- Compose config validates and the OLTP/OLAP networks remain isolated.
- Each database bootstraps independently from its canonical schema.
- OLTP contains only operational tables; OLAP contains only analytical tables.
- Application roles can access only their assigned database.
- The Gold loader processes real batches and writes facts only to OLAP.
- OLTP and OLAP batch counts reconcile, including explicitly skipped unmapped rows.
- Anomaly detection reads OLAP and writes OLTP.
- Notification worker and platform collector operate against OLTP only.
- ML training and evaluation operate against OLAP only.
- Streamlit pages and Airflow DAGs use the intended database; operational platform/monitoring DAGs must not query OLAP directly, and only named pipeline/backup workflows may bridge the boundary.
- Backup DAG creates separate OLTP and OLAP dumps and verifies non-empty artifacts.
- Full unit, static, schema-runtime, and end-to-end tests pass.

## 8. Current implementation status

Current implementation snapshot (11 December 2026):

- The active Compose stack has one PostgreSQL business database for OLTP, `egypt_air_operations`, plus a separate `airflow-meta-postgres` instance for Airflow metadata. There is no active PostgreSQL OLAP database; the analytical warehouse is Databricks Delta Lake on ADLS Gen2.
- The live OLTP database contains 10 public tables, including `platform_migrations`, and 6 foreign-key relationships. The active role `operations_app` is a non-superuser without CREATEDB or CREATEROLE.
- The OLTP collector and worker use the OLTP network/credentials only. Streamlit Analytics consumes validated Delta Gold snapshots; Streamlit Operations uses OLTP and the authenticated Airflow API in a separate container.
- The OLTP Operations Dashboard is served at `http://localhost:18502` and exposes service telemetry, anomaly records, notification lifecycle/deliveries, Airflow DAG/run visibility, database diagnostics, table statistics and control-action audit.
- The current service registry has 15 enabled long-running Compose services and 9 disabled optional/retired historical entries. The collector records an explicit `missing` state when an enabled service is absent from Docker inventory, instead of leaving a stale green sample.
- The 11 December migration `20261211_005_reconcile_oltp_registry_and_dashboard_indexes` adds five workload indexes and reconciles the expected service inventory without dropping tables or historical rows.
- Backup artifacts were created both before and after the OLTP hardening pass under `backups/oltp_completion_20261211/`; both custom-format dumps were successfully inspected using `pg_restore -l`.

The former combined `airquality` database remains preserved and is not used by active application services. Historical operational-data migration from that legacy database has not yet been certified. Local OLTP/dashboard validation does not certify Azure readiness or close the independent forecast and production-load acceptance gates.
