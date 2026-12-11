# AQI Analytics

Hourly governorate AQI Gold product, quality gates and consumer snapshot.

## Current implementation

- [infra/databricks/jobs/aqi_gold_serverless.json](../../infra/databricks/jobs/aqi_gold_serverless.json)
- [airflow/dags/eaqi_databricks_data_pipeline.py](../../airflow/dags/eaqi_databricks_data_pipeline.py)
- [streamlit/pages/01_AQI_Monitoring.py](../../streamlit/pages/01_AQI_Monitoring.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
