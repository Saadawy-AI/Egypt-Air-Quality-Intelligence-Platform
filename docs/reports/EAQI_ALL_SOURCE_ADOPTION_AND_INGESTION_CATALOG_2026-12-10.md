# EAQI All-Source Adoption and Ingestion Catalog

**Date:** 2026-12-10
**Status:** Implemented and locally verified; runtime ingestion remains source- and gate-specific.

## Decision implemented

EAQI now has one versioned source catalog covering the data families already present in the workspace, the live API clients, approved partner-delivery sources, reference geography, derived diagnostics and future model candidates.

The broad catalog is separate from `ingestion/sources/SOURCE_REGISTRY`. The latter remains the strict list of only the three live adapters whose client and Event Hubs pipeline code already exists: OpenAQ, Open-Meteo Air Quality and Open-Meteo Weather. This prevents research archives or future candidates from accidentally being triggered by the production hourly ingestion DAG.

## Registered sources

The catalog contains 14 source families:

1. Open-Meteo Air Quality — current provider baseline and forecast-pollutant candidate.
2. Open-Meteo Weather — meteorological predictor candidate.
3. OpenAQ — sparse independent station observations, pending station/sensor QA.
4. Direct CAMS Global Forecast — forecast-vintage research and provider comparison.
5. NOAA GFS — forecast-weather research predictor archive.
6. CAMS EAC4 PM reanalysis — retrospective modeled research targets.
7. CAMS EAC4 auxiliary reanalysis — meteorological, aerosol and trace-gas research covariates.
8. CAMS Global Analysis — parser and analysis comparison only.
9. CHMESR official monitoring — partner file intake pending actual delivery.
10. EEAA official monitoring — partner file intake pending actual delivery; no duplicate authorization request is created.
11. NASA GEOS-CF — alternative model candidate, currently short of the complete five-day period-boundary requirement.
12. ECMWF AIFS-COMPO — future candidate, no qualified machine-readable Egypt cohort currently present.
13. CAPMAS governorate geography — spatial reference dimension only.
14. EAQI cross-source diagnostics — derived QA and comparison assets, never independent observations.

## Safety and modeling constraints

- All sources are adopted for their appropriate role, not treated as equivalent or equally qualified.
- CAMS Global Forecast and Open-Meteo Air Quality share the `cams_global_model_family` independence group. They must not be treated as independent ensemble members by default.
- CAMS EAC4 remains retrospective modeled reanalysis. It is not ground truth and cannot be used as an operational predictor at a historical forecast origin.
- OpenAQ station-point measurements remain reference/validation candidates until sensor identity, units, averaging period, coordinates, QA/calibration, temporal support and data-owner approval pass.
- CHMESR/EEAA are registered for intake under the user's stated authorization basis. The project workspace still has no official station inventory or measurement release; empty templates are not data.
- NOAA GFS can contribute weather predictors, never substitute for PM2.5 or PM10 labels.
- CAPMAS is a spatial dimension, not a pollution predictor or label.
- Derived diagnostics retain source lineage and do not become training labels.
- The operational PM forecast and AQI publication gates remain separate from this source-catalog adoption.

## What is executable now

| Route class | Count | Action |
|---|---:|---|
| Existing API clients | 3 | OpenAQ and Open-Meteo AQ/Weather have code in the runtime ingestion registry. Catalog validation does not trigger them. |
| Local research archives | 5 | CAMS Forecast, NOAA GFS, CAMS EAC4 PM, CAMS EAC4 auxiliary and CAMS Analysis are registered as separate research tracks. |
| Partner delivery pending | 2 | CHMESR and EEAA are registered with the official-station intake templates; actual data files are absent. |
| Candidates not qualified | 2 | NASA GEOS-CF and ECMWF AIFS-COMPO remain blocked pending new source qualification. |
| Reference dimension | 1 | CAPMAS geography is used for spatial joins and aggregation. |
| Derived diagnostics | 1 | EAQI cross-source outputs remain diagnostics, not raw source labels. |

The 3 live clients and 5 local archive tracks are not automatically merged. Local archive source panels and their v9 lineage audits exist, but the most recent multi-source PIT audit still reports zero PIT-ready rows. That prevents an unsafe fused training cohort from being generated from the existing panels.

## Execution boundary

The catalog, Python validation API, unit tests and CLI validator are local code artifacts. This change does not call provider APIs, publish Kafka/Event Hubs messages, launch Airflow or Databricks jobs, start paid cloud compute, train models, publish Forecast Gold, deploy a service, or modify Git history.

Partner file intake waits for actual provider files and release-specific manifest binding. Archive sources remain separate research import paths.

## Files added

- `ingestion/sources/catalog.json`
- `ingestion/sources/catalog.py`
- `ingestion/sources/README.md`
- `testing/unit/ingestion/test_source_catalog.py`
- `scripts/validate_source_catalog.py`
- `data/processed/source_catalog/source_ingestion_readiness_20261210.json`

## Verification

- Source catalog CLI: passed; 14 source families, 3 existing runtime clients.
- Focused source catalog + existing source-registry tests: **13 passed**.
- Full ingestion unit suite: **298 passed, 9 skipped** (PostgreSQL integration tests require an isolated DSN).
- Ruff: passed for all newly added Python files.
- Python compile checks: passed.
- `git diff --check`: passed; only existing Git line-ending normalization warnings were emitted.
- Readiness JSON output was created and its file metadata verified.

No live provider ingestion, Event Hubs publication, Airflow execution, Databricks job, Azure mutation, paid compute, ML training, model registry write, Forecast Gold publication, deployment, Git commit or push occurred.

- Full repository unit suite: **639 passed, 13 skipped**, with one non-blocking Joblib warning about Windows physical-core detection. The suite completed successfully.
