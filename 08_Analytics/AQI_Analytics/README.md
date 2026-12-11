# AQI Analytics

Hourly governorate AQI Gold product, quality gates and consumer snapshot.

## Current implementation

- [infra/databricks/jobs/aqi_gold_serverless.json](../../12_Infrastructure_DevOps/Databricks/jobs/aqi_gold_serverless.json)
- [05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py](../../05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py)
- [09_Consumption/Streamlit/pages/01_AQI_Monitoring.py](../../09_Consumption/Streamlit/pages/01_AQI_Monitoring.py)

## Compatibility boundary

The consumer page is maintained in the canonical 09_Consumption/Streamlit layer. Compose, Dockerfile and CI references are updated to that location.
