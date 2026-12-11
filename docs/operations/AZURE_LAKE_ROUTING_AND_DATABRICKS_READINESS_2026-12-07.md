# Azure Lake Routing and Databricks Readiness Review — 2026-12-07

## Scope

This change addresses the confirmed ADLS Gen2 path-routing defect in the Databricks job definitions and shared Spark path helper. It is a code/configuration correction only. No Azure resources, Azure data, databases, checkpoints, Docker services, or running jobs were changed.

## Layer routing contract

The Spark path helper now resolves each business layer independently:

- `BRONZE_BASE_URI` → Bronze filesystem root.
- `SILVER_BASE_URI` → Silver filesystem root.
- `GOLD_BASE_URI` → Gold filesystem root.
- `QUARANTINE_BASE_URI` → dedicated quarantine prefix (currently configured under the Silver filesystem).
- `CHECKPOINT_BASE_URI` → independent checkpoint filesystem root.

Each layer URI is the root of that layer's dataset namespace. The helper appends only the dataset/product path; it does not append the layer name again. Local development remains `/opt/project-data/<layer>/...`. `LAKE_BASE_URI` remains a generic fallback for local/legacy jobs, not the preferred cloud contract.

Databricks job definitions were updated accordingly:

- Bronze job: `BRONZE_BASE_URI`.
- Silver job: `BRONZE_BASE_URI`, `SILVER_BASE_URI`, `QUARANTINE_BASE_URI`.
- Gold job: `SILVER_BASE_URI`, `GOLD_BASE_URI`.
- All three continue to use the separate `CHECKPOINT_BASE_URI`.

The placeholder `__STORAGE_ACCOUNT__` remains intentionally unresolved until a deployment configuration is approved. No account name or secret is embedded by this change.

## Validation completed

- Layer path unit tests: 6 passed.
- Local default paths verified.
- Separate remote Bronze/Silver/Gold filesystem routing verified.
- Dedicated Silver quarantine prefix verified through the shared resolver.
- Checkpoint URI independence verified.
- Legacy generic root fallback verified.
- URI scheme preservation verified.
- Both main and platform Bicep templates built successfully in the preceding review; the Bicep source guard prevents filesystem creation when storage deployment is disabled.
- Databricks job JSON definitions validated after the path configuration update.

## Remaining deployment blockers

1. The Azure subscription currently has an ADLS Gen2 account but no Event Hubs namespace and no Azure Databricks workspace. The target cloud streaming path cannot run until those resources exist and are approved/deployed.
2. The existing storage account currently permits public network access, has a default network action of `Allow`, and has Shared Key access enabled. This does not meet the approved target security posture. Do not flip these settings until private connectivity, identity permissions, and application connectivity have been staged and verified.
3. The `checkpoints` filesystem is absent. It must be provisioned as part of an explicitly approved infrastructure deployment before a cloud streaming job starts.
4. The Event Hubs Kafka client helper still uses SAS connection-string authentication. The approved target is Entra ID / managed identity. Azure Databricks documentation confirms OAuth support through SASL/OAUTHBEARER; the currently declared Databricks Runtime 15.4 job cluster and authentication helper have not yet been validated for the desired managed-identity flow. Databricks documents Unity Catalog service credentials for Event Hubs beginning with Runtime 16.1, with compute-mode limitations. Select and validate the supported identity mechanism before enabling jobs.
5. Databricks job Python entry points still reference `dbfs:/FileStore/eaqi/...`. A repeatable artifact deployment mechanism and immutable/versioned job code path must be established before jobs are created or run.
6. ADLS authentication and RBAC for the Databricks compute identity are not configured or verified. No role assignments were changed.
7. The Gold aggregation job remains a legacy hourly aggregation implementation. It is not the approved Gold ML/Analytics product implementation and must not be represented as the final Gold contract.
8. The Silver streaming job remains the legacy streaming normalizer/writer. It is not the approved Silver dimensional DWH builder and must not be started as the new DWH pipeline.

## Safety and status

- No Bicep deployment was executed.
- No Event Hubs, Databricks, networking, identity, RBAC, or storage account settings were changed in Azure.
- No job was created, started, or run.
- Bronze data remains untouched.
- Silver and Gold remain empty after the previously approved reset.
- Existing checkpoint data remains untouched.
- `SCHEMA_FREEZE_GO=NO`; Gate 0 remains open.
