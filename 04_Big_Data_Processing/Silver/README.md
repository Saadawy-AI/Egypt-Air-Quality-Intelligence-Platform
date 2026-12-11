# Silver

Local/development Silver processing and shared modules imported by the current cloud Silver notebooks. Preserve checkpoint, schema and deduplication-key contracts.

## Current implementation

- [Local Silver package](./silver/)
- [Databricks incremental Silver Job definition](../../12_Infrastructure_DevOps/Databricks/jobs/silver_serverless_incremental.json)

## Compatibility boundary

The local package preserves the Spark import surface. Deployed Databricks Workspace notebook paths remain unchanged and must be updated only through a reviewed release.
