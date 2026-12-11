# Direct Spark-to-Azure Bronze Ingestion — Implementation Status

Date: 2026-12-08

## Target flow

`Sources → Ingestion → Kafka-compatible endpoint → Spark (Azure Databricks) → Azure Bronze (ADLS Gen2)`

The local Docker Bronze sink is a development fallback only. The Azure Databricks Bronze job is the cloud execution path and writes Parquet directly to ADLS Gen2; there is no host-side copy or Local Bronze staging step in that path.

## Code changes

- `spark/bronze/ingestion.py` now supports `BRONZE_STORAGE_MODE=azure`.
- Azure mode configures the Hadoop ABFS OAuth provider for managed identity and resolves the output path as an ABFS URI.
- Data output and checkpoint paths use URI-safe `join_path`, not local filesystem path joining.
- Startup fails closed unless Bronze points to the dedicated `bronze` filesystem and checkpoints point to the separate `checkpoints` filesystem in the same storage account.
- Azure mode requires `ADLS_ACCOUNT_NAME`; the account must match both ABFS paths.
- Local mode remains available for isolated development/testing and preserves the existing local path defaults.
- `infra/databricks/jobs/bronze_stream.json` now targets the existing storage account `egypthairqualitylake`, selects Azure mode, and configures the ABFS managed-identity provider. Its Kafka transport remains the Event Hubs Kafka-compatible endpoint.

## Validation

- Lake-path and direct-Azure routing tests: **14 passed**.
- Python compilation for `spark/lake_paths.py` and `spark/bronze/ingestion.py`: passed.
- Databricks Bronze job JSON parse: passed.
- `git diff --check`: passed (only pre-existing line-ending normalization warnings).

## Azure execution blockers — not represented as complete

Read-only Azure inspection on 2026-12-08 found:

- Storage account `egypthairqualitylake` exists and has HNS enabled.
- Existing filesystems: `bronze`, `silver`, `gold`.
- The dedicated `checkpoints` filesystem does **not** exist yet.
- The signed-in developer identity has `Storage Blob Data Contributor`; this does not prove that the future Databricks compute identity has access.
- The Azure subscription does not yet have the Event Hubs namespace or Azure Databricks workspace required by the approved target architecture.
- Local developer Entra ID authentication is not configured inside the Spark Docker runtime. No client secret, account key, or SAS token was introduced.

Therefore, code and job configuration are prepared for direct Azure writes, but the cloud stream has **not** been started or validated end-to-end. Do not claim the Local Bronze hop has been removed from the currently running local Docker development stack; it has been removed from the intended cloud job path.

## Required before first cloud run

1. Provision the dedicated `checkpoints` filesystem through the approved infrastructure process.
2. Deploy/enable the approved Event Hubs Kafka endpoint and Databricks workspace/job.
3. Grant the Databricks compute identity least-privilege write access to the `bronze` and `checkpoints` filesystems; validate the exact managed-identity/Unity Catalog access method on the selected Databricks Runtime.
4. Confirm the Event Hubs service credential and topic/entity mapping.
5. Run an isolated end-to-end test with a new checkpoint prefix and a temporary Bronze test prefix; verify row counts and object metadata before enabling the canonical Bronze prefix.
6. Keep all existing local Bronze data and checkpoints intact until parity and recovery acceptance.

No Azure resources, filesystem settings, existing Bronze objects, or running production/local services were modified as part of this code change.

## Airflow source-to-Bronze orchestration

- `airflow/dags/eaqi_databricks_data_pipeline.py` now includes a source-publishing task before the Databricks Bronze job.
- The task reads Event Hubs namespace and SAS connection string from the encrypted Airflow Connection `eaqi_eventhubs_kafka` (Host = namespace or namespace FQDN; Password = namespace-level SAS connection string).
- It sets the Event Hubs broker mode before importing ingestion modules, runs a fresh source extraction, then the DAG submits only the Bronze Databricks job.
- Silver and Gold tasks were deliberately excluded from this DAG so this change cannot bypass the outstanding Silver/Gold readiness gates.
- The SAS-based Python producer connection is an interim secret-backed bridge, not the approved final Entra ID-only identity model. It is not stored in source code, environment examples, or XCom. A later OAuth/workload-identity producer implementation is still required.

The cloud DAG is manual and will fail closed until the Airflow connection and Databricks Bronze job ID/workspace credentials are configured.

## Airflow deployment wiring and parse verification

- The DAG processor service was missing the DAG source bind mount, so it could not see the updated cloud DAG. The Compose service now mounts `./airflow/dags` read-only (plus its existing logs and Kafka certificate mounts).
- Compose configuration validation passed and only the Airflow DAG processor container was recreated; Spark, Kafka, databases and data volumes were not restarted or modified.
- The DAG processor now sees the updated DAG with exactly two tasks: `publish_fresh_sources_to_eventhubs` → `submit_bronze_databricks_job`.
- Airflow import-error list is empty. The cloud DAG remains **paused**, and no DAG run was triggered.
