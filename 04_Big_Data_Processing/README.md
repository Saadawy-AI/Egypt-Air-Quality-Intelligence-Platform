# 04 Big Data Processing

PySpark transformations and Delta Lake publication workloads, separated by medallion stage and analytical-product domain.

## Areas
- [Bronze](./Bronze/README.md)
- [Silver](./Silver/README.md)
- [Gold](./Gold/README.md)
- [DWH](./DWH/README.md)
- [Shared Components](./Shared_Components/README.md)

Gold publishers are maintained locally in Gold/AQI/ and Gold/Monthly/. Their deployed notebook paths are separate Workspace dependencies and are not changed by local source reorganization.
