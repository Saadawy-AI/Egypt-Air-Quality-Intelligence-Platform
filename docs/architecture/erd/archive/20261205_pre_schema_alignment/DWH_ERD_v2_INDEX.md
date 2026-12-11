# DWH ERD v2 — Diagram Pack

Canonical SQL: `postgres/olap/schema.sql`  
Seed data: `postgres/olap/seed_dimensions.sql`  
Design guide: `postgres/olap/README.md`

## Master file

- `DWH_OLAP_ERD_v2_MASTER.drawio` — one editable four-page draw.io file containing all schema diagrams.

## Editable draw.io diagrams

1. `DWH_ERD_v2_CORE.drawio` — 10 Core dimensions, 3 air-quality facts and the referenced ML model-version entity.
2. `DWH_ERD_v2_WEATHER.drawio` — 3 weather facts and their conformed dimensions.
3. `DWH_ERD_v2_ML.drawio` — 10 ML governance tables.
4. `DWH_ERD_v2_FORECASTING.drawio` — provider forecasts, hourly/period ML forecasts and verification.

Each editable diagram has a same-name `.mmd` source. The diagrams show logical tables and declared relationship structure; the SQL DDL remains authoritative for composite keys, CHECK constraints, triggers, partitions and indexes.

## Inventory

- 31 logical base tables.
- 6 DEFAULT partition children.
- 37 CREATE TABLE relations total.
- 15 Analytics views.
- 5 schemas: core, weather, ml, forecasting, analytics.
