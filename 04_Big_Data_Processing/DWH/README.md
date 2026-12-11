# Data Warehouse (DWH)

The active analytical warehouse is Azure Databricks Serverless + PySpark + Delta Lake on ADLS Gen2, governed by Unity Catalog. PostgreSQL is reserved for operational OLTP and Airflow metadata; there is no active PostgreSQL OLAP database.

## Current implementation and contracts

- Bronze ingestion: [Bronze](../Bronze/README.md).
- Silver validation/curation: [Silver](../Silver/README.md).
- Product-specific Gold publishers: [Gold](../Gold/README.md).
- Shared lake paths and Spark helpers: [Shared Components](../Shared_Components/README.md).
- Databricks Job definitions: [12_Infrastructure_DevOps/Databricks/jobs](../../12_Infrastructure_DevOps/Databricks/jobs/).
- Data contracts and DWH design: [docs/architecture/dwh](../../docs/architecture/dwh/).
- OLTP is documented separately under [PostgreSQL infrastructure](../../12_Infrastructure_DevOps/PostgreSQL/README.md).

The older PostgreSQL OLAP design is superseded and must not be deployed. The monthly PM2.5 star schema and hourly AQI model are separate Gold domains.
