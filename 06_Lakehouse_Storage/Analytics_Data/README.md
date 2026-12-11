# Analytics Data

AQI/monthly analytics Gold tables and locally exported validated consumer snapshots.

## Current implementation

- [data/analytics/](../../data/analytics/)
- [infra/databricks/jobs/aqi_gold_serverless.json](../../12_Infrastructure_DevOps/Databricks/jobs/aqi_gold_serverless.json)
- [05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py](../../05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
