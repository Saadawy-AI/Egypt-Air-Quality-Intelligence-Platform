# Logging

Application and pipeline logging configuration. Generated runtime logs stay outside version control.

## Current implementation

- [Shared ingestion logger](../../02_Data_Ingestion/Collectors/ingestion/utils/logger.py)
- [Airflow orchestration and runtime configuration](../../05_Orchestration/Airflow/)

Container log volumes and local data/logs/ outputs are runtime artifacts. They are intentionally ignored by Git and are not required to be present in a source checkout.
