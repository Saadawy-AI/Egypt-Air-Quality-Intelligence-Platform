# Silver Storage

Validated and normalized outputs for the EAQI lakehouse. Silver has product-specific storage formats: generic event-ingestion batches are Parquet, while the historical CAMS monthly analytics product is Delta.

## Current implementation

- [Generic Silver transformation package](../../04_Big_Data_Processing/Silver/silver/): reads Bronze Parquet and writes deterministic Silver Parquet batches partitioned by ingestion date.
- Invalid or conflicting generic-ingestion records are written to a separate Parquet quarantine path.
- [CAMS monthly PySpark preparation](../../scripts/cams_raw_to_silver_pyspark.py): processes staged CAMS gzip source batches with the CAPMAS-derived grid mapping and publishes a monthly governorate Delta Silver dataset.
- [Azure Bicep foundation](../../12_Infrastructure_DevOps/Azure/).

## Runtime contract

- Generic ingestion Silver/Quarantine use the shared lake-path contract, Parquet format and batch/checkpoint identities.
- CAMS monthly Silver uses its own Delta product path and manifest contract.
- Runtime data and checkpoints are not stored as tracked source files. Do not infer a single Silver format or path for all source families.
