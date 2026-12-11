# Logging

Application and pipeline logging configuration. Generated runtime logs stay outside version control.

## Current implementation

- [ingestion/utils/logger.py](../../ingestion/utils/logger.py)
- [airflow/logs/](../../05_Orchestration/Airflow/logs/)
- [logs/](../../logs/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
