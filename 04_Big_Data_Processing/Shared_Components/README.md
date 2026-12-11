# Shared Components

Spark lake paths, storage adapters and security modules used by Docker; selected copies also exist in the Databricks Workspace.

## Current implementation

- [04_Big_Data_Processing/Shared_Components/04_Big_Data_Processing/Shared_Components/spark/lake_paths.py](../../04_Big_Data_Processing/Shared_Components/04_Big_Data_Processing/Shared_Components/spark/lake_paths.py)
- [04_Big_Data_Processing/Shared_Components/04_Big_Data_Processing/Shared_Components/spark/storage.py](../../04_Big_Data_Processing/Shared_Components/04_Big_Data_Processing/Shared_Components/spark/storage.py)
- [04_Big_Data_Processing/Shared_Components/04_Big_Data_Processing/Shared_Components/spark/kafka_security.py](../../04_Big_Data_Processing/Shared_Components/04_Big_Data_Processing/Shared_Components/spark/kafka_security.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
