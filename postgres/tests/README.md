# PostgreSQL Runtime Tests

PostgreSQL is used only for operational OLTP and Airflow metadata. There is no PostgreSQL OLAP database, analytical schema, Gold loader, or DWH fact store.

The operational bootstrap is defined by:

- postgres/oltp/schema.sql
- postgres/init/01-create-databases.sh

## Runtime scope

The OLTP schema contains operational service status, control-action audit, notification recipients/preferences/events/deliveries, and the migration ledger. It does not contain analytical dimensions, facts, rankings, model outputs, or Gold batch reconciliation tables.

The analytical Star Schema is published separately by Databricks Serverless using PySpark DataFrame transformations and Delta Lake on ADLS Gen2. Unity Catalog governs the external Delta tables.

## Tests

- test_schema_snapshot.py verifies that the OLTP bootstrap contains only operational tables and no PostgreSQL warehouse artifacts.
- The DWH architecture and published Delta snapshot contract are tested under testing/unit/postgres/test_database_separation_contract.py.

Do not apply historical SQL files under postgres/migrations/legacy_archive or docs/architecture/erd as current DWH migrations.
