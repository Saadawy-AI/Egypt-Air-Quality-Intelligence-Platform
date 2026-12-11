# Security

Shared TLS/SASL configuration. Credentials stay in ignored environment files or managed identity.

## Current implementation

- [ingestion/config/kafka_security.py](../../ingestion/config/kafka_security.py)
- [spark/kafka_security.py](../../spark/kafka_security.py)
- [docker-compose.yml](../../docker-compose.yml)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
