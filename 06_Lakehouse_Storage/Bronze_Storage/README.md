# Bronze Storage

Raw/landed Delta and local Bronze development data; runtime files are not committed.

## Current implementation

- [data/bronze/](../../data/bronze/)
- [spark/lake_paths.py](../../spark/lake_paths.py)
- [infra/azure/](../../infra/azure/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
