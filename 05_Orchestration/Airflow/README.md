# Airflow

DAGs for source publishing, Databricks Job sequencing, snapshot validation and read-only platform health.

## Current implementation

- [airflow/dags/](../../airflow/dags/)
- [airflow/config/](../../airflow/config/)
- [docker-compose.yml](../../docker-compose.yml)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
