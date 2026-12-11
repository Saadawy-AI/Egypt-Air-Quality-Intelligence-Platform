# Silver Storage

Validated/normalized Delta outputs in the cloud lakehouse, plus local Silver development code. No separate local data/silver/ directory was present in the repository inventory.

## Current implementation

- [Local Silver transformation package](../../04_Big_Data_Processing/Silver/silver/)
- [Azure Bicep foundation](../../12_Infrastructure_DevOps/Azure/)

## Runtime contract

The Bronze/Silver/Gold paths are resolved through the shared lake-path contract. Runtime Delta data and checkpoints are not stored as tracked source files.
