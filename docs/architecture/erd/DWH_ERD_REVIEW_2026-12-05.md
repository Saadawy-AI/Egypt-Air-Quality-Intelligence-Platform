# DWH ERD Review — v2 target schema — 2026-12-05

## Canonical design

The canonical target DWH is defined by:
- `postgres/olap/schema.sql`
- `postgres/olap/seed_dimensions.sql`
- `postgres/olap/README.md`

The target database is a separate `egypt_air_warehouse` OLAP database. It is not the existing `airquality` application/legacy database. Operations state remains in `egypt_air_operations`; Bronze/Silver/Gold remain data-lake layers.

## Inventory verified from schema.sql

- 5 PostgreSQL schemas: `core`, `weather`, `ml`, `forecasting`, `analytics`.
- 31 logical base-table parents: core 14, weather 3, ml 9, forecasting 5.
- 6 DEFAULT partition child tables for the six hourly partitioned fact parents.
- 37 CREATE TABLE relations in total, including those partition children.
- 15 regular analytics views.
- 6 trigger functions and 13 triggers after the integrity hardening pass.
- No dedicated `etl` schema by design.

## ERD deliverables

The four domain schema groups are also combined into the four-page editable file `DWH_OLAP_ERD_v2_MASTER.drawio`. Each page is editable in draw.io and has a matching Mermaid source file:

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
7. ML model identity, versions, dataset snapshots, feature sets, training runs, evaluations, evaluation metrics and artifact metadata are separated. Deployment status and endpoint lifecycle remain operational state in OLTP.
8. Provider forecasts retain provider model/version, issue time and valid time; ML hourly forecasts and local period forecasts are separate.
9. One verification table supports either hourly or period forecast values using two nullable FKs and a CHECK requiring exactly one. Actual fact lineage is structured metadata because actual values can originate from multiple fact tables.
10. Cairo-local forecast periods use `Africa/Cairo` timezone rules; UTC instants remain authoritative.
11. No operations state, notification workflow, Airflow/Kafka/Spark monitoring or ingestion checkpoints are included in OLAP.

## Validation status

- The previous v1 DDL, seed and README were preserved under `postgres/olap/archive/`.
- The previous v1 Mermaid ERD source was preserved as `DWH_OLAP_ERD_v1_pre_expansion_20261205.mmd`.
- The static audit split the DDL into 104 SQL statements and confirmed 37 table relations (31 logical parents + 6 DEFAULT children), 15 views, 6 trigger functions and 13 triggers; no duplicate table/view declarations were found.
- The DDL contains database-side derivation of Cairo-local hourly keys, station-governorate alignment and forecast local-date keys.
- Static reference checks found no missing referenced tables/columns or non-unique explicit FK targets. SQL parentheses and dollar-quoted function bodies are lexically balanced.
- The seed has 7 INSERT statements, each with an ON CONFLICT clause. `python scripts/verify_warehouse_erd.py` passes: all 31 logical DWH tables are represented across the four Mermaid sources, all four editable Draw.io diagrams have valid XML and non-dangling edge references, and the four-page master contains the aligned diagrams. The Gold batch-lineage registry is included; the nonexistent OLAP model-deployment table and forecast deployment FK were removed from the diagrams.
- Fresh-bootstrap runtime validation passed on two isolated PostgreSQL 16 test containers: OLTP schema, OLAP schema, warehouse seed and a second idempotent seed execution completed successfully. All 15 analytics views compiled with `SELECT * ... LIMIT 0`.
- Live separation verification passed: OLTP has 11 operational tables; OLAP has 37 table relations and 15 analytics views; each application role exists only on its assigned PostgreSQL server. Gold reconciliation passed for 193/193 batches with zero mismatches.
- The anomaly detector completed a successful cycle after the warehouse view-label migration. Analytics and operations Streamlit AppTests passed with zero exceptions. Airflow reports five DAGs and zero import errors.
- Full Python regression suite: 197 passed, 4 dependency deprecation warnings, 3 subtests passed. `docker compose config -q`, Ruff checks on the changed Python files and `git diff --check` passed after cleanup.
- These checks validate the local implementation, not Azure readiness or all production acceptance gates. Historical operational-data migration, concurrent SCD2 race-condition tests, upstream Cairo wall-clock boundary handling, production seven-day air-quality/weather forecast generation and completeness, partition maintenance under load and Azure provisioning remain outstanding. Sequential negative FK/source-type/AQI-trigger, SCD2-overlap and 2026 DST trigger checks passed in disposable PostgreSQL 16 test databases. The live warehouse currently has no forecast runs or forecast-value rows.
