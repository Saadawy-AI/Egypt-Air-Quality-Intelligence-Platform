# OLTP Status API

## Purpose

The Airflow operations worker must not connect directly to the application OLTP database. The postgres-status-api service exposes a small read-only HTTP contract for operational checks and Gold batch commit confirmation.

## Endpoints

- GET /health — verifies connectivity and confirms the database identity is egypt_air_operations.
- GET /v1/status — returns processed Gold batch count, latest processing timestamp, and cumulative loaded row count.
- GET /v1/batches/{batch_id} — returns the committed row count and timestamp for one Gold batch; returns HTTP 404 until the loader commits that batch.

All database sessions are opened in read-only mode. The service exposes no write endpoint.

## Network boundaries

- The API joins postgres-private to reach OLTP.
- It also joins airflow-execution-control so the operations worker can call the API.
- PostgreSQL itself is not attached to airflow-execution-control.
- Airflow workers remain disconnected from postgres-private and olap-private, and do not receive OLTP/OLAP application credentials.
- The API has no published host port; it is intended for internal Compose traffic only.

## Airflow integration

The main platform DAG uses the API for its OLTP identity preflight, batch commit confirmation, and platform health count. The monitoring DAG uses it for OLTP freshness checks.

The API is not a replacement for the OLAP warehouse loader, and it does not expose OLAP data. ML registry writes and ingestion execution are separate remaining service-boundary tasks.
