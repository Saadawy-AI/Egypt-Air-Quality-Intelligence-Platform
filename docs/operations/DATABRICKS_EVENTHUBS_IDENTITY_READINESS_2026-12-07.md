# Databricks Event Hubs Identity Readiness — 2026-12-07

## Decision

For Spark streaming from Azure Event Hubs, use a Unity Catalog service credential backed by an Azure Databricks Access Connector managed identity. Do not place an Event Hubs SAS connection string, client secret, or storage account key in Databricks job configuration.

Microsoft's current Azure Databricks Kafka authentication guidance states that Unity Catalog service credentials for Event Hubs are supported in Databricks Runtime 16.1 and above. The Kafka source option is `databricks.serviceCredential`; when it is used, do not set Kafka SASL/security protocol options. Official reference: https://learn.microsoft.com/en-us/azure/databricks/connect/streaming/kafka/authentication.

## Code and job changes

- `spark/kafka_security.py` now prefers `DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL` for Spark Event Hubs connections and emits only `databricks.serviceCredential`; it does not emit SASL settings on this path.
- `ingestion/config/kafka_security.py` has a matching Spark-option helper for shared configuration/tests. Python Kafka producer authentication remains a separate unresolved concern; its legacy Event Hubs branch still uses SASL/PLAIN and a SAS connection string.
- Added tests for the Spark service-credential path, ensuring no SAS/SASL options are emitted, plus a local Kafka regression test.
- Bronze, Silver legacy streaming, and Gold legacy streaming job definitions now specify Databricks Runtime `16.1.x-scala2.12`, `EVENTHUBS_NAMESPACE=__EVENTHUBS_NAMESPACE__`, and `DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL=eaqi-eventhubs`.
- Existing `__STORAGE_ACCOUNT__` placeholders remain unresolved pending an approved deployment-specific configuration.
- Jobs remain uncreated/unrun. The Silver and Gold definitions are legacy pipeline jobs, not the new approved DWH/ML products.

## Required Azure / Unity Catalog setup — not performed

1. Create an Azure Databricks Access Connector with an approved managed identity.
2. Grant its identity the minimum Event Hubs data-plane role required. For Spark reading, use Azure Event Hubs Data Receiver at the narrowest practical namespace/event-hub scope. If a producer is later deployed, grant sender permissions separately.
3. Create a Unity Catalog service credential referencing the Access Connector and configure its Event Hubs permissions.
4. Grant the Databricks job principal permission to use the service credential according to the workspace's Unity Catalog privilege model.
5. Ensure Unity Catalog is enabled and selected job compute mode supports service credentials.
6. Provision the separate `checkpoints` filesystem and validate its required permissions.
7. Replace `__EVENTHUBS_NAMESPACE__` and `__STORAGE_ACCOUNT__` placeholders only in an approved deployment-specific configuration.

## ADLS Gen2 identity pattern

For ADLS Gen2, use an Access Connector-backed Unity Catalog storage credential and separate external locations for Bronze, Silver, Gold, and checkpoints. Databricks documents the managed-identity pattern and recommends granting Storage Blob Data Contributor or narrower container-scoped roles as appropriate. Do not assume the Event Hubs service credential automatically grants ADLS access; these are separate authorization paths.

Official references:
- https://learn.microsoft.com/en-us/azure/databricks/getting-started/starter-journey/access-your-data/cloud-object-storage/azure
- https://learn.microsoft.com/en-us/azure/databricks/connect/unity-catalog/cloud-storage/storage-credentials
- https://learn.microsoft.com/en-us/azure/databricks/connect/unity-catalog/cloud-services/service-credentials

## Remaining blockers

- Azure inventory showed no Event Hubs namespace or Databricks workspace; no live cloud connection can be tested.
- Current Storage Account network posture is permissive. Private connectivity, DNS, RBAC and identity access must be staged before public access is disabled.
- Current Bicep does not yet provision the full private connectivity path for Databricks, Event Hubs and ADLS. The platform VNet in the module is currently for Container Apps only; Databricks VNet injection/private endpoints are not configured. Do not deploy with the assumption that `allowPublicNetworkAccess=false` alone makes the workloads connected.
- The local Python Kafka producer still uses SASL/PLAIN for Event Hubs. It must be replaced with an Entra ID-capable producer (for example, Azure Event Hubs SDK with `DefaultAzureCredential`) and its entity/topic semantics validated before production ingestion.
- Databricks job artifact deployment from the repository to workspace files/volumes is still missing; `dbfs:/FileStore` references are not an approved release mechanism.
- The legacy Silver streaming writer is not the approved dimensional Silver DWH builder.
- The legacy Gold aggregation job is not the approved Gold ML/Analytics product pipeline.
- `07_Machine_Learning/Training/train_pm25.py` currently reads OLAP PostgreSQL. The approved design places ML training on Azure Databricks using governed Silver/Gold lake products, not a dependency on the OLAP serving database. The ML job and training data adapter need a separate redesign.

## Validation and safety

- Focused Spark/Event Hubs security tests: 17 passed.
- Full `testing/unit` suite: 254 passed, 4 warnings, 3 subtests passed.
- Ruff on the modified authentication modules/tests: PASS.
- All Databricks job JSON files: valid.
- Main Bicep build: PASS.
- `git diff --check`: PASS (line-ending conversion warnings only).
- No Azure resources, role assignments, Unity Catalog objects, networks, jobs, or data were created or modified.
- No Databricks job was started. No secrets were added to repository files.
- Gate 0 remains open; `SCHEMA_FREEZE_GO=NO`.
