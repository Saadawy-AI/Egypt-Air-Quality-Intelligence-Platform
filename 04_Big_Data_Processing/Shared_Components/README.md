# Shared Components

Shared Spark lake-path, storage and Kafka security helpers used by local containers and selected Databricks jobs.

## Current implementation

- [Lake path contracts](./spark/lake_paths.py)
- [Storage adapters](./spark/storage.py)
- [Kafka security helper](./spark/kafka_security.py)

## Compatibility boundary

The legacy spark.* import namespace is retained. Selected copies also exist in the Databricks Workspace; changes to local files do not synchronize those copies.
