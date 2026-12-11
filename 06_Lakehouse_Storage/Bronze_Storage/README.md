# Bronze Storage

Raw/landed Delta and local Bronze development storage. Runtime files are not committed.

## Current implementation

- [Tracked raw-storage placeholder](./raw/)
- [Lake path and storage-mode contracts](../../04_Big_Data_Processing/Shared_Components/spark/lake_paths.py)
- [Azure Bicep foundation](../../12_Infrastructure_DevOps/Azure/)

## Runtime contract

Local development defaults to /opt/project-data/bronze. Azure deployments use an explicit BRONZE_BASE_URI; checkpoints use a separate CHECKPOINT_BASE_URI. Runtime data is not moved or committed as part of the repository layout migration.
