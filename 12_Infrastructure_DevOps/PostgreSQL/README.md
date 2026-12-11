# PostgreSQL Infrastructure — Operational OLTP Only

This directory contains the PostgreSQL operational database bootstrap, schema, forward migrations, audit utilities and preserved legacy schema material. It does not contain the analytical DWH.

## Active OLTP implementation

- oltp/schema.sql: canonical operational schema for egypt_air_operations.
- init/01-create-databases.sh: creates only the operations_app role and egypt_air_operations database.
- migrations/: active forward-only OLTP migrations and runner.
- requirements.txt: dependencies for repository maintenance/runtime tools.
- audits/: read-only source/partition audit scripts.

## Preserved legacy material

- schemas/archive/: retired combined PostgreSQL schema snapshots.
- migrations/legacy_archive/: historical migrations, including destructive cutover SQL. Never run these as current migrations.

## Data ownership boundary

PostgreSQL is operational OLTP only. It stores service registry/telemetry, control-action audit, operational anomaly/notification lifecycle and the OLTP migration ledger. It does not store analytical dimensions, observation facts, AQI Gold, forecasts or ML features. The active DWH is Databricks Serverless + PySpark + Delta Lake on ADLS Gen2, governed by Unity Catalog. The OLAP PostgreSQL design was retired; see docs/architecture/OLTP_OLAP_SEPARATION.md for the superseded design record and docs/architecture/OLTP_OPERATIONS_DASHBOARD.md for the current OLTP architecture.

No database was connected, mutated, restarted or migrated as part of this repository path change.
