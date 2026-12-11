# Data Warehouse (DWH)

The active analytical warehouse is Databricks Serverless + PySpark + Delta Lake on ADLS Gen2, governed by Unity Catalog. PostgreSQL is reserved for operational OLTP and Airflow metadata; there is no active PostgreSQL OLAP database.

## Current implementation and contracts

- Databricks job definitions: [12_Infrastructure_DevOps/Databricks/jobs](../../12_Infrastructure_DevOps/Databricks/jobs/).
- Spark transformation code remains in [spark/dwh](../../04_Big_Data_Processing/DWH/spark_dwh/) and the Bronze/Silver/Gold packages until their own dependency-safe migrations.
- Data contracts and DWH design: [docs/architecture/dwh](../../docs/architecture/dwh/).
- OLTP is documented separately under [PostgreSQL infrastructure](../../12_Infrastructure_DevOps/PostgreSQL/README.md).

The old PostgreSQL OLAP design is superseded and must not be deployed.
