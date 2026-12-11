# Source Adapters

Source catalog, configuration, normalization, schema validation and provider adapters.

## Current implementation

- [ingestion/sources/](../../ingestion/sources/)
- [ingestion/config/](../../ingestion/config/)
- [ingestion/processors/](../../ingestion/processors/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
