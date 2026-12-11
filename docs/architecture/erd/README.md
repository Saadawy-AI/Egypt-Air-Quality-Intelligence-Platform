# Architecture ERDs

- OLTP_OPERATIONS_ERD.drawio: active operational PostgreSQL schema only.
- Monthly DWH Star Schema: see docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md; the analytical fact and dimensions are Delta Lake tables governed by Unity Catalog, not PostgreSQL tables.
- archive/retired_postgres_olap/: historical PostgreSQL OLAP proposal diagrams; superseded and not active.
