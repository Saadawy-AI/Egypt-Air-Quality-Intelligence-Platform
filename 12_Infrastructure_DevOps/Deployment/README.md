# Deployment

Operational scripts and deployment/audit guidance. Review side effects before execution.

## Current implementation

- [scripts/](../../scripts/)
- [docs/operations/](../../docs/operations/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
