# Bronze

Local/development Bronze streaming code. The cloud Bronze Jobs use dedicated Databricks Workspace notebooks; those deployed notebook paths are independent of this local source tree.

## Current implementation

- [Local Bronze package](./bronze/)
- [Databricks incremental Bronze Job definition](../../12_Infrastructure_DevOps/Databricks/jobs/bronze_serverless_incremental.json)
- [Legacy Bronze stream Job definition](../../12_Infrastructure_DevOps/Databricks/jobs/bronze_stream.json)

## Compatibility boundary

The local package preserves existing Spark import and checkpoint contracts. A code move here does not update deployed Workspace notebooks; any cloud synchronization requires a separately reviewed release.
