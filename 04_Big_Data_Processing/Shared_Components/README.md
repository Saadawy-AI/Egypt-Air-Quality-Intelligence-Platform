# Shared Components

Spark lake paths, storage adapters and security modules used by Docker; selected copies also exist in the Databricks Workspace.

## Current implementation

- [spark/lake_paths.py](../../spark/lake_paths.py)
- [spark/storage.py](../../spark/storage.py)
- [spark/kafka_security.py](../../spark/kafka_security.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
