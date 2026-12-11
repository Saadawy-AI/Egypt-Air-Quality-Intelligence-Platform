# Bronze

Local/development Bronze streaming. The current cloud Bronze Job uses a dedicated Workspace notebook; a legacy Spark Python Job references a Workspace Spark copy.

## Current implementation

- [04_Big_Data_Processing/Bronze/spark_bronze/](../../04_Big_Data_Processing/Bronze/spark_bronze/)
- [infra/databricks/jobs/bronze_serverless_incremental.json](../../12_Infrastructure_DevOps/Databricks/jobs/bronze_serverless_incremental.json)
- [infra/databricks/jobs/bronze_stream.json](../../12_Infrastructure_DevOps/Databricks/jobs/bronze_stream.json)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
