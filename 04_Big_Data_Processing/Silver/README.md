# Silver

Validated and curated outputs produced by distinct EAQI processing paths. The Silver layer does not use one storage format for every product.

## Current implementation

- [Generic ingestion Silver package](./silver/): reads Bronze Parquet micro-batches, validates and normalizes source envelopes, deduplicates exact replay occurrences, and writes durable Silver Parquet batches partitioned by `ingestion_date` under deterministic `batch_id=...` paths.
- Invalid/conflicting rows are written separately as Quarantine Parquet batches. The writer verifies persisted row counts before publishing optional batch notifications.
- [Databricks incremental Silver Job definition](../../12_Infrastructure_DevOps/Databricks/jobs/silver_serverless_incremental.json) runs the generic ingestion Silver package in AvailableNow mode.
- [CAMS monthly source preparation](../../scripts/cams_raw_to_silver_pyspark.py) is a separate Databricks PySpark workload. It reads staged CAMS raw gzip batches and CAPMAS/grid mapping, then publishes the monthly governorate dataset as Delta Silver for the monthly Gold publisher.

## Storage and compatibility boundaries

- Generic event-ingestion Silver and Quarantine: Parquet, partitioned by ingestion date within deterministic batch directories.
- CAMS monthly analytics Silver: Delta, at its product-specific ADLS path.
- Runtime data and checkpoints live in the configured lake paths, not in tracked source directories.
- Preserve checkpoint, source schema, batch identity, deduplication-key and product-specific path contracts. Deployed Databricks Workspace notebook paths remain unchanged and must be updated only through a reviewed release.
