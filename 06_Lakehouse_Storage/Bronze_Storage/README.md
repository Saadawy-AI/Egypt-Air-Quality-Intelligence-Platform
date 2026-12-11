# Bronze Storage

Raw/landed Delta and local Bronze development data; runtime files are not committed.

## Current implementation

- [data/bronze/](../../data/bronze/)
- [04_Big_Data_Processing/Shared_Components/04_Big_Data_Processing/Shared_Components/spark/lake_paths.py](../../04_Big_Data_Processing/Shared_Components/04_Big_Data_Processing/Shared_Components/spark/lake_paths.py)
- [Azure Bicep foundation](../../12_Infrastructure_DevOps/Azure/)

## Compatibility boundary

Azure foundation templates are maintained in 12_Infrastructure_DevOps/Azure; Spark lake paths and transformation packages remain in their current runtime locations pending separate migration.
