# EAQI Gold Analytics — Monthly Governorate PM2.5 Ranking

## Active Gold domains

The Gold layer now contains two separate products:

1. Monthly PM2.5 Analytics — the Star Schema documented here.
2. Hourly governorate AQI Monitoring — a separate Star Schema documented in ../AQI_METHODOLOGY_AND_PIPELINE.md.

General hourly pollutant-concentration Analytics and ML remain parked. AQI index points are not concentration measurements and must not be mixed into the monthly PM2.5 fact.

## Monthly Analytics scope

The monthly fact supports one business output: rank Egypt's 27 governorates by day-weighted PM2.5 concentration over the latest 12 complete Cairo-calendar months. The current incomplete month is excluded.

- Pollutant: PM2.5.
- Canonical concentration unit: μg/m³.
- Period: 2025-12-01 through 2026-11-30.
- Grain: Month × Governorate × Metric × Source.
- Fact rows: 324 (27 governorates × 12 months).
- Ranking rows: 27.
- Minimum monthly temporal coverage: 96.7742%.
- Minimum monthly spatial coverage: 100%.
- All 324 monthly rows pass the 95% temporal and spatial eligibility thresholds.

## Timezone and calendar contract

Africa/Cairo is the only reporting and operational timezone for the project.

- Source timestamps and absolute event instants remain canonical UTC in Bronze/Silver and lineage.
- Convert UTC instants to Africa/Cairo before deriving a daily/monthly business date.
- Do not use a fixed UTC+2 or UTC+3 offset. Use IANA zone rules.
- Cairo local days can contain 23, 24 or 25 hourly instants around daylight-saving transitions.
- Each cell-day is eligible only when at least 95% of the expected local-day hourly instants are valid.
- All dashboard, report, log and publication timestamps are shown in Cairo time.

Open-Meteo is requested in UTC intentionally: it provides unambiguous absolute hourly instants across DST. The pipeline projects those instants into Cairo at the business-calendar boundary. This does not make UTC the project's reporting timezone.

See ../TIMEZONE_POLICY.md for the complete contract.

## Aggregation policy

1. Parse the preserved hourly CAMS source arrays as UTC event instants.
2. Project each instant into Africa/Cairo and derive its local calendar date.
3. For each governorate grid cell and Cairo-local day, calculate a daily PM2.5 mean only if at least 95% of that day's expected hours are valid.
4. For each governorate and day, calculate an area-weighted spatial mean across eligible grid cells assigned to that governorate.
5. For each governorate and month, aggregate eligible daily governorate means. average_value is the mean across valid days; sum_daily_average_value preserves the daily numerator so a 12-month mean is day-weighted.
6. Publish a monthly fact row only when monthly temporal coverage is at least 95% of calendar days and spatial coverage is at least 95% of expected governorate grid cells.

The first and last reporting-window days do not contain a full Cairo calendar day in the preserved UTC source window; the 95% per-cell hourly rule excludes those two partial edge days. Their months remain eligible because monthly temporal coverage stays above 95%.

## Star schema

Active DWH implementation: PySpark DataFrame API transformations on Azure Databricks Serverless, persisted as Delta Lake tables in ADLS Gen2 Gold and registered in Unity Catalog. PostgreSQL is not used for analytical storage or transformations.

Exactly one monthly fact and four dimensions:
- fact_governorate_air_quality_monthly
- dim_date — month-level rows only; month_start_date/month_end_date represent Cairo calendar months
- dim_governorate
- dim_metric
- dim_data_source

Fact measures:
- sum_daily_average_value
- average_value
- min_value
- max_value
- valid_day_count, expected_day_count, temporal_coverage_pct
- grid_cell_count, expected_grid_cell_count, spatial_coverage_pct

There is no hour dimension or hourly concentration fact in this monthly Analytics schema. The separate AQI monitoring model has its own hourly time dimension and fact.

## Ranking definition

- Period: latest 12 complete Cairo calendar months.
- 12-month mean: SUM(sum_daily_average_value) / SUM(valid_day_count).
- Eligibility: exactly 12 monthly fact rows, each with temporal coverage >= 95% and spatial coverage >= 95%.
- Ranking: RANK() OVER (ORDER BY pm25_average_12m DESC); ties share a rank.
- Ranking is computed dynamically in PySpark and is not stored as a fact attribute.
- Do not rank governorates with incomplete coverage.

## Spatial weighting

CAMS Global grid cells are approximately 0.4° (~45 km). For an area-weighted governorate mean, each cell's area weight is proportional to:

sin(latitude_north) - sin(latitude_south)

with latitude bounds converted to radians. This corrects for latitude-dependent cell area on a regular latitude/longitude grid. Spatial assignment uses CAPMAS governorate polygons and cell-centre-in-polygon. Shared/ambiguous cells must be reconciled and not double-counted across governorates.

## Source semantics and caveats

The historical source is Open-Meteo CAMS Global PM2.5. This is atmospheric model output, not a ground monitoring observation and not a regulatory-certified station measurement. Keep it distinct from OpenAQ ground observations in dim_data_source and dashboard labels.

## PySpark source-preparation implementation

The Databricks Serverless PySpark pipeline reads the preserved hourly CAMS JSON.GZ batches and the CAPMAS-derived cell/governorate mapping from the workspace stage. PySpark performs:
- hourly array expansion and UTC event-time parsing;
- UTC-to-Africa/Cairo projection;
- local calendar construction with DST-aware expected hour counts;
- 95% per-cell local-day hourly completeness;
- daily grid-cell means;
- CAPMAS polygon-derived spatial assignment;
- latitude-band area-weighted daily governorate means;
- monthly aggregation and temporal/spatial coverage;
- validation of 324 monthly fact rows;
- Delta Silver publication.

The old UTC-day baseline is retained for informational comparison only. Its differences are expected after the Cairo calendar cutover and are not a pass/fail target.

## Unity Catalog registration

Monthly Analytics products are registered as external Delta tables:
- Catalog: eaqi_databricks_workspace
- Schema: default
- Tables: eaqi_dim_date, eaqi_dim_governorate, eaqi_dim_metric, eaqi_dim_data_source, eaqi_fact_governorate_air_quality_monthly, eaqi_vw_governorate_pollution_ranking_12m.

The separate AQI monitoring product registers six additional tables in the same namespace. Unity Catalog owns metadata; Delta data remains in ADLS Gen2.

## Gold publication status

- Publisher notebook: /Shared/eaqi/notebooks/governorate_monthly_analytics_v1
- Source: 04_Big_Data_Processing/Gold/Monthly/publish_governorate_monthly_gold.py
- Publisher job ID: 823616020007830
- Latest successful job run ID: 432116614694167
- Latest successful task run ID: 786253091090702
- Read-after-write counts: 324 fact rows, 12 date rows, 27 governorate rows, 1 metric row, 1 source row, and 27 ranking rows.
- Gold root: abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/analytics/governorate_pollution_monthly/v1/
- Unity Catalog namespace: eaqi_databricks_workspace.default

The publisher uses Delta overwrite mode for complete snapshots, so retries are idempotent and do not append duplicate facts. The manifest is written after table-level validation and read-after-write checks.

## Streamlit consumer snapshot

The dashboard reads a compact JSON snapshot exported from the published Delta ranking table; it does not connect to PostgreSQL or recompute DWH transformations.

- Export notebook: /Shared/eaqi/notebooks/export_governorate_ranking_snapshot
- Export job ID: 15471607376558
- Local consumer snapshot: data/analytics/ranking_snapshot.json
- Refresh command: python scripts/refresh_governorate_analytics_snapshot.py

The snapshot contains all 27 governorates, reporting period, Cairo publication timestamp, source caveat, row counts and validation status. The dashboard displays the publication time in Cairo.

## PostgreSQL boundary

PostgreSQL OLAP, its analytics schema, loaders, status API, containers, volumes and private network have been retired. PostgreSQL remains only for operational OLTP; Airflow metadata remains in its own PostgreSQL service and volume.

## Implementation status

- Monthly PM2.5 Star Schema and ranking are implemented in PySpark and published as Delta Lake tables in ADLS Gen2 Gold.
- Raw-to-monthly source preparation is performed in Databricks Serverless PySpark.
- Monthly temporal/spatial coverage gates pass for all 324 fact rows.
- The separate hourly AQI monitoring Star Schema is active and published.
- General hourly pollutant-concentration Analytics and ML remain parked.
- Existing unrelated Bronze/Silver/Gold paths, raw source batches and checkpoints are preserved.
- No Classic Compute or SQL Warehouse is used.
- No Git commit or push has been made.
