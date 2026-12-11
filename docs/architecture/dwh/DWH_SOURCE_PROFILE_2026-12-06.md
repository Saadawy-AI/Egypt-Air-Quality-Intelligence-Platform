> **Historical audit note — 2026-12-08:** This profile originally inspected the PostgreSQL OLAP seed. That seed and the PostgreSQL OLAP database have since been removed. The verified CAPMAS 2017 governorate code mapping now lives in contracts/governorate_crosswalk_v0.1.yaml and is used directly by the PySpark monthly Analytics publisher.

# DWH Source Data Profile & Readiness Findings — 2026-12-06

## Scope

Read-only audit of the current local Parquet snapshot, ingestion normalization code, OpenAQ v3 location metadata, source settings, the existing OLAP seed reference data, and the Azure ADLS Gen2 access path. No ingestion source code, DWH SQL schema, database, or existing lake data was changed by this audit.

## 1. Current Parquet inventory

All Parquet files in the active datasets below were read successfully during this pass. Counts are from the local snapshot on 2026-12-06 and will change as ingestion continues.

| Layer / dataset | Parquet files | Rows | Notes |
|---|---:|---:|---|
| Bronze / air_quality | 1,363 | 163,628 | Raw Kafka envelopes: Open-Meteo AQ |
| Bronze / openaq_measurements | 161 | 1,096 | Raw OpenAQ messages |
| Bronze / weather | 524 | 162,470 | Raw Open-Meteo weather messages |
| Silver / air_quality | 817 | 7,129 | Open-Meteo model output |
| Silver / openaq_measurements | 173 | 20,429 | Historical backfill plus streaming rows |
| Silver / weather | 760 | 7,128 | Open-Meteo model output |
| Silver / archive | 1 | Not included | Historical repair archive; exclude from active DWH source scan |
| Gold / hourly_measurements_v4 | 883 | Not profiled here | Current Gold aggregate path; not Silver DWH input |

Bronze row counts above are raw envelopes and should not be compared directly with Silver record counts as a one-to-one reconciliation. The OpenAQ Silver total includes a historical backfill.

### Silver schema and identity checks

- All 37,361 active Silver records had a non-null `record_id`.
- No duplicate `record_id` was found within the three active Silver datasets in this snapshot.
- No Parquet read errors were found.
- Air quality and weather each had one observed schema variant.
- OpenAQ has **two schema variants**:
  - 172 streaming files: `record_id NOT NULL`, timestamp precision `ns`, no top-level `ingestion_date` or `batch_id`.
  - 1 historical backfill file: nullable field declaration for `record_id`, timestamp precision `us`, and additional `ingestion_date` and `batch_id` fields.
- The historical file had zero null IDs and zero duplicate IDs at the row level. `pyarrow.unify_schemas(..., promote_options='permissive')` successfully unified and read all 20,429 rows from all 173 files. The unified `event_time` is `timestamp[ns]`; `record_id` remains nullable in the merged schema declaration even though every current value is non-null; `ingestion_date` and `batch_id` are optional fields.
- A repeatable check is now available at `scripts/verify_dwh_source_schema_compatibility.py`. The DWH reader should use permissive schema union, assert `record_id` non-null/unique, and project an explicit canonical output schema; the source Parquet files should remain untouched.
- Silver `data` and `metadata` are string-valued maps. DWH measures, units, codes and source lineage must be explicitly materialized into typed columns; do not rely on inferred map values.

## 2. OpenAQ source verification

The OpenAQ v3 API was queried for the three location IDs present in Silver. The API response matched the stored coordinates; therefore, the suspicious coordinate is **not an axis swap introduced by the local normalizer**. It is provider-supplied metadata and must not be silently corrected.

| Location ID | Name | Provider | Owner | API coordinates (lat, lon) | Monitor | License |
|---|---|---|---|---|---|---|
| 352828 | Cairo | AirNow | Unknown Governmental Organization | 31.23378, 30.04102 | Yes | US Public Domain |
| 1621200 | Cairo | AirNow | Unknown Governmental Organization | 30.04147, 31.23289 | Yes | US Public Domain |
| 6528506 | Walkthru Earth Main | AirGradient | Walkthru Earth | 30.099407670574287, 31.63850168272893 | No | CC BY 4.0 |

All three report timezone `Africa/Cairo`, country `EG`, and stationary status. The two AirNow locations each expose a PM2.5 sensor. The AirGradient location exposes PM1, PM2.5, relative humidity, temperature and UM003 sensors.

### OpenAQ findings

- 20,429 rows; 3 location IDs; 7 sensor IDs; zero null/duplicate record IDs.
- Metric counts: PM2.5 = 20,105; PM1 = 81; temperature = 81; relative humidity = 81; UM003 = 81.
- Units observed: PM2.5/PM1 = `µg/m³`; temperature = `c`; relative humidity = `%`; UM003 = `particles/cm³`.
- 2,189 rows have no governorate label. Twenty rows from the AirGradient location have a Cairo label, but source metadata does not provide a durable administrative code.
- The 352828 location is named Cairo by the provider, but its provider-supplied coordinates are geographically suspicious relative to that label. The API confirms the same values as Bronze/Silver. Keep both raw label and raw coordinates; require polygon-based review before assigning a conformed governorate.
- Location-level metadata matters: AirNow reference monitors and the AirGradient non-monitor have different provider/owner/license characteristics. A single generic OpenAQ source attribution row is not enough for station-level governance.
- All 20,429 current timestamp strings include an explicit timezone offset. The historical loader's fallback for timezone-naive timestamps (assume UTC) is still inconsistent with the streaming parser's Africa/Cairo fallback, but no naive OpenAQ timestamp was observed in this snapshot.

## 3. Open-Meteo AQ and weather findings

### Air-quality model output

- 7,129 Silver rows, all `open_meteo_air_quality`.
- 27 governorate labels; 265 distinct event timestamps; the distinct time sequence contains one 73-hour gap and otherwise hourly intervals.
- Stored metrics: `pm2_5`, `pm10`, `carbon_monoxide`, `nitrogen_dioxide`, `sulphur_dioxide`, `ozone`, `dust`, `uv_index`.
- The configured AQ request uses the `cams_global` domain by default.
- Open-Meteo documentation describes CAMS Global as a 45 km, 3-hourly product, while the current Silver event timestamps are hourly. The observed hourly values are not enough to prove that the underlying model has hourly native resolution. Verify provider response cadence/interpolation before treating these as native hourly observations.
- The current normalized record metadata is empty for these model rows. The normalizer does not retain the API response's model/run version, issue time, generation time, timezone offset, hourly units, elevation, or actual model grid-cell center.
- The client stores the requested governorate centroid as latitude/longitude rather than the actual response grid-cell center. These coordinates represent the request location, not a monitoring station.
- AQI variables are configured in the request, but the current Silver data map does not contain the `us_aqi*` variables. Their absence must be resolved before claiming the provider AQI metrics are populated.

### Weather model output

- 7,128 Silver rows, all `open_meteo_weather`.
- 27 governorate labels; 264 distinct timestamps; one 73-hour gap and otherwise hourly intervals.
- Stored metrics: temperature, relative humidity, wind speed, wind direction, surface pressure and precipitation.
- No physical weather station source was observed. Weather observation facts should remain future-ready but must not be populated from Open-Meteo model output.
- The default Open-Meteo weather model selection and its issue/run provenance are not retained in Silver.

## 4. Physical sensor eligibility


A real physical ESP32 sensor remains a future candidate, with zero observed rows in the audited Silver snapshot. It requires stable device identity, sensor model, explicit units, calibration evidence and QA approval before ingestion is enabled.

## 5. Governorate reference audit

- Ingestion configuration contains 27 governorates.
- The current OLAP seed contains 27 candidate names/codes.
- The only English name mismatch is `Sharkia` in ingestion versus `Sharqia` in the seed. A crosswalk now maps both to one stable internal identity.
- The boundary file was absent at initial inspection, then recovered from the CAPMAS-provided ArcGIS service; see Section 9 for the downloaded 2017 layer and spatial validation.
- CAPMAS numeric codes must be versioned by the exact statistical product/reference release. CAPMAS publications do not use one universally interchangeable numeric scheme for every survey/product. Do not use a bare numeric CAPMAS code as the platform's sole natural key.
- The crosswalk uses stable internal IDs such as `EG-GOV-CAIRO`; all 27 seed candidate codes are now verified against the versioned `CAPMAS_ADMIN1_2017` layer. Numeric codes remain qualified by source/version.
- Point-in-polygon assignment is now available for the current three OpenAQ locations. All three resolve to exactly one polygon; confirm a newer boundary vintage and redistribution terms before production.

## 6. Proposed metric crosswalk status

A draft source metric dictionary was created at:
`docs/architecture/dwh/contracts/source_metric_mapping_v0.1.yaml`

It explicitly maps provider metric names and units, and quarantines UM003. All original values/units must be retained, and unit conversions must be versioned.

Official provider unit references:
- OpenAQ location/sensor metadata: `https://docs.openaq.org/resources/locations`
- Open-Meteo Air Quality API: `https://open-meteo.com/en/docs/air-quality-api`
- Open-Meteo Weather API: `https://open-meteo.com/en/docs`

## 7. ADLS Gen2 live access verification

Current Storage Account properties:
- Account: `egypthairqualitylake`
- Resource group: `egypt-air`
- Region: `uaenorth`
- SKU: `Standard_LRS`
- HNS: enabled
- HTTPS only: enabled
- Minimum TLS: `TLS1_2`
- Public network access: **Enabled**

A disposable RBAC probe was performed under `silver/dwh/v1` using Entra ID/Azure CLI login:
1. Create temporary directory.
2. Upload a small probe file.
3. Download it.
4. Compare SHA-256.
5. Delete the probe file and temporary directory.

Result: create/upload/download/hash comparison PASS; temporary file and directory cleanup PASS. No business data was written or modified.

No Azure Database for PostgreSQL Flexible Server exists in the current subscription. Do not provision one until region, SKU, backup/HA/network and monthly cost are explicitly approved.

## 8. Required pre-schema closure gates

1. CAPMAS 2017 boundary and code mapping: 27/27 codes and all three current OpenAQ points verified; confirm a newer official boundary vintage and redistribution terms.
2. OpenAQ 352828: polygon resolves to Alexandria while provider label is Cairo; preserve the label and create a conformed conflict flag.
3. The 2,189 OpenAQ rows with null source governorate labels now resolve by point-in-polygon for this snapshot; preserve null source labels and store assignment provenance.
4. Normalize OpenAQ streaming and historical Parquet schemas (timestamp precision, optional `batch_id`/`ingestion_date`, field nullability) before DWH consumption.
5. OpenAQ provider/owner/monitor/timezone/license metadata snapshot captured; implement effective-dated dimension history in the DWH load.
6. Resolve CAMS API output cadence semantics and persist request/run/grid/unit provenance; the live response model field is null.
7. Live Open-Meteo API returns configured `us_aqi*` fields, but current Silver lacks them; verify after the next controlled ingestion run.
8. Reconcile source registry labels and codes across ingestion, Silver and OLAP.
9. Implement the draft deterministic batch-ID, SHA-256 manifest-last and month-partition policies in the future writer; the contract artifacts are validated, but no writer exists yet.

## Final assessment

The data inventory, provider metadata, CAPMAS 2017 geography, current Azure write permissions, OLTP/OLAP separation and editable ERD coverage have been inspected. This is a strong pre-schema baseline, but it is **not a 100% schema-freeze sign-off yet**. Remaining blockers are the OpenAQ source-label conflict policy, boundary vintage/licensing, model provenance/cadence, source-schema normalization, source registry alignment—not missing Azure folders.


CAPMAS code-system evidence reviewed:
- Catalog 665 (Labor Force Survey metadata) lists Suez as 03 and Port Said as 04: `https://www.censusinfo.capmas.gov.eg/metadata-en-v4.2/index.php/catalog/665/download/1964#page=7`.
- Catalog 259 (Marriage and Divorce Statistics 2016, GOV_CODE) lists Port Said as 3 and Suez as 4: `https://metadata.capmas.gov.eg/en/index.php/catalog/259/variable/F5/V243?name=GOV_CODE`.
- This is why the DWH should use a stable internal governorate identifier and preserve CAPMAS numeric codes as versioned external attributes, rather than assume one code ordering is universal.


## 9. Geography audit superseding the initial missing-boundary finding

The CAPMAS Admin Level 1 2017 polygon layer was retrieved and saved at `data/reference/geography/capmas_governorates_2017.geojson`. The layer contains 27 governorate features in EPSG:4326. All 27 code strings match the candidate codes in the existing OLAP seed when qualified as `CAPMAS_ADMIN1_2017`.

Offline point-in-polygon validation now resolves every OpenAQ location in the current snapshot:

| Location ID | Point-in-polygon governorate | Code | Current Silver rows | Source-label discrepancy |
|---|---|---:|---:|---|
| 352828 | Alexandria | 02 | 6,367 | 6,366 rows labelled Cairo; 1 null |
| 1621200 | Cairo | 01 | 11,855 | 11,854 Cairo; 1 null |
| 6528506 | Cairo | 01 | 2,207 | 20 Cairo; 2,187 null |

Thus all 2,189 null governorate labels can be resolved for this snapshot by coordinates, and the 6,366 AirNow rows from location 352828 should be conformed to Alexandria while preserving their source label Cairo and recording a source-label conflict. Existing Silver rows remain unchanged.

The reusable verifier `scripts/verify_dwh_geography.py` passes all 27 code/name checks and all three location point-in-polygon checks. The boundary layer is 2017 vintage and its service metadata did not expose an explicit redistribution license; confirm a newer release and terms before production/public release.


## 10. Row-grain and numeric quality audit

### OpenAQ physical-observation candidate

- 20,429 rows; 20,429 unique `record_id`; 20,429 unique natural keys `(location_id, sensor_id, pollutant, event_time)`.
- Zero duplicate natural-grain rows.
- All 20,429 event timestamps are exactly hour-aligned in UTC.
- All source values are numeric, finite and non-negative in this snapshot.
- Observed value ranges: PM2.5 0–483 µg/m³; PM1 0.5–45.9 µg/m³; temperature 18.1–23.7 °C; relative humidity 37–62%; UM003 249–3,231 particles/cm³.
- This supports the proposed hourly observation grain for the current OpenAQ data. Keep UM003 quarantined from the canonical pollutant metric dimension until its analytical definition is approved.

### Open-Meteo AQ model output

- 7,129 rows; unique record IDs; zero duplicate `(governorate, event_time)` rows; all event timestamps hour-aligned.
- No negative, non-finite or non-numeric values were observed in populated fields.
- One Cairo row at 2026-11-14 21:00 UTC is missing five fields: nitrogen dioxide, sulphur dioxide, ozone, dust and UV index. The other four AQ measures on that row are populated. Treat these as field-level nulls, not a missing entire fact row.
- The current Silver snapshot contains no `us_aqi*` fields at all, although a live API response returns them. Verify their presence after the next controlled ingestion run.
- Soft anomaly review: 355 PM10 values exceed 500 µg/m³ (74 exceed 1,000); 610 dust values exceed 500 µg/m³ (253 exceed 1,000); 11 PM2.5 values exceed 250 µg/m³. These high values cluster across Sohag, Minya, Assiut and nearby Upper Egypt governorates during the same time windows. They may represent dust events, so flag for review and retain source values rather than hard-rejecting them without a domain-approved threshold.

### Open-Meteo weather model output

- 7,128 rows; unique record IDs; zero duplicate `(governorate, event_time)` rows; all event timestamps hour-aligned.
- No negative, non-finite or non-numeric values were observed in the six populated weather metrics in this snapshot.
- Observed ranges: temperature 7.6–34.0 °C; relative humidity 14–100%; wind speed 0–27.9 km/h; wind direction 1–360°; surface pressure 892.2–1,024.1 hPa; precipitation 0–0.1 mm.
- Use circular aggregation for wind direction and sum semantics for hourly precipitation amounts; do not treat either as a simple arithmetic-average level.
