# Azure Event Hubs

Cloud Kafka-compatible event transport provisioned through Azure and used by Airflow/Databricks workflows.

## Current implementation

- [Azure Bicep foundation](../../12_Infrastructure_DevOps/Azure/)
- [05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py](../../05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py)
- [ingestion/config/](../../ingestion/config/)

## Compatibility boundary

Azure Event Hubs infrastructure definitions are maintained in 12_Infrastructure_DevOps/Azure. Runtime client configuration remains under ingestion/config until that subsystem is migrated.
