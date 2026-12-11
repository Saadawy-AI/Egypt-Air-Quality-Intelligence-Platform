# Silver

Local/development Silver and the shared module imported by the current cloud Silver notebook. Preserve checkpoint and deduplication-key compatibility.

## Current implementation

- [04_Big_Data_Processing/Silver/spark_silver/](../../04_Big_Data_Processing/Silver/spark_silver/)
- [infra/databricks/jobs/silver_serverless_incremental.json](../../12_Infrastructure_DevOps/Databricks/jobs/silver_serverless_incremental.json)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
