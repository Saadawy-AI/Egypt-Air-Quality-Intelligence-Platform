# CAMS

CAMS Global access through Open-Meteo and separate CAMS EAC4 analytics/research workflows.

## Current implementation

- [ingestion/open_meteo_air_quality/](../../ingestion/open_meteo_air_quality/)
- [infra/databricks/jobs/cams_analytics_silver.json](../../12_Infrastructure_DevOps/Databricks/jobs/cams_analytics_silver.json)
- [docs/architecture/](../../docs/architecture/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
