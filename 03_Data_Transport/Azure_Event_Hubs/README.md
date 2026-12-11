# Azure Event Hubs

Cloud Kafka-compatible event transport provisioned through Azure and used by Airflow and Databricks workflows.

## Current implementation

- [Azure Bicep foundation](../../12_Infrastructure_DevOps/Azure/)
- [Airflow Databricks pipeline DAG](../../05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py)
- [Kafka producer and consumer clients](../Kafka/)
- [Shared Kafka and Event Hubs security configuration](../Security/kafka_security.py)

## Runtime boundary

The same ingestion transport interface supports local Docker Kafka for development and Azure Event Hubs through its Kafka endpoint for the cloud path. Broker selection and authentication are implemented in the shared transport security module. Credentials remain in ignored environment files or managed identity; they are not stored in this directory.

The source/transport reorganization did not change Event Hubs namespace configuration, event hub names, topic names, schemas, consumer groups, checkpoints, or Databricks job payloads.
