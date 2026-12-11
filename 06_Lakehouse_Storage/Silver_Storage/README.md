# Silver Storage

Validated/normalized Delta outputs in the cloud lakehouse, plus local Silver development code. No separate local `data/silver/` directory was present during this inventory.

## Current implementation

- [04_Big_Data_Processing/Silver/spark_silver/](../../04_Big_Data_Processing/Silver/spark_silver/)
- [Azure Bicep foundation](../../12_Infrastructure_DevOps/Azure/)

## Compatibility boundary

Azure foundation templates are maintained in 12_Infrastructure_DevOps/Azure; Spark lake paths and transformation packages remain in their current runtime locations pending separate migration.
