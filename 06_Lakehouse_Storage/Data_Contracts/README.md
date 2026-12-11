# Data Contracts

Versioned dataset/forecast contracts, schemas and publication gates.

## Current implementation

- [07_Machine_Learning/Datasets/contracts/](../../07_Machine_Learning/Datasets/contracts/)
- [ingestion/processors/](../../ingestion/processors/)
- [04_Big_Data_Processing/Silver/spark_silver/](../../04_Big_Data_Processing/Silver/spark_silver/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
