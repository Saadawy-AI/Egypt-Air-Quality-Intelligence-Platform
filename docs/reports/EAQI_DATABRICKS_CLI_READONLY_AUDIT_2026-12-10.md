# EAQI Databricks CLI — Read-Only Dataset Inventory

**Date:** 10 December 2026
**CLI:** Databricks CLI v1.30.0
**Profile:** EAQI-READONLY
**Execution scope:** authenticated metadata inspection only.

## Connectivity

- Databricks CLI executable is installed under the current Windows user's WinGet Links directory.
- Workspace authentication succeeded with the existing EAQI-READONLY profile.
- The Unity Catalog metadata APIs were reachable.
- Credentials and tokens were not printed or copied into the repository.

## Compute state

- SQL warehouse: Serverless Starter Warehouse (48eb615fc76472fa) was STOPPED at inspection.
- Active clusters: 0.
- Recent cluster records returned: 7, all TERMINATED.
- No warehouse was started, no cluster/job was run, and no SQL Statement Execution API request was submitted.

## Unity Catalog inventory

- Project catalog: eaqi_databricks_workspace.
- Visible schemas: default and information_schema.
- Tables in the project default schema: 16.

### Relevant table metadata

| Table | Metadata-level contents | Fit for requested training dataset |
|---|---|---|
| silver_cams_eac4_governorate_pm25 | PM2.5 concentration only; no PM10 field in its registered schema | Not sufficient; retrospective EAC4, single pollutant |
| eaqi_fact_governorate_pm25_reanalysis_3hourly | PM2.5 3-hourly governorate aggregates; source fields identify CAMS EAC4 reanalysis | Research target candidate only; no PM10 counterpart registered in this schema |
| eaqi_vw_governorate_aqi_forecast_48h | Hourly AQI/subindices (aqi_pm25, aqi_pm10) and forecast lineage fields; forecast horizon field | 48-hour AQI/subindex view, not five-day PM concentration labels |
| eaqi_fact_governorate_aqi_hourly | Hourly overall AQI and pollutant subindices, plus retrieval/run metadata | AQI product, not raw PM2.5/PM10 concentration target |
| eaqi_fact_governorate_air_quality_monthly | Monthly generic metric aggregates with coverage fields | Monthly grain cannot supply the requested three daily periods |
| eaqi_fact_governorate_pm25_reanalysis_daily/monthly | Daily/monthly PM2.5 reanalysis aggregates | Retrospective PM2.5 only; not a complete two-pollutant three-period training cohort |

The generic monthly metric fact and its metric dimension may contain additional pollutant metrics, but metadata inspection alone does not establish their values or exact semantics. Determining those requires a SQL read.

## Decision for Step 2

Databricks CLI is installed and authenticated. The catalog metadata does not expose a complete five-day, two-pollutant, three-period historical training source. In particular:

1. The dedicated EAC4 concentration tables exposed in the catalog are PM2.5-only.
2. The 48-hour forecast view stores AQI/subindex values, not PM concentration targets, and is shorter than the five-day requirement.
3. The monthly metric fact has insufficient temporal grain for the product.
4. No registered five-day governorate-level PM2.5 + PM10 forecast dataset was found in the project default schema.

The local research candidate built in data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1/ therefore remains the most complete five-day cohort available, but it remains research/emulation-only: its labels are CAMS EAC4 modeled reanalysis and historical NOAA GFS provider-availability time is unverified.

## Next compute-dependent inspection

The only visible SQL warehouse was stopped. To establish whether the generic monthly metric fact contains reusable PM10 history and to verify row-level source coverage, the next step requires read-only SQL statements on the Serverless Starter Warehouse. Starting or waking that warehouse can incur Databricks/cloud charges.

No such SQL was run in this audit. This report intentionally stops before starting compute or changing cloud resources.
