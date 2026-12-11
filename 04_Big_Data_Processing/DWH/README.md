# DWH

Local-first OpenAQ observation DWH prototype; it is not the live Databricks analytical warehouse.

## Current implementation

- [spark/dwh/](../../spark/dwh/)
- [docs/architecture/](../../docs/architecture/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
