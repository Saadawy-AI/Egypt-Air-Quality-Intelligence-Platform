# EAQI ML Data Readiness — 2026-12-09

## Decision

**Research feature engineering is feasible; model training and production use are not yet approved.** This assessment used an isolated historical OpenAQ research snapshot. It did not read/write Gold, publish data, train a model, or modify Databricks jobs.

## Source and coverage

- 18,217 hourly research rows after source identity filtering and aggregation.
- Geography: Cairo only; no nationwide/generalization claim is valid.
- Event-time span: 2022-06-20 19:00 UTC through 2025-03-04 11:00 UTC.
- 18,220 raw Cairo PM2.5 source records: all `µg/m³`, all declared `01:00:00` interval.
- 0 duplicate governorate-hour rows in the derived hourly snapshot.
- 76.849% hourly-slot coverage over the full time span; 5,488 missing slots.
- Exact consecutive-hour pairs: 18,093; exact 24-hour pairs: 17,498; exact 168-hour pairs: 16,448.

## Feature feasibility

The existing 17-feature implementation yields **14,912 usable rows** after lag/rolling-window gates, all in Cairo. No feature nulls remain after row eligibility filtering. A chronological unique-timestamp split is feasible: train 10,438; validation 2,237; test 2,237.

## Blocking issues

1. The research Parquet omitted `unit` and source period metadata even though the raw JSONL confirms a consistent `µg/m³` unit and one-hour interval. Carry these fields into the next dataset artifact.
2. Sampled source records show `timestamp` at interval start and `datetime_to` one hour later. This must be reconciled with the Gold `observation_hour_utc` convention before defining the prediction target.
3. The dataset is historical, Cairo-only, and not a validated immutable Gold ML snapshot with full source lineage.

## Next gate

Reconcile timestamp/target alignment against the Gold source contract; preserve source unit and interval metadata; then build a versioned, immutable `Gold/ML` feature snapshot with chronological train/validation/test partitions. Do not train or deploy until that snapshot passes validation.

## Safety / scope

Read-only analysis of local research files only. No production Gold/Silver/Bronze data, Databricks Jobs, checkpoints, PostgreSQL schemas, or model artifacts were changed.
