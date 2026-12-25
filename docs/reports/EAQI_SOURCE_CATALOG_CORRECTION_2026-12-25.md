# EAQI Data-Source Catalog and Ingestion Semantics Correction

**Review date:** 25 December 2026
**Catalog version:** 1.1.0
**Scope:** Source identity, provider product semantics, runtime adapters, request configuration, variables/units, temporal lineage, geographic coverage, eligibility, and attribution.

## Executive result

The project has three implemented external API adapters, but they are not three equivalent observation feeds:

1. **OpenAQ API v3** supplies station/sensor-reported measurement records. It requires a non-empty OPENAQ_API_KEY and is skipped deliberately when the key is empty. The standard collector calls the measurements endpoint; hourly mean records are a separate hours resource.
2. **Open-Meteo Air Quality API** supplies CAMS Global atmospheric-model output, including pollutant estimates and U.S. AQI fields. These are not ground-station observations.
3. **Open-Meteo Weather Forecast API** supplies provider-selected gridded model forecasts. The client omits the models parameter, so Open-Meteo Best Match selection applies. These are not local station observations.

The platform has a **27-governorate reporting scope**. This does not assert complete coverage by every source or product. Source-specific coverage, operational eligibility, and training-label eligibility remain separate gates.

## Corrections made

### 1. Canonical and mirror catalog alignment

- Bumped the catalog to version 1.1.0.
- Set the project geography target to 27 governorates.
- Replaced the previous global 26-governorate / Damietta exclusion with source-specific coverage evidence.
- Made the runtime ingestion mirror byte-identical to the canonical catalog.
- Added validator checks so Open-Meteo variable lists must match runtime settings exactly.
- Added tests for catalog version, byte-identical copies, API-variable parity, source-specific geography, runtime activation, and eligibility.

### 2. OpenAQ API v3

The adapter queries Egypt using iso=EG, fetches locations and sensors, and retrieves sensor measurements using /v3/sensors/{sensor_id}/measurements.

The default measurement path returns source-reported measurements and preserves their period metadata. It does not guarantee that each returned row is an hourly mean. The separate /v3/sensors/{sensor_id}/hours method is the hourly aggregate route.

The parameter and unit are sensor-specific. The catalog now describes the dynamic sensor.parameter.name field and preserves parameter.units; it does not claim OpenAQ supplies PM2.5 only. Location-level provider, owner, and license/attribution metadata must be retained rather than applying one assumed license to every upstream station.

OpenAQ is optional in the EAQI orchestrator:
- Empty OPENAQ_API_KEY: the source is deliberately skipped while Open-Meteo ingestion can continue.
- Configured key with a failing/invalid source: the ingestion cycle records a source failure.
- Registry membership means an adapter exists; it does not mean data was successfully fetched in every cycle.

The last qualified Egypt inventory remains the **10 December 2026** snapshot:
- 4 locations and 12 sensors.
- 4 PM2.5 sensors and 0 PM10 sensors.
- 0 sensors approved by the complete quality / calibration / coordinate / averaging-period / owner-approval gate.
- 0 training labels promoted and 0 operational PIT predictors approved.

These are historical snapshot counts, not a live inventory for 25 December. A fresh inventory was not obtained during this review because a non-empty OpenAQ API key was unavailable to the read-only inventory check. The frozen snapshot also contained provider coverage.percentCoverage values greater than 100; those values remain raw provider metadata and are not accepted as percentages or QA criteria.

### 3. Open-Meteo Air Quality API

The catalog now matches all **15 variables** requested in OPEN_METEO_AIR_QUALITY_VARIABLES:

- Pollutant/concentration fields: pm10, pm2_5, carbon_monoxide, nitrogen_dioxide, sulphur_dioxide, ozone, dust.
- uv_index.
- U.S. AQI fields: us_aqi, us_aqi_pm2_5, us_aqi_pm10, us_aqi_nitrogen_dioxide, us_aqi_carbon_monoxide, us_aqi_ozone, us_aqi_sulphur_dioxide.

The API uses domains=cams_global, UTC, one past day, and a configured forecast-days request of seven. That request value is not a forecast-availability guarantee. Open-Meteo's published CAMS Global dataset characteristics are 0.4° (~45 km), 3-hourly native resolution, five forecast days, and a 12-hour update cycle. Only the actual returned timestamp range and per-variable completeness may be published.

us_aqi means **United States AQI**, not an Egyptian regulatory AQI. It must be labelled clearly in consumer-facing UI. Pollutant concentrations, UV Index, and AQI sub-indices remain distinct variables and units. Response hourly_units is preserved.

The client's CAMS metadata endpoint is fetched separately from the Air Quality response. The metadata carries latest_model_metadata_not_bound_to_individual_response, so run initialization, availability, and temporal resolution are not an immutable response-bound vintage. Historical snapshots in this project reported a one-hour temporal-resolution value, while the published product page specifies a 3-hourly native product. This discrepancy remains explicit and unresolved; no exact per-response native cadence or run identity is claimed.

A read-only recheck on 10 December 2026 found 48 complete future hours for the seven consumed U.S.-AQI fields at all 27 configured governorate coordinates. This is a dated 48-hour result, not proof of a seven-day complete forecast or current provider availability.

### 4. Open-Meteo Weather Forecast API

The six configured variables are:
- temperature_2m (°C)
- relative_humidity_2m (%)
- wind_speed_10m (km/h)
- wind_direction_10m (degrees)
- surface_pressure (hPa)
- precipitation (mm; preceding-hour accumulation)

The client does not send a models parameter; Open-Meteo's default Best Match selection is used. It requests hourly values in UTC and preserves returned hourly_units, raw response body, request parameters, and HTTP response metadata.

The current adapter explicitly records that provider model/run metadata is not supplied. Provider publication/availability at a historical prediction origin is therefore unverified; the source is not approved as a point-in-time training predictor. A governorate-coordinate forecast is a model grid-cell output, not a station observation or complete areal coverage.

### 5. CAMS and research sources

- Open-Meteo Air Quality and direct CAMS Global Forecast belong to the same CAMS Global model family. They are correlated access paths, not independent ensemble members.
- CAMS EAC4 is retrospective reanalysis. It is not ground truth and is not an operational forecast vintage.
- CAMS Global Analysis is an analysis/diagnostic product, not a forecast vintage.
- NOAA GFS is a research weather-predictor archive; it cannot replace missing PM2.5/PM10 labels.
- CHMESR and EEAA are registered for partner file intake, but station inventories and raw deliveries remain pending.
- NASA GEOS-CF and ECMWF AIFS-COMPO remain unqualified candidates.
- CAPMAS provides geographic reference data, not pollution observations or labels.
- EAQI cross-source diagnostic outputs are derived QA, not independent observations.

### 6. Geographic coverage

- 27 governorates are the platform reporting scope.
- A 10 December 2026 Open-Meteo Air Quality check found 48 consecutive complete future hours for the required seven U.S.-AQI fields at all 27 configured point requests.
- A separate qualified 0.4° direct CAMS Global gridded pilot had cell-centre support in 26 of the 27 governorates; Damietta was absent from that particular grid pilot. This does not remove Damietta from the platform or generalize to OpenAQ and Open-Meteo point requests.
- OpenAQ coverage is sparse station-point coverage, not national or governorate-area coverage.
- CAPMAS geography has a 27-governorate reference scope, which does not imply provider measurements exist for each geography.

### 7. Attribution and licensing

- Open-Meteo output requires source attribution and is governed by CC BY 4.0. Hosted free API usage is non-commercial; commercial use requires an appropriate commercial arrangement.
- OpenAQ's response includes provider/owner and location license metadata. EAQI preserves those records; it does not assume one universal upstream station-data license.

## Code changes

- 01_Data_Sources/Registry/catalog.json
- 01_Data_Sources/Registry/catalog.py
- 02_Data_Ingestion/Collectors/ingestion/sources/catalog.json
- 02_Data_Ingestion/Collectors/ingestion/processors/normalizer.py
- tests/unit/ingestion/test_source_catalog.py
- tests/unit/ingestion/test_provenance_metadata.py

The normalizer now classifies interpolation semantics using native cadence only when model metadata is explicitly bound to the same provider response. If metadata is latest-run metadata retrieved separately, interpolation semantics remain unknown. This avoids deriving response cadence from unrelated or newer provider metadata.

## Verification

- Focused source-catalog and provenance tests: **18 passed**.
- Full ingestion unit suite: **314 passed, 9 skipped**. The 9 skipped cases require a dedicated isolated PostgreSQL identity-registry test DSN.
- Implementation-contract regression tests: **6 passed**.
- Ruff checks for the modified catalog validator, normalizer, and source/provenance tests: passed.
- Portfolio Contact API tests and portfolio smoke tests: passed.
- Portfolio ESLint and production build: passed; all five project case-study pages were statically prerendered.
- Portfolio CV rebuilt as a one-page PDF and visually inspected.
- The ingestion catalog mirror is byte-for-byte identical to the canonical source catalog.
- No live OpenAQ count is asserted for 25 December because a non-empty API key was unavailable to the read-only inventory check.
- No provider ingestion, Kafka/Event Hubs publication, Airflow run, Databricks job, Azure mutation, or ML training was triggered by this correction.
- GitHub CI and production deployment statuses are not asserted in this report until the corresponding commits are pushed and their runs/deployments are inspected.

## Official provider references

- OpenAQ API v3 measurements: https://docs.openaq.org/resources/measurements
- OpenAQ locations and provider/owner/license metadata: https://docs.openaq.org/resources/locations
- Open-Meteo Air Quality API: https://open-meteo.com/en/docs/air-quality-api
- Open-Meteo Weather Forecast API: https://open-meteo.com/en/docs
- Creative Commons Attribution 4.0: https://creativecommons.org/licenses/by/4.0/
