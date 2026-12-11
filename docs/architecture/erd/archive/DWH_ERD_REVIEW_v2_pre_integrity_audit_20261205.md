# DWH ERD Review — v2 target schema — 2026-12-05

## Canonical design

The canonical target DWH is defined by:
- `postgres/olap/schema.sql`
- `postgres/olap/seed_dimensions.sql`
- `postgres/olap/README.md`

The target database is a separate `egypt_air_warehouse` OLAP database. It is not the existing `airquality` application/legacy database. Operations state remains in `egypt_air_operations`; Bronze/Silver/Gold remain data-lake layers.

## Inventory verified from schema.sql

- 5 PostgreSQL schemas: `core`, `weather`, `ml`, `forecasting`, `analytics`.
- 31 logical base-table parents: core 13, weather 3, ml 10, forecasting 5.
- 6 DEFAULT partition child tables for the six hourly partitioned fact parents.
- 37 CREATE TABLE relations in total, including those partition children.
- 15 regular analytics views.
- 3 trigger functions and 4 triggers.
- No dedicated `etl` schema by design.

## ERD deliverables

The four schemas are also combined into the four-page editable file `DWH_OLAP_ERD_v2_MASTER.drawio`. Each page is editable in draw.io and has a matching Mermaid source file:

| Area | Mermaid source | Editable draw.io |
|---|---|---|
| Core dimensions and air-quality facts | `DWH_ERD_v2_CORE.mmd` | `DWH_ERD_v2_CORE.drawio` |
| Weather facts | `DWH_ERD_v2_WEATHER.mmd` | `DWH_ERD_v2_WEATHER.drawio` |
| ML governance | `DWH_ERD_v2_ML.mmd` | `DWH_ERD_v2_ML.drawio` |
| Forecasting | `DWH_ERD_v2_FORECASTING.mmd` | `DWH_ERD_v2_FORECASTING.drawio` |

The diagrams focus on logical parent tables and their relationships. DEFAULT partition children are implementation details and are not drawn as separate business entities.

## Main modeling decisions

1. Ground observations, governorate aggregates and model estimates use separate facts.
2. Air-quality and weather facts remain separate.
3. Station-level facts require source-scoped monitoring location and sensor identities.
4. Composite foreign keys enforce source/location/sensor consistency and enforce ground-observation versus model-output source types.
5. Governorate and monitoring-location dimensions use SCD Type 2 with exclusive end dates and overlap-prevention triggers.
6. AQI categories can only be attached to the overall AQI metric; AQI standard/category remain explicit dimensions.
7. ML model identity, versions, dataset snapshots, feature sets, training runs, evaluations, evaluation metrics, artifacts and deployments are separated.
8. Provider forecasts retain provider model/version, issue time and valid time; ML hourly forecasts and local period forecasts are separate.
9. One verification table supports either hourly or period forecast values using two nullable FKs and a CHECK requiring exactly one. Actual fact lineage is structured metadata because actual values can originate from multiple fact tables.
10. Cairo-local forecast periods use `Africa/Cairo` timezone rules; UTC instants remain authoritative.
11. No operations state, notification workflow, Airflow/Kafka/Spark monitoring or ingestion checkpoints are included in OLAP.

## Validation status

- The previous v1 DDL, seed and README were preserved under `postgres/olap/archive/`.
- The previous v1 Mermaid ERD source was preserved as `DWH_OLAP_ERD_v1_pre_expansion_20261205.mmd`.
- SQL was statically inspected with `sqlparse`: 92 statements, 37 table relations, 15 views, 3 functions, 4 triggers, one BEGIN and one COMMIT.
- No local `psql` executable was found. PostgreSQL execution, seed rerun, constraint behavior and view smoke tests are therefore still pending.
- No live database, Docker container, Azure resource, pipeline, Git history or remote branch was modified.
