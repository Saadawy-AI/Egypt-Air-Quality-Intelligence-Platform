# Airflow

DAGs for source publishing, Databricks Job sequencing, snapshot validation and read-only platform health.

## Current implementation

- [dags/](dags/)
- [config/](config/)
- [docker-compose.yml](../../docker-compose.yml)

## Compatibility boundary

The DAGs, orchestration requirements and configuration notes are physically maintained beside this README. Compose host mounts and the Airflow Dockerfile COPY sources point here; container destinations remain /opt/airflow/dags and /opt/airflow/logs.
