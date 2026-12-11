# Phase 1 — Architecture & Infrastructure Audit
Date: 2026-12-06
Project: Egypt Air Quality Intelligence Platform
Scope: Read-only audit and migration baseline. No Azure resources were deployed or modified, no Docker services were stopped, and no data/checkpoints/volumes were deleted.

## 1. Executive result

The repository is not yet aligned with the approved target architecture. The current local Compose stack still runs several workloads that are intended to move to Azure: Spark processing, both PostgreSQL servers, Streamlit applications, and operational helper services. The Azure Bicep foundation is only a partial starting point and does not provision the complete target topology.

The safe next move is to establish cloud connectivity and contracts first, then migrate one responsibility at a time. Do not remove local services until the corresponding Azure workload has passed data-parity, security, recovery, and end-to-end acceptance checks.

## 2. Approved target placement

| Component | Target placement | Required responsibility |
|---|---|---|
| Airflow | Local Docker Desktop initially | Orchestration only |
| Kafka | Local Docker Desktop | Development and testing only |
| Event Hubs | Azure | Production event streaming |
| Python ingestion/application code | Local initially; deployable package | Source ingestion and application logic |
| Spark | Azure Databricks | Distributed transformations |
| ADLS Gen2 Bronze | Azure | Immutable/raw source data |
| ADLS Gen2 Silver | Azure | Canonical dimensional DWH datasets |
| ADLS Gen2 Gold | Azure | ML features, predictions, analytics outputs |
| PostgreSQL OLTP | Independent Azure PostgreSQL server | Operational transactions/state |
| PostgreSQL OLAP | Independent Azure PostgreSQL server | Analytical serving/query workloads |
| ML training | Azure Databricks | Training/evaluation/inference workloads |
| Streamlit | Azure Container Apps | Hosted dashboard |
| Source and CI/CD | GitHub | Version control, tests, build and deployment workflows |

## 3. Current local Compose inventory

docker compose config --services returned 30 services:

- Airflow: airflow-meta-postgres, airflow-init, airflow-dag-processor, airflow-scheduler, airflow-api-server, airflow-triggerer, airflow-redis, airflow-worker-operations, airflow-worker-backup, airflow-worker-olap.
- Kafka: kafka-certs-init, kafka, kafka-init.
- Spark: spark-master, spark-worker, spark-bronze, spark-silver, spark-gold.
- PostgreSQL: postgres, postgres-migrations, postgres-olap, postgres-loader.
- Application/operations: notification-worker, anomaly-detector, docker-socket-proxy, source-control-api, platform-collector.
- UI: streamlit, streamlit-operations.
- Optional/bootstrap service: ingestion (bootstrap profile).

Runtime snapshot at audit time:
- Running: Airflow API server, DAG processor, scheduler, triggerer and three Celery workers; Airflow metadata PostgreSQL and Redis; Kafka; Spark master/worker/Silver/Gold; OLTP and OLAP PostgreSQL; loader and monitoring/operations workers; both Streamlit containers.
- Spark Bronze was restarting/starting at the instant of the snapshot. Verify it is healthy before relying on ingestion status.
- A separate staged Airflow Compose stack was present but stopped. It is not part of the approved target topology unless explicitly selected later.

## 4. Integration findings

### Airflow and orchestration
- The active Compose configuration uses CeleryExecutor with Redis and dedicated workers.
- Airflow DAGs directly reference local Kafka bootstrap defaults and local PostgreSQL environment variables.
- Airflow should remain local in the first target iteration, but DAG tasks must become remote-workload orchestrators: submit/monitor Databricks jobs and trigger/monitor ingestion without executing Spark transformations in local containers.
- Current Airflow services have broader environment/network access than the final least-privilege target should permit. Split connections/credentials by DAG or worker role before production use.

### Kafka / Event Hubs
- Local Kafka is configured with SASL_SSL and is appropriate as a development broker.
- Source clients currently use Kafka bootstrap settings (default kafka:29092).
- Introduce a broker-neutral producer/consumer configuration contract. Production Event Hubs Kafka endpoint settings must be injected from secret-backed configuration; do not hard-code connection strings.
- Keep the local broker and local topic data until the Event Hubs path is validated.

### Spark / Databricks
- Spark Bronze, Silver and Gold currently run as local Spark-submit services.
- Spark jobs contain local broker defaults and need explicit runtime profiles/configuration for Databricks.
- Before moving jobs, externalize storage paths, checkpoint paths, Kafka/Event Hubs options, secrets, package dependencies and job parameters.
- Streaming checkpoints must use durable, isolated cloud paths and must not be mixed with Bronze/Silver/Gold business datasets.

### Data Lake
- Azure Storage account and Bronze/Silver/Gold containers were established in prior project work.
- This audit did not overwrite, rename, delete or migrate any ADLS object.
- The target contract is Bronze=raw, Silver=canonical DWH, Gold=ML/analytics. The existing local layer semantics and Azure datasets must be reconciled against that contract before any production writes.
- Use versioned/staging prefixes and committed manifests for initial integration tests; do not overwrite existing datasets during the first cloud-write test.

### PostgreSQL
- Local Compose currently runs separate OLTP (postgres) and OLAP (postgres-olap) PostgreSQL instances with separate volumes and private Docker networks.
- The existing application separation is valuable and must be preserved in Azure as two independent Flexible Server instances (or equivalent independently isolated server deployments), not two databases on one shared server.
- Current local database services remain operational until backup/restore, schema, row-count, checksum, application connectivity and rollback tests pass on Azure.

### Streamlit
- Two local Streamlit services exist: Analytics/ML and Platform Operations.
- The approved target explicitly calls for Streamlit hosted on Azure Container Apps. The current split UI/database access model should be retained when deploying; do not give the analytics app OLTP credentials or the operations app OLAP credentials.
- Container Apps environment, registry, identity, ingress, secrets, monitoring and deployment pipeline are not yet provisioned by the current Bicep template.

### GitHub / CI/CD
- GitHub Actions currently performs CI validation and Bicep compilation.
- CI is not yet a complete cloud deployment pipeline for Databricks, Container Apps, Event Hubs or PostgreSQL.
- Add deployment stages only after workload identity federation, environment approvals, secret boundaries, artifact provenance and rollback procedures are designed.

## 5. Azure IaC readiness

Current infra/azure/main.bicep provisions optional resources for:
- ADLS Gen2 Storage Account (hierarchical namespace enabled).
- Event Hubs namespace and one telemetry event hub.
- Log Analytics workspace.

It does not provision the complete approved architecture:
- Azure Databricks workspace, access connectors, identities, job compute/policies and diagnostics.
- Two independent Azure PostgreSQL Flexible Servers, delegated networking, private DNS, backup/HA, identities and database bootstrap.
- Azure Container Apps environment, registry, app identities, ingress and deployment resources.
- Complete VNet/subnets, private endpoints, DNS zones, route/security controls and private connectivity.
- Managed identities/RBAC, Key Vault integration, diagnostics/alerts and budget/cost controls.
- Production Event Hubs entity layout, consumer groups, capture/retention, diagnostics and access controls.

The Bicep file has deployment flags disabled by default. This is a useful spend-safety guardrail. Do not enable paid resources or deploy until region/SKU/quota/cost/security/identity/networking and owner approval are documented. Successful Bicep compilation alone is not a deployment-readiness signal.

## 6. Validation performed

- docker compose config -q: passed.
- git diff --check: passed; only line-ending conversion warnings were emitted.
- Compose service inventory and runtime snapshot captured.
- Grep-based integration reference inventory captured for Airflow, ingestion, Spark, ML, PostgreSQL, Streamlit, Azure IaC and GitHub workflows.
- No Docker service was stopped or recreated during this audit.
- No Git commit, push, reset, checkout or branch operation was performed.
- No Azure deployment or write operation was performed.

## 7. Existing working-tree protection

The working tree was already heavily modified before this audit, including changes/deletions in Airflow DAGs, Docker Compose, ingestion, Spark, PostgreSQL schemas/migrations/tests, Streamlit, documentation, and untracked DWH/OLTP/OLAP artifacts. These pre-existing changes must be preserved. This audit added only the diagnostic snapshots and this report; do not use reset/checkout/clean operations to prepare migration.

## 8. Migration blockers and sequence

### Gate 0 — Freeze contracts (next)
1. Confirm Silver DWH datasets, dimensions/facts, partitioning, schema versioning and manifest format.
2. Confirm Gold ML/analytics output contracts and source lineage.
3. Define the storage account/container/prefix map and separate cloud checkpoint root.
4. Confirm the Azure identity model for local development and deployed workloads.
5. Decide whether local Airflow uses a Databricks Jobs API operator/provider or a thin authenticated API client.

### Gate 1 — Safe cloud connectivity
1. Configure Entra ID authentication for local development (avoid account keys/SAS in source files).
2. Validate read-only access to existing ADLS containers.
3. Write a tiny test dataset to a unique temporary/versioned prefix, read it back, validate checksum, then clean only that test prefix after approval.
4. Establish Azure Databricks workspace and test a minimal Spark job without changing current production datasets.

### Gate 2 — Move Spark transformations
1. Package and parameterize Bronze/Silver/Gold jobs for Databricks.
2. Validate source ingestion into Bronze.
3. Validate Silver DWH build and reconciliation against existing local output.
4. Validate Gold ML/analytics output.
5. Switch Airflow to submit and monitor Databricks jobs only after parity passes.

### Gate 3 — Move databases independently
1. Provision isolated OLTP and OLAP servers after explicit cost/security approval.
2. Restore into fresh isolated targets and validate schema, row counts, checksums, roles and permissions.
3. Run application-level smoke tests and rollback rehearsal.
4. Cut over OLTP and OLAP separately; never combine them.

### Gate 4 — Deploy Streamlit
1. Build and publish separate analytics and operations images.
2. Deploy to Azure Container Apps with separate managed identities and database permissions.
3. Validate ingress, TLS, health checks, logs, scaling and rollback.

### Gate 5 — Production streaming and CI/CD
1. Create Event Hubs production topology and access controls.
2. Validate producer/consumer compatibility and replay/retention semantics.
3. Add GitHub OIDC federation and environment-protected deployment workflows.
4. Perform end-to-end, recovery, load, cost and security acceptance.

## 9. Immediate next implementation task

The next implementation task is Gate 0: freeze the data contracts and connection/authentication design. Start with the Silver DWH contract and ADLS path conventions, then implement a non-destructive read-only ADLS connectivity check. Do not yet move Spark, PostgreSQL or Streamlit, and do not remove their local Compose services.

## 10. Acceptance criteria for Phase 1

- Target service placement is documented and unambiguous.
- Current local runtime and dependencies are inventoried.
- Azure IaC gaps are explicit.
- Data/identity/network/security migration gates are documented.
- Existing local services, data, volumes, checkpoints and Git working-tree changes remain untouched.
