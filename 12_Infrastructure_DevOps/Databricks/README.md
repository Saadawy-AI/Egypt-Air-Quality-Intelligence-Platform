# Databricks

Local Databricks Jobs API JSON definitions and Workspace notes; not a complete live Workspace export.

## Current implementation

- [infra/databricks/](../../infra/databricks/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
