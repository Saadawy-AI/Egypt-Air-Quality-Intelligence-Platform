# Analytics Data

AQI/monthly analytics Gold tables and locally exported validated consumer snapshots.

## Current implementation

- [Hourly AQI Gold publisher](../../04_Big_Data_Processing/Gold/AQI/)
- [Monthly Gold publisher](../../04_Big_Data_Processing/Gold/Monthly/)
- [AQI analytics snapshot exporter](../../08_Analytics/AQI_Analytics/)
- [Databricks AQI Gold Job definition](../../12_Infrastructure_DevOps/Databricks/jobs/aqi_gold_serverless.json)
- [Airflow data-pipeline DAG](../../05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py)

## Runtime data

Exported consumer snapshots are generated at runtime and are intentionally excluded from Git. The local data/analytics/ path may not exist until a snapshot is exported.
