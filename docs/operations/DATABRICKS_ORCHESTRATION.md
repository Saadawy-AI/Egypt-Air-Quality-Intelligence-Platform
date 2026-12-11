# Databricks Orchestration Runbook

**Reviewed:** 12 December 2026
**Runtime:** Apache Airflow 3 / LocalExecutor

## 1. Architecture boundary

Airflow orchestrates approved data and analytics workflows. The active Databricks data path is:

- eaqi_databricks_data_pipeline: submits and observes the Bronze, Silver, AQI Gold, and snapshot-export Jobs.
- eaqi_monthly_pm25_analytics: manual monthly PM2.5 analytics workflow.
- eaqi_cams_eac4_gold_refresh: manual CAMS EAC4 Gold refresh and validation.
- eaqi_platform_health: read-only checks of configured Databricks Job definitions and published product contracts.

The eaqi_five_day_research_forecast DAG runs research-model inference and publishes its clearly labelled research snapshot. It does not train models or publish Forecast Gold.

**There is no dedicated Airflow DAG for candidate ML training.** Research training scripts remain in 07_Machine_Learning/Training/ and must be run only through their documented, task-scoped workflows. The authoritative training_gate.py validates the exact approval file, manifest hash, snapshot identity, feature contract, task scope, and referenced artifact hashes before training can proceed. Do not bypass or weaken this gate.

## 2. Runtime boundaries

- Azure Event Hubs is the cloud event transport; local Kafka is a development broker.
- Azure Databricks runs cloud PySpark transformations and owns the Bronze / Silver / Gold lakehouse path.
- Airflow submits and monitors approved Databricks Jobs; it does not execute Spark transformations itself.
- Docker Compose owns the local container lifecycle.
- PostgreSQL is reserved for operational OLTP and Airflow metadata, not analytical warehousing.

## 3. Safety checks before a cloud Job

Before starting a Databricks Job, verify:

1. The intended Job is pre-created and its numeric ID is supplied through the correct environment variable.
2. The Azure identity and workspace permissions are available and least-privilege.
3. Source data, output paths, checkpoint compatibility, row-count contracts, and idempotency behavior are understood.
4. The expected cost and cloud-side effects are approved.
5. The workflow is triggered in a controlled window and its output snapshot is validated before consumers treat it as current.

Health checks inspect Job definitions through metadata GET requests only. They do not submit Jobs or start compute.

## 4. ML research and release policy

Research inference and candidate training are separate activities:

- The daily research DAG performs inference using the existing research model bundle and publishes a research-only dashboard snapshot.
- Research trainers are explicit entrypoints; they are not automatically scheduled by Airflow.
- Training requires task-scoped human approval, an immutable dataset manifest, matching SHA-256 hashes, eligible source/target semantics, and the authoritative training gate.
- Research artifacts do not become operational forecasts or production models merely because training or inference completes successfully.
- CAMS EAC4 modeled reanalysis is not independent station ground truth and must not be described as a verified live operational forecast target.

## 5. Operational commands

From the project root:

    docker compose -p eaqi-v2-full exec -T airflow-scheduler airflow dags list
    docker compose -p eaqi-v2-full exec -T airflow-scheduler airflow dags list-import-errors
    docker compose -p eaqi-v2-full exec -T airflow-scheduler airflow dags list-runs
    docker compose -p eaqi-v2-full ps

Run the targeted regression tests after orchestration changes:

    python -m pytest tests/unit/airflow -q
    ruff check .
    docker compose -p eaqi-v2-full config -q

## 6. Data and platform safety

- Do not start Databricks compute, SQL Warehouses, Jobs, or Azure deployments without explicit approval.
- Do not use local Spark as an automatic fallback for cloud Databricks workflows.
- Preserve ADLS Delta tables, Unity Catalog objects, external locations, storage credentials, volumes, and checkpoints.
- Do not delete Docker volumes or Airflow metadata during routine cleanup.
- Do not give Airflow unrestricted Docker socket access.
