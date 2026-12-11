# DWH ERD v2 — Diagram Pack

Canonical SQL: `postgres/olap/schema.sql`  
Seed data: `postgres/olap/seed_dimensions.sql`  
Design guide: `postgres/olap/README.md`

## Master file

- `DWH_OLAP_ERD_v2_MASTER.drawio` — one editable four-page draw.io file containing all schema diagrams.

## Editable draw.io diagrams

1. `DWH_ERD_v2_CORE.drawio` — 10 Core dimensions, 3 air-quality facts, the Gold batch-lineage registry and the referenced ML model-version entity.
2. `DWH_ERD_v2_WEATHER.drawio` — 3 weather facts and their conformed dimensions.
3. `DWH_ERD_v2_ML.drawio` — 9 ML governance tables.
4. `DWH_ERD_v2_FORECASTING.drawio` — provider forecasts, hourly/period ML forecasts and verification.

Each editable diagram has a same-name `.mmd` source. Run `python scripts/verify_warehouse_erd.py` to validate 31/31 logical table coverage and diagram structure. The diagrams show logical tables and declared relationship structure; the SQL DDL remains authoritative for composite keys, CHECK constraints, triggers, partitions and indexes.

## Inventory

- 31 logical base tables (14 core, 3 weather, 9 ML, 5 forecasting).
- 6 DEFAULT partition children.
- 37 CREATE TABLE relations total.
- 15 Analytics views.
- 5 schemas: core, weather, ml, forecasting, analytics.
