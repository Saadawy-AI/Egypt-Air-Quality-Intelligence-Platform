# Databricks Orchestration Runbook

Date: 2026-12-07  
Status: client and DAG wiring implemented; no Databricks workspace or Jobs deployed.

## 1. Architecture boundary

Airflow remains local and uses LocalExecutor. It only orchestrates external work:

- eaqi_local_ingestion publishes source records to the local Kafka development broker.
- eaqi_databricks_data_pipeline submits the pre-created Azure Databricks Bronze, Silver and Gold Jobs sequentially.
- eaqi_databricks_ml_training submits the candidate ML training/evaluation Job.
- eaqi_platform_health performs read-only checks of required local Kafka topics.

The local ingestion DAG is a development workflow; it is not implicitly connected to the cloud Databricks DAG. Local Kafka data is not automatically copied to Azure. Production ingestion must use the approved Event Hubs/ADLS path. Spark transformations and ML training never run inside Airflow containers. Airflow does not connect directly to OLTP or OLAP.

All DAGs are created paused. Do not unpause schedules until the workspace, identities, job definitions, source boundaries, idempotency and data contracts have been verified.

## 2. Prerequisites

- A deployed Azure Databricks workspace with the required SKU and networking.
- ADLS Gen2 filesystems and permissions for the target Bronze, Silver, Gold and checkpoints locations.
- Spark application code and ML code deployed to the workspace using the approved deployment mechanism.
- Pre-created Databricks Jobs matching the job manifests under 12_Infrastructure_DevOps/Databricks/jobs/.
- A least-privilege Azure identity with permission to run and inspect those jobs and read the required workspace resources.

No Databricks workspace or job is created by Airflow. Azure deployment remains a separate, explicitly approved operation.

## 3. Create the jobs once

The repository currently contains job manifests for the data layers and ML workflow. Review each manifest and its cluster, storage, library, code-location and identity settings before creating jobs. Record the numeric job_id returned by each creation operation.

Do not assume that a manifest is production-ready merely because it is valid JSON. Validate its source paths, ADLS permissions, network access, runtime version, cost and data contract before use.

## 4. Configure the Airflow scheduler

Provide these non-secret settings to the scheduler through the ignored local .env file (Compose passes them only to the scheduler where required):

- DATABRICKS_WORKSPACE_URL
- DATABRICKS_BRONZE_JOB_ID
- DATABRICKS_SILVER_JOB_ID
- DATABRICKS_GOLD_JOB_ID
- DATABRICKS_ML_JOB_ID

The job IDs must be numeric IDs for existing Jobs. The workspace URL must be an HTTPS workspace URL.

Local Airflow authentication is NOT configured or verified yet. The current scheduler does not receive an approved Entra ID credential source, and the Airflow image does not include Azure CLI. Do not add AZURE_CLIENT_SECRET, a Databricks PAT, SAS token, or storage account key. Before enabling cloud DAGs, implement and review a workload-identity federation bridge with a short-lived OIDC token file, pinned tenant/client/audience/subject, read-only token mount, expiry/rotation handling, and least-privilege Databricks job permissions. In Azure-hosted execution, use managed/workload identity. DefaultAzureCredential is the client credential chain, not proof that an identity is available.

## 5. Execution semantics

- eaqi_databricks_data_pipeline is manual and runs Bronze, then Silver, then Gold. Each stage must succeed before the next is submitted.
- eaqi_databricks_ml_training is scheduled for Sunday 03:00 UTC but remains paused by default. It submits a candidate workflow only; it does not promote a model.
- Both cloud DAGs use a deterministic idempotency token derived from DAG ID, Airflow run ID and task ID, so an Airflow retry reuses the same Databricks run request.
- The client submits through POST /api/2.1/jobs/run-now and polls GET /api/2.1/jobs/runs/get until success, failure or timeout.
- A missing or non-numeric job ID fails before any cloud request is made.

## 6. Verify before enabling

Offline checks:

- python -m pytest testing/unit/airflow -q
- python -m compileall -q 05_Orchestration/Airflow/dags
- docker compose -f docker-compose.yml config --quiet
- docker compose config --quiet

Live validation must be performed only after the identity, workspace, job IDs and target data contracts have been reviewed. Trigger the manual data pipeline first in a controlled test window and verify each Databricks run ID, input/output paths, row counts, manifests, lineage and DQ gates. Validate the ML candidate workflow independently. No live Databricks execution has been performed as part of this Airflow code rewrite.

## 7. Safety

- Do not unpause the data or ML DAGs until the Azure workspace and jobs are ready.
- Do not use local Spark as a fallback executor for the Databricks workflows.
- Do not let Airflow connect directly to OLTP or OLAP.
- Do not deploy Azure resources, create Databricks jobs or change Azure permissions without separate approval.
- Do not add database backup, lake snapshot, R2 upload or Docker lifecycle tasks to Airflow.
- Do not remove or recreate the Airflow metadata volume during cutover.
