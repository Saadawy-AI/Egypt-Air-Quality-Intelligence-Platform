# Retired PostgreSQL OLAP ERDs

These diagrams describe the superseded PostgreSQL OLAP proposal from December 2026. They are retained only for historical traceability and must not be used for new implementation work.

The active DWH is Azure Databricks Serverless + PySpark DataFrame transformations + Delta Lake on ADLS Gen2 + Unity Catalog. Its active monthly Star Schema is documented in docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md.

The PostgreSQL OLAP database, schema, loaders, service, volumes, and network have been removed. PostgreSQL remains for operational OLTP and separate Airflow metadata only.
