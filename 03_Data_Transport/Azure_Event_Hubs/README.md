# Azure Event Hubs

Cloud Kafka-compatible event transport provisioned through Azure and used by Airflow/Databricks workflows.

## Current implementation

- [infra/azure/](../../infra/azure/)
- [airflow/dags/eaqi_databricks_data_pipeline.py](../../airflow/dags/eaqi_databricks_data_pipeline.py)
- [ingestion/config/](../../ingestion/config/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
