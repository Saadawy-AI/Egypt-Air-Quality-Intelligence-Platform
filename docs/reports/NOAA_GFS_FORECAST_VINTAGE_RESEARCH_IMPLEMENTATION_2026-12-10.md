# NOAA GFS Forecast-Vintage Alternative — Implementation Checkpoint
Date: 2026-12-10

## Approved research direction

The user approved replacing the wait for CHMESR observations with a separate research track:
- CAMS EAC4 PM2.5 and PM10 remain modeled-reanalysis targets.
- NOAA GFS forecast meteorology is the candidate predictor source.
- Intended forecast horizon: 7 days (168 hours).
- CHMESR is retained as a future independent validation source.
- This track is research-only and is not an operational air-quality forecast.

## What was verified on the project computer

1. Existing EAC4 research feature cohort:
   - 117,990 rows, 47 features, 27 governorates.
   - 2024-01-01 through 2025-12-31.
   - 58,995 rows per pollutant.
   - Targets are explicitly marked as modeled reanalysis values.
   - Existing EAC4 lagged features are not point-in-time eligible for operational forecasting.
2. NOAA ARL READY public archive endpoint is reachable.
3. S3 object listings confirmed archive objects for 2024-01-15 and 2025-12-31.
4. Each checked daily object is 2,898,905,680 bytes (~2.90 GB).
5. A 64-byte HTTP range probe identified an ARL packed header, not a direct GRIB2 message.
6. Local environment has xarray, but no eccodes, cfgrib, or pygrib package was detected.
7. No archive object was downloaded; downloaded archive bytes = 0.

## Important correction to the initial proposal

The NOAA ARL READY gfs0p25 archive is not a practical direct input to the existing GRIB2-based ML pipeline:
- Its daily objects are about 2.90 GB.
- The probed object is in ARL packed format.
- A complete 2024–2025 pull would be unnecessarily large and would require an ARL-specific decoder.
Therefore, do not bulk-download this archive and do not treat it as qualified GFS forecast-vintage data.

The official UCAR GDEX historical GFS dataset describes 0.25-degree GFS forecast grids in GRIB2, with four daily initialization cycles and forecast output through 384 hours. Its historical period covers the required 2024–2025 interval. A supported selective retrieval route (Egypt-area subset, selected variables and lead times) must be confirmed before ingestion. Official dataset: https://gdex.ucar.edu/datasets/d084001/

NOAA's READY archive documentation confirms the quarter-degree archive coverage starts in June 2019. Official archive documentation: https://www.ready.noaa.gov/archives.php

## Contract and code added

- ml/contracts/noaa_gfs_forecast_vintage_v1.yaml
  - Defines the distinct source cohort, target semantics, 168-hour horizon, required run/lead/valid-time and availability lineage, and fail-closed release gate.
- scripts/audit_noaa_gfs_archive_feasibility.py
  - Read-only S3 listing probe; it does not download large archive objects.
- docs/reports/NOAA_GFS_ARL_ARCHIVE_PROBE_2026-12-10.json
  - Reproducible metadata probe output.

## Current gate decision

BLOCKED_SOURCE_ARCHIVE_INGESTION_NOT_QUALIFIED

This is a source-access/format blocker, not a CHMESR permission blocker.

Before any model fitting:
1. Confirm selective historical GRIB2 access from UCAR GDEX or another official NOAA/NCEP archive.
2. Retrieve a small Egypt-area pilot for multiple cycles and lead times.
3. Validate forecast run, lead, valid time, variables, units, model-version lineage, raw hashes, and provider availability semantics.
4. Join forecast features to EAC4 targets only as a clearly labeled modeled-reanalysis emulation task.
5. Freeze and hash the combined cohort, then bind a separate research-only approval to that exact manifest.

## Non-actions

- No NOAA archive files downloaded.
- No Open-Meteo API request made.
- No CAMS/CHMESR data mixed.
- No model fitting or hyperparameter tuning performed.
- No Databricks/Azure/paid compute, registry, deployment, Git commit, or Git push.
