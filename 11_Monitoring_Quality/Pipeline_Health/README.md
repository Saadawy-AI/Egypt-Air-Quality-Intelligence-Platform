# Pipeline Health

Airflow health DAG and read-only checks for services, Databricks Jobs and published snapshots.

## Current implementation

- [airflow/dags/eaqi_platform_health.py](../../airflow/dags/eaqi_platform_health.py)
- [airflow/dags/platform_health_checks.py](../../airflow/dags/platform_health_checks.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
