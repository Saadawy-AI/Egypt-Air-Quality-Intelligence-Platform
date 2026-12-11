# Data Contracts

Versioned dataset/forecast contracts, schemas and publication gates.

## Current implementation

- [ml/contracts/](../../ml/contracts/)
- [ingestion/processors/](../../ingestion/processors/)
- [spark/silver/](../../spark/silver/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
