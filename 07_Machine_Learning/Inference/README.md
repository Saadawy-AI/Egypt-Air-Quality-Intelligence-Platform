# Inference

Forecast product validation, inference adapters and gated snapshot publication.

## Current implementation

- [ml/inference/](../../ml/inference/)
- [ml/monitoring/](../../ml/monitoring/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
