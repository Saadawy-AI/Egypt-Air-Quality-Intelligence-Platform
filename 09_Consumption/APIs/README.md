# APIs

Internal allowlisted platform operations API; its Docker build context remains control_api/.

## Current implementation

- [control_api/](../../control_api/)
- [docker-compose.yml](../../docker-compose.yml)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
