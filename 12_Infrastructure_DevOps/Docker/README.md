# Docker

Dockerfiles and Compose configurations. Compose stays at repository root because it binds multiple paths.

## Current implementation

- [infra/docker/](../../infra/docker/)
- [docker-compose.yml](../../docker-compose.yml)
- [docker-compose.devtools.yml](../../docker-compose.devtools.yml)
- [docker-compose.spark-test.yml](../../docker-compose.spark-test.yml)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
