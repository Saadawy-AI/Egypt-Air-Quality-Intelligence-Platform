# ML Historical Source Feasibility — Azure EAQI

**Date:** 2026-12-09  
**Status:** source investigation; no ML training or ML Gold publication performed.

## Executive decision

The controlled Azure Bronze replay has succeeded and all 18,186 source records were persisted into an isolated Silver ML replay namespace with zero quarantined rows. The follow-up temporal profile confirms that 18,144 Air Quality + Weather records are seven snapshots of only 48 valid-time hours, not a historical training series.

A separate local OpenAQ staging file contains 20,031 PM2.5 measurements from three sensors, all in Cairo; it is not currently part of Azure ADLS Bronze. A second recent file adds only two new measurement identities because 701 of its 703 records exactly overlap the historical file. This cohort can support Cairo-only observational validation after provenance and spatial assignment are formalized, but it cannot provide 27-governorate labels.

The strongest historical modeled target candidate is **CAMS Global Reanalysis EAC4 PM2.5**: 3-hourly global gridded data, 0.75° resolution, temporal coverage 2003–2025 in the current ADS catalogue. It is a reanalysis estimate, not a regulatory monitor observation. It can supply a consistent historical PM2.5 target cohort for all governorates, subject to ADS access, data QA, and spatial aggregation qualification.

## 1. Azure Bronze → Silver replay — completed

- Bronze source root: `abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi`
- Isolated Silver replay root: `abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi/ml_source_replay_v1/run_id=bronze_replay_20261209_v1`
- Databricks Job ID: `825445820540290`
- Run ID: `169057613818285`
- Result: `SUCCESS`

| Dataset | Bronze rows | Silver accepted | Quarantined | Governorates | Extraction runs |
|---|---:|---:|---:|---:|---:|
| air_quality | 9,072 | 9,072 | 0 | 27 | 7 |
| weather | 9,072 | 9,072 | 0 | 27 | 7 |
| openaq_measurements | 42 | 42 | 0 | 1 | 6 |
| **Total** | **18,186** | **18,186** | **0** | — | — |

Each accepted Silver row retains its source envelope, extraction run, retrieval timestamp, batch reference, response hash, payload hash, valid time, local Cairo time, and period code. The replay writes only to the isolated versioned namespace; canonical Silver streams/checkpoints and all Gold domains were untouched.

## 2. Temporal profile of replayed Air Quality and Weather

Databricks temporal profile Job ID `846219219044570`, Run ID `190090251205308`, completed `SUCCESS`.

- Air Quality: 9,072 rows, 27 governorates, 48 distinct valid-time hours, 7 extraction runs.
- Weather: 9,072 rows, 27 governorates, 48 distinct valid-time hours, 7 extraction runs.
- Every governorate/valid-hour combination has exactly 7 snapshots from 7 extraction runs and 7 distinct response hashes.
- Each extraction run contains 1,296 rows and covers the same UTC window: 2026-12-08 00:00 through 2026-12-09 23:00.
- Air Quality has non-null US AQI and PM2.5 on all 9,072 records; US AQI range 34–627 and PM2.5 range 3.5–196.5 µg/m³.
- Local three-period coverage is incomplete at the window edges: first Cairo-local date begins with 6 hours in 00–08; final date contains only 2 hours in 00–08.
- Retrieval-to-valid-time difference ranges from -23.42 to +32.29 hours (median +3.285 hours). Some valid timestamps precede retrieval; they cannot be treated as future forecast features at that retrieval time.
- Air Quality metadata records `native_model_interval_seconds=3600`; Weather has no value in that metadata field. This metadata alone does not prove the underlying provider's native cadence or vintage semantics.

**Conclusion:** repeated forecast snapshots are useful for lineage, ingestion and response-stability analysis, but not as independent training labels. For any historical backtest, only values valid after a verified issue/availability time may be treated as forecast features.

## 3. Additional local OpenAQ staging cohort — not yet in Azure Bronze

Files profiled:
- `data/staging/openaq_pm25_historical.jsonl`: 20,031 valid JSONL rows, 13.35 MB, zero malformed lines.
- `data/staging/openaq_pm25_recent_30d_20261123.jsonl`: 703 valid JSONL rows, zero malformed lines.

Historical file profile:
- Three sensors across three OpenAQ location/sensor combinations.
- Event-time range 2022-06-20 19:00 UTC through 2026-11-23 02:00 UTC.
- 34 distinct calendar months represented.
- 18,220 records already carry `governorate=Cairo`; 1,811 are missing governorate.
- CAPMAS Admin-1 GeoJSON contains 27 governorate polygons. Point-in-polygon audit maps all 1,811 unassigned historical records to Cairo, with exactly one polygon match per point. The 703 recent-file records also map to Cairo.

Sensor cohorts:
| Location / sensor | Rows | Event-time range | Months | Days with data |
|---|---:|---|---:|---:|
| Cairo / sensor 7041505 | 11,854 | 2023-09-25 → 2025-03-04 | 19 | 508 |
| Cairo / sensor 2003558 | 6,366 | 2022-06-20 → 2023-09-25 | 13 | 284 |
| Walkthru Earth Main / sensor 17538372 | 1,811 | 2026-09-07 → 2026-11-23 | 3 | 78 |

Cross-file identity check:
- 703 recent-file identities compared with the 20,031 historical-file identities.
- 701 exact identity/content overlaps.
- 0 conflicting overlaps.
- 2 new identities in the recent file.
- The combined unique total is therefore 20,033, not 20,734.

**Use:** retain as a separate Cairo observational cohort for site-level validation and error analysis, after formal source provenance and polygon assignment. Do not treat these three sensors as a representative 27-governorate training target. The time series is discontinuous and contains a large gap between March 2025 and September 2026. Sensor calibration, siting, representativeness and quality flags must be qualified before using it as a primary label source.

**Current placement:** these JSONL files are local staging files, not part of the audited Azure Bronze dataset. They have not been uploaded to Azure or published to Silver/Gold. The existing local loader's dry-run accepted all 20,031 rows with zero duplicates/conflicts/invalid rows against its current local published index, but that dry-run does not prove Azure Bronze/Silver deduplication.

## 4. Historical modeled target candidate: CAMS Global Reanalysis EAC4

Current official ADS catalogue describes EAC4 as:
- Global atmospheric-composition reanalysis, 0.75° × 0.75° (~80 km) horizontal resolution.
- 3-hourly temporal resolution.
- Temporal coverage 2003–2025 in the current ADS catalogue.
- Includes surface PM2.5 (particulate matter d < 2.5 µm) in kg m⁻³.
- Released with a several-month delay and updated periodically.
- Built by assimilating observations into an atmospheric model; globally complete estimates are provided where direct observations are sparse.

This is a much stronger historical PM2.5 label candidate than the present two-day Open-Meteo forecast snapshot. It remains a **modeled reanalysis target**, not a ground-truth monitor measurement and not an AQI index by itself.

Recommended spatial processing:
1. Download only the Egypt bounding box and required surface PM2.5 variable/time range from ADS.
2. Preserve the native 0.75° grid and original GRIB/NetCDF files in a dedicated raw Bronze source namespace.
3. Apply unit conversion from kg m⁻³ to µg m⁻³ (multiply by 1,000,000), recording source units and conversion metadata.
4. Use the CAPMAS 27 governorate polygons for area-weighted grid-cell aggregation. Preserve grid-cell coverage and flag small governorates represented by very few cells; do not imply station-level accuracy.
5. Write a distinct Silver cohort such as `cams_eac4_pm25_reanalysis`, with native 3-hour timestamps and source version/release metadata.
6. Create a separate ML Gold target candidate only after spatial coverage, temporal completeness, nonnegative values, unit consistency, and source-release checks pass.

Do not merge EAC4 reanalysis with Open-Meteo CAMS Global forecast values or OpenAQ observations as if they were one homogeneous label. Store `source_cohort` and `target_semantics` explicitly.

## 5. Archived CAMS Global forecast runs — forecast features and benchmark

The CAMS Global atmospheric-composition forecast archive is also available through ADS. Official documentation describes a global 0.4° × 0.4° grid, forecast cycles at 00 and 12 UTC, hourly surface fields, and a five-day forecast horizon. PM2.5 is among the available surface variables. Historical forecast data are available from 2015 onward in the current ADS catalogue.

Use this source for:
- Reconstructing past CAMS forecast values with a documented initialization cycle and lead time.
- Benchmarking provider forecast skill against a separately defined verifying target.
- Training bias-correction or residual models for lead times supported by the archived runs.

Do not use forecast outputs as their own verifying labels. Pair forecasts with a separately defined target cohort (EAC4 reanalysis for modeled verification, and OpenAQ where valid station observations exist). Preserve model cycle, forecast lead, valid time, retrieval/availability time, grid coordinates and dataset version.

## 6. Seven-day forecast design implications

- EAC4 can provide long historical PM2.5 target depth, but it is retrospective reanalysis and is not available as an operational seven-day forecast.
- Archived CAMS Global forecasts provide up to five days, not seven.
- Historical weather forecast archives can provide point-in-time weather covariates over longer lead times, but they do not replace pollution targets.
- The approved seven-day product therefore needs explicit lead-time-specific validation, especially days 6–7. Do not copy or extrapolate CAMS values to fill missing dates.
- The current direct Open-Meteo Air Quality endpoint remains a provider baseline only for the non-null portion of its horizon.

## 7. AQI label semantics — must be resolved before training

EAC4 provides pollutant concentrations, not a precomputed US AQI. A PM2.5-only target can produce a PM2.5-derived AQI sub-index only when the correct concentration averaging window and breakpoint standard are applied. It must not be labeled full US AQI if other pollutant sub-indices are absent. The approved three 8-hour periods are product display windows; they are not automatically equivalent to the regulatory/standard averaging windows used by AQI calculations.

Recommended target separation:
- Primary numeric target: period-level PM2.5 concentration (µg m⁻³), with documented mean/max and native-sample coverage.
- Derived display metric: PM2.5-based severity category with explicit methodology and disclaimer; call it a PM2.5 severity indicator unless the full official AQI calculation is implemented.
- If full US AQI is required, implement the applicable pollutant-specific averaging windows and sub-index calculation from sufficiently complete pollutant inputs, then validate against the provider's AQI output.

## 8. Current release gates

| Gate | Status |
|---|---|
| Bronze replay into isolated Silver namespace | PASS — 18,186/18,186 accepted, zero quarantined |
| Silver replay read-back count checks | PASS — accepted counts match input |
| Existing AQI/Weather historical depth | FAIL — only 48 valid-time hours, seven repeated snapshots |
| 27-governorate OpenAQ historical observations | FAIL — available staging cohort is Cairo only |
| Cairo OpenAQ cohort for site-level validation | CONDITIONAL — 20,033 unique identities across local files; not yet in Azure |
| Historical multi-governorate PM2.5 target from EAC4 | CANDIDATE — ADS access and data qualification required |
| Archived CAMS forecast vintages | CANDIDATE — ADS retrieval and issue-time pipeline required |
| Seven-day model qualification | BLOCKED — must validate lead times 1–7 separately |
| ML training / registration / ML Gold publication | BLOCKED |

## 9. Next implementation steps

1. Confirm ADS account/API access and store the credential in Azure Key Vault/Databricks secret scope; never put it in notebooks, source control or logs.
2. Run a small EAC4 pilot for a short time window and Egypt bounding box, downloading only surface PM2.5. Validate GRIB/NetCDF decoding, coordinates, units, timestamps and data volume before a full historical backfill.
3. Run a separate CAMS forecast archive pilot for one 00 UTC and one 12 UTC cycle, validating PM2.5 availability, lead times, cycle timestamps and grid geometry.
4. Build a dedicated Bronze batch-ingestion path for EAC4 and archived forecasts, then PySpark Silver transformations; keep current streaming jobs/checkpoints untouched.
5. Upload the local OpenAQ historical cohort as its own backfill batch only after applying the CAPMAS polygon mapping, recording the mapping method, adding transparent batch lineage, and checking it against Azure's existing 42 records.
6. Rebuild the ML target contract around PM2.5 concentration first, and finalize the AQI/severity derivation before notebooks 01–09 begin training.

**Final decision:** continue with Azure-native EAC4 historical PM2.5 acquisition as the primary historical target candidate, archived CAMS forecast vintages as forecast features/benchmarks, and OpenAQ as Cairo-only observational validation. Keep ML training blocked until the pilot proves data access, spatial coverage, time semantics and target methodology.