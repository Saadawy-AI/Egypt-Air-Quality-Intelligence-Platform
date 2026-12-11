# Aggregations

Monthly PM2.5, CAMS EAC4 and cross-source aggregations with distinct grains/contracts.

## Current implementation

- [infra/databricks/jobs/](../../infra/databricks/jobs/)
- [streamlit/pages/03_Cross_Source_Analytics.py](../../streamlit/pages/03_Cross_Source_Analytics.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
