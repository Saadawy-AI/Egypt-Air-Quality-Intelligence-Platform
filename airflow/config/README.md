# Airflow configuration

Airflow is the local orchestration control plane.

- Executor: LocalExecutor.
- Metadata: dedicated Airflow PostgreSQL database only.
- No Celery broker, Redis, Celery workers, local Spark execution, or local ML training.
- Local ingestion DAG publishes to the local Kafka development broker.
- Cloud data processing and ML DAGs submit and monitor pre-created Azure Databricks Jobs.
- Databricks authentication uses Azure Identity DefaultAzureCredential.
- Secrets and runtime configuration are injected through ignored environment files or a future managed identity; never commit credentials.
- All DAGs are created paused by default. Enable schedules only after credentials, job IDs, and external dependencies have been verified.
- No backup workflow is part of this Airflow deployment.
