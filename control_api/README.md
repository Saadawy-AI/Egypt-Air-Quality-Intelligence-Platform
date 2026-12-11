# Platform Service Control API

Internal-only API used by Streamlit to control the explicitly allowlisted local ingestion services.

- GET /health
- GET /v1/sources (Bearer token required)
- POST /v1/sources/spark_bronze/start|stop
- POST /v1/sources/spark_silver/start|stop

The retired local hourly Spark Gold service is not in the allowlist. The monthly Analytics DWH is published by Databricks Serverless and is not controlled through the Docker API. Data-source ingestion services are not in the allowlist and cannot be stopped through this API.

The API does not create containers. It only acts on containers whose Compose project and service labels match the fixed allowlist. Keep this API and docker-socket-proxy off host/public ports. Store CONTROL_API_TOKEN in the ignored local .env.
