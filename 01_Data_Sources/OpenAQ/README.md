# OpenAQ

OpenAQ station observations, API client, pipeline and publisher.

## Current implementation

- [ingestion/openaq/](../../ingestion/openaq/)
- [ingestion/sources/catalog.json](../../ingestion/sources/catalog.json)
- [07_Machine_Learning/Evaluation/openaq_sensor_readiness.py](../../07_Machine_Learning/Evaluation/openaq_sensor_readiness.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
