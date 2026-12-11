# OLTP Operations Database

Canonical bootstrap: 12_Infrastructure_DevOps/PostgreSQL/oltp/schema.sql
Database name: egypt_air_operations
PostgreSQL service: postgres
Application role: operations_app

## Ownership boundary

This database stores operational state only:

- Platform service registry, health history, and control-action audit.
- Operational anomaly/notification history.
- Notification recipients, preferences, event queue, delivery state, and delivery attempts.
- Operational migration ledger.

It does not own analytical dimensions, observation facts, monthly aggregates, rankings, ML features, forecasts, or analytical views. The active DWH is Azure Databricks Serverless + PySpark, persisted as Delta Lake on ADLS Gen2 and governed by Unity Catalog.

There is no PostgreSQL OLAP database, PostgreSQL Gold loader, or cross-database warehouse registry.

## Credentials

Generate the ignored local credential file before starting the stack:

python scripts/create_oltp_env.py

This creates .env.oltp with an independent operations_app password. Never commit or print that file.

## Bootstrap

On a new PostgreSQL volume, 12_Infrastructure_DevOps/PostgreSQL/init/01-create-databases.sh creates only egypt_air_operations owned by operations_app, then applies this schema. It does not create an Airflow role or metadata database. Airflow metadata is hosted by the independent airflow-meta-postgres service, with its own named volume, credentials and private network.

The legacy airquality combined database is not created on clean installs. Existing OLTP volumes may still contain an unused legacy airflow database/role from an older bootstrap; cleanup requires a separate reviewed migration.

## Runtime access

- Notification worker: OLTP only.
- Platform collector: OLTP only.
- streamlit-operations: operational status and notification management, OLTP-only credentials/network.
- streamlit: Analytics dashboard, reads a validated snapshot exported from Delta Gold; it does not connect to PostgreSQL.
- Airflow: connects only to its dedicated airflow-meta-postgres metadata database.

The OLTP Docker network is internal and PostgreSQL has no published host port. Only explicitly authorized client services join postgres-private.

## Operations dashboard

The separate Streamlit Operations application is served at `http://localhost:18502`. It connects to this database through the internal `postgres-private` network using the operations application role. It provides:

- Service inventory, latest Docker state, freshness, restart count, CPU and memory history.
- Historical anomaly records and reasoned suppression.
- Notification event resolution, delivery queue state and attempt history.
- Per-recipient Telegram category/severity/cooldown preferences.
- Read-only Airflow DAG/run monitoring through the authenticated Airflow API.
- PostgreSQL diagnostics, applied migration list, table statistics and control-action audit.

The dashboard intentionally has no Docker control API access. Queueing a Telegram test event requires explicit confirmation in the UI because configured worker credentials may send an external message.

Operational telemetry is collected by `10_Notifications/notifications/platform_collector.py` through the restricted Docker socket proxy. The collector samples only enabled `service_registry` records and now records a missing-container state instead of leaving stale last-known state indefinitely.

See [OLTP Operations Dashboard architecture](../../../docs/architecture/OLTP_OPERATIONS_DASHBOARD.md).

## Backup and restore

A pre-change custom-format backup was captured and verified on 2026-12-11 at:

`backups/oltp_completion_20261211/egypt_air_operations_before.dump`

For a fresh backup, run `pg_dump -Fc` against `egypt_air_operations` from the PostgreSQL container and store the output under a dated, access-controlled backup directory. Inspect the archive with `pg_restore -l` before treating it as a valid recovery artifact. Restore only to a reviewed target database; never overwrite the live operations database as an exploratory test.
