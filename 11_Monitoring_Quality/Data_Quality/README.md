# Data Quality

Provider/source checks, schema and business-contract tests.

## Current implementation

- [ingestion/processors/](../../ingestion/processors/)
- [testing/unit/](../../testing/unit/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
