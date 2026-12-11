# PostgreSQL Runtime Tests

These tests cover operational OLTP bootstrap and PostgreSQL-specific contracts. The analytical Star Schema remains in Databricks/Delta Lake, not PostgreSQL.

- test_schema_snapshot.py validates the operational OLTP schema.
- test_aqi_categories.py validates AQI category semantics.
- DWH separation contracts are covered under tests/unit/postgres/.

Do not apply historical SQL files under 12_Infrastructure_DevOps/PostgreSQL/migrations/legacy_archive or docs/architecture/erd as current DWH migrations.
