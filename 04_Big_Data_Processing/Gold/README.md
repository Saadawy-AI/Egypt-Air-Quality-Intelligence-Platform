# Gold

Databricks Gold publishers and product-specific AQI/monthly aggregations.

## Current implementation

- [infra/databricks/jobs/aqi_gold_serverless.json](../../12_Infrastructure_DevOps/Databricks/jobs/aqi_gold_serverless.json)
- [infra/databricks/jobs/gold_aggregation.json](../../12_Infrastructure_DevOps/Databricks/jobs/gold_aggregation.json)
- [05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py](../../05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
