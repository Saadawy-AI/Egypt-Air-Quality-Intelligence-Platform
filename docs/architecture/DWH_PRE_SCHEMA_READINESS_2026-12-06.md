# DWH Pre-Schema Readiness & Source Profiling — 2026-12-06

## Purpose and boundary

This is the preparation package to complete **before changing or creating the DWH schema**. It records inspected source data, current pipeline behavior, proposed dimensional mapping, data-quality requirements, decisions still needed, and the implementation gates.

**No DWH SQL schema, seed file, ERD, production pipeline, database, or existing lake data was changed as part of this preparation.** The canonical schema remains `postgres/olap/schema.sql`; this document does not authorize applying it to any existing database.

Agreed layer ownership:
- Bronze: immutable/raw source landing.
- Silver: conformed dimensional DWH datasets in ADLS Gen2.
- Gold: ML/analytics products and derived consumption outputs.
- PostgreSQL `egypt_air_warehouse`: separate OLAP serving/query database.
- PostgreSQL `egypt_air_operations`: separate OLTP operational state.
- Airflow metadata/control plane remains separate from business data.

## 1. Inspection performed

Inspected:
- `data/bronze`, `data/silver`, and `data/gold` Parquet inventories and representative Parquet schemas.
- `spark/silver/ingestion.py` source parsing, validation, deduplication, write and notification behavior.
- `postgres/olap/schema.sql`, `seed_dimensions.sql`, OLAP README and migration plan.
- OLTP/OLAP separation architecture and DWH ERD index.
- Azure readiness record and existing Azure DWH folder layout.

### Local Parquet file inventory observed

Counts below are **Parquet files**, not record counts. They are a point-in-time local inventory and must not be treated as Azure parity evidence.

| Layer / dataset | Parquet files observed | Notes |
|---|---:|---|
| Bronze / air_quality | 1,363 | Kafka raw envelope |
| Bronze / openaq_measurements | 161 | Kafka raw envelope |
| Bronze / weather | 524 | Kafka raw envelope |
| Silver / air_quality | 817 | Curated source records |
| Silver / openaq_measurements | 173 | Includes historical backfill partition |
| Silver / weather | 760 | Curated source records |
| Silver / archive | 1 | Archived repair snapshot; excluded from active DWH input |
| Gold / hourly_measurements | 14 | Legacy output |
| Gold / hourly_measurements_v2 | 20 | Legacy output |
| Gold / hourly_measurements_v3 | 20 | Legacy output |
| Gold / hourly_measurements_v4 | 883 | Current Gold aggregate path; not the new Silver DWH |
| Gold / dead_letter | 0 | Directory exists; no Parquet file observed |

The prior Azure upload verification was a separate point-in-time operation. Re-run inventory and parity checks before selecting a source snapshot; do not assume local and Azure file counts are unchanged.

### Observed Bronze envelope

The representative Bronze Parquet schemas contain:
- `kafka_key`, `raw_value`, `topic`
- Kafka `partition`, `offset`, `kafka_timestamp`
- `ingestion_timestamp`

This is transport/raw provenance, not a dimensional analytical schema.

### Observed current Silver record shape

Representative Silver Parquet records contain:
- `record_id`, `schema_version`, `source`, `country_code`
- `governorate`, `governorate_ar`, `latitude`, `longitude`
- original `timestamp`, parsed `event_time`
- `data` and `metadata` key/value maps
- Kafka `topic`, `partition`, `offset`, `kafka_key`, `kafka_timestamp`
- `ingestion_timestamp`, and in some historical datasets `ingestion_date` / `batch_id`

Current Silver is a validated/curated ingestion landing zone. It is **not yet** the conformed dimensional DWH: measures are still map values, canonical units/metric keys are not materialized consistently, conformed surrogate keys are not present, and dimensional/fact grains are not published.

## 2. Source classification and mapping baseline

| Source code observed | Current dataset/topic | Proposed semantic class | Candidate DWH treatment | Status |
|---|---|---|---|---|
| `openaq` | `openaq_measurements` / `openaq-measurements` | Ground observation | Station/sensor-level air-quality observation fact after identity, coordinate and unit validation | Conditional |
| `open_meteo_air_quality` | `air_quality` / `air-quality` | Model output | Air-quality model fact; keep separate from ground observations | Candidate |
| `open_meteo_weather` | `weather` / `weather` | Model output | Weather model fact; never label as physical weather observation | Candidate |
| `esp32_pm_sensor` | Configured as a supported source in Silver parser | Physical sensor only if proven | Separate sensor-backed observation after calibration/device identity evidence | Not confirmed in sampled files |

### Representative payloads observed

- Open-Meteo AQ: keys included `pm10`, `pm2_5`, `carbon_monoxide`, `nitrogen_dioxide`, `sulphur_dioxide`, `ozone`, `dust`, `uv_index`.
- Open-Meteo weather: keys included `temperature_2m`, `relative_humidity_2m`, `wind_speed_10m`, `wind_direction_10m`, `surface_pressure`, `precipitation`.
- OpenAQ: `data` map included `pollutant`, `value`, `unit`; metadata included `location_id`, `sensor_id`, `location_name`, `datetime_local`, `interval`, `coverage_percent`, and ingestion attributes.

## 3. Critical findings and blockers before schema freeze

### B1 — OpenAQ coordinate audit (blocking)

A representative OpenAQ record had:
- latitude = 31.23378
- longitude = 30.04102
- location metadata = Cairo

Those coordinate values look potentially reversed for Cairo. This is a sample-level warning, not proof that every OpenAQ coordinate is wrong. Before dimensional location keys are built:
1. Compare raw Bronze payload coordinates with Silver coordinates for the same source record.
2. Confirm API coordinate field mapping (latitude vs longitude).
3. Validate bounds and compare with known source station metadata.
4. Correct upstream mapping only after evidence; retain raw values and document correction/version.
5. Quarantine ambiguous records; never assign governorate by nearest centroid as a silent repair.

### B2 — OpenAQ metric aliases and units (blocking)

Observed pollutant aliases include `pm25` and `pm1`, while Open-Meteo uses `pm2_5`. Define a versioned alias dictionary and a verified unit conversion table. Do not infer units from pollutant names or convert a value without its original unit. Preserve original value/unit and canonical value/unit plus conversion-rule version.

### B3 — Source identity and location conformance (blocking)

- OpenAQ has source-scoped `location_id` and `sensor_id`; these are the strongest candidate natural identities.
- Open-Meteo records are governorate/model-grid style outputs, not station observations. Define their model/grid identity separately; do not manufacture sensor IDs.
- A future physical ESP32 source requires stable device/sensor identity, explicit units, calibration state and QA evidence before it can enter observation facts.
- Governorate names need a controlled natural-code mapping and Arabic/English aliases. A display name is not a durable key.

### B5 — Timestamp and reporting-time contract (blocking)

- Store event instants in UTC.
- Preserve original source timestamp text and timezone/offset.
- For naive timestamps, apply the source-specific timezone rule; current parser interprets timezone-naive values as `Africa/Cairo`.
- Derive Cairo reporting date/time keys using IANA `Africa/Cairo`, never fixed UTC+2/UTC+3.
- Validate exact UTC-hour alignment for hourly facts.
- Preserve ingestion time separately from event/observation time.

### B6 — Existing Silver batch metadata is not uniform

Current live Silver outputs include batch IDs in some datasets/partitions, while other paths are partitioned by ingestion date and may not expose a consistent batch ID column. A DWH batch contract must create a stable DWH batch ID and source lineage independent of the upstream Spark streaming batch ID. Never assume Spark batch IDs are globally unique across queries/datasets.

### B7 — Current Gold loader is not the future Silver-DWH loader

The current loader reads `gold/hourly_measurements_v4`. It must remain a legacy compatibility path until a separate, manifest-driven Silver-DWH loader is built and reconciled. Do not repoint it directly at a Silver folder or dual-load identical facts.

## 4. Proposed dimensional subject areas (conceptual only)

The following are business concepts, not a new SQL schema. Existing OLAP DDL remains authoritative until a separately reviewed schema change is requested.

### Conformed dimensions
- Date and time.
- Governorate with authoritative natural code and SCD2 history.
- Data source/provider with source type, attribution and license.
- Metric with domain, quantity type, canonical unit and aggregation policy.
- AQI standard and category with explicit standard/version/effective dates.
- Forecast period using Cairo-local wall-clock boundaries.
- Monitoring location with source-scoped external ID, coordinate provenance/quality and SCD2 validity.
- Sensor with source-scoped external ID, parent location, measured parameter, unit and calibration state.

### Candidate facts and grains

| Candidate fact | Grain | Candidate input | Must not contain |
|---|---|---|---|
| Air-quality observation hourly | UTC hour × location version × sensor × source × metric | OpenAQ and validated physical sensor records | Open-Meteo estimates |
| Air-quality governorate hourly | UTC hour × governorate version × source × metric | Eligible ground observations aggregated under a documented policy | Model estimates mixed with ground observations |
| Air-quality model hourly | UTC hour × governorate/model location × source × model run × metric × quantile | Open-Meteo AQ and later registered ML outputs | Ground observations |
| Weather observation hourly | UTC hour × location version × sensor × source × metric | Future validated physical weather sensors | Open-Meteo forecast/model output |
| Weather governorate hourly | UTC hour × governorate version × source × metric | Eligible physical weather observations | Model estimates |
| Weather model hourly | UTC hour × governorate/model location × source × model run × metric × quantile | Open-Meteo weather outputs and later ML weather outputs | Physical observations |

Provider forecasts and platform ML forecasts have distinct issue-time/valid-time contracts. Do not collapse forecasts into historical observation facts. The ML governance and forecast run metadata are OLAP serving concerns; they are not automatically mirrored as Silver dimensional datasets.

## 5. Data contract requirements for every Silver DWH dataset

Before implementing any writer, each dataset contract must specify:
1. Dataset name and immutable schema version.
2. Business purpose and exact grain.
3. Source systems, source type and allowed source codes.
4. Natural/business key and deterministic deduplication rule.
5. Surrogate-key resolution rules; no surrogate keys shared across systems.
6. Column names, physical types, nullability and descriptions.
7. Original and canonical units, conversion rule/version and precision.
8. Event-time, ingestion-time, timezone and late-arrival policy.
9. Partition strategy and expected file sizing.
10. Source record/batch lineage and replay strategy.
11. Quality checks, rejection/quarantine behavior and thresholds.
12. SCD policy where applicable.
13. Manifest fields, checksums and atomic publish semantics.
14. Compatibility and schema-evolution policy.

### Mandatory quality gates

- Required columns and schema version present.
- Natural keys non-null and deterministic.
- No duplicate fact grain within a committed batch.
- Event timestamps parseable, UTC-normalized and hour-aligned where required.
- Valid Egypt coordinate bounds plus source-specific coordinate plausibility checks.
- No coordinate swaps silently accepted.
- Metric code exists in the controlled metric dictionary.
- Original unit is known; conversion is deterministic and versioned.
- Finite numeric values; pollutant values non-negative where semantically required.
- Source type and fact destination agree.
- Model-output rows excluded from ground-observation facts.
- All fact dimension natural keys resolve to valid dimension versions.
- Station facts require valid source/location/sensor identity.
- Governorate aggregate values are reproducible from eligible source rows.
- Batch row counts, rejected counts and checksums reconcile.
- No manifest is committed until every output file has been validated.

## 6. ADLS Gen2 publication convention

The empty versioned root already created is:
`silver/dwh/v1/`

Use:
- `dimensions/<dimension_name>/schema_version=1/`
- `facts/<fact_name>/event_date=YYYY-MM-DD/` (or a reviewed composite partition strategy)
- `lineage/source_batch_registry/`
- `manifests/batch_id=<deterministic-id>.json`

The exact partition columns must be confirmed per dataset after volume/cardinality profiling. Avoid high-cardinality partitions such as sensor IDs, record IDs or batch IDs at the top level. Use Parquet with an explicit schema; do not rely on inference.

Publication protocol:
1. Write to a unique temporary/versioned batch prefix.
2. Validate schema, row counts, quality and file checksums.
3. Write manifest with source batch references, UTC range, row counts, rejected/unmapped counts, schema version, file paths and SHA-256.
4. Publish/commit the manifest last; consumers read only batches with a committed manifest.
5. Retries use deterministic batch IDs and must not create duplicate business rows.
6. Never overwrite the current Silver ingestion landing paths.

## 7. Azure / runtime prerequisites

Already verified in the previous Azure readiness pass:
- ADLS Gen2 storage account `egypthairqualitylake`.
- HNS enabled and Bronze/Silver/Gold file systems present.
- Empty `silver/dwh/v1` folders created and re-listed.
- Entra ID/AzCopy authentication succeeded for the developer identity.
- Prior uploaded files passed path/count/size parity and representative Parquet SHA-256/read checks.

Live verification completed in the current pass:
- Entra ID RBAC create/upload/download/SHA-256/cleanup probe on the Silver DWH prefix: PASS.
- Docker Compose config and local services: running; the current unit-test suite passed 153 tests.
- Azure Bicep compilation: PASS.

Still required before a production DWH write:
- Choose Azure workload Managed Identity and least-privilege role assignment; do not embed account keys/SAS/client secrets.
- Add ADLS OAuth/ABFS adapter while preserving the local storage backend.
- Review Storage Account public network access; it is still enabled.
- Decide private endpoint, private DNS, firewall and TLS/network policy for production.
- Provision a separate Azure OLAP PostgreSQL Flexible Server only after explicit region/SKU/storage/backup/HA/network/monthly-cost approval.
- Keep local OLTP/OLAP fallback until cloud parity and cutover tests pass.

## 8. Pre-schema decisions register

| ID | Decision / evidence needed | Owner status | Gate |
|---|---|---|---|
| D1 | Preserve OpenAQ source-label conflict and use polygon-derived conformed governorate | CAPMAS 2017 polygons and all 3 current locations verified; DWH rule drafted | Before OpenAQ fact |
| D2 | Approve pollutant aliases and canonical units/conversions | Draft crosswalk complete; UM003 quarantined pending semantic approval | Blocking for affected metrics |
| D3 | Confirm source-scoped location/sensor identity rules | OpenAQ natural IDs verified as source-scoped; future ESP32 identity/calibration pending | Before observation facts |
| D5 | Confirm governorate code system and boundary vintage/license | 27/27 codes match CAPMAS_ADMIN1_2017; confirm newer boundary and redistribution terms | Before production geography |
| D6 | Define Open-Meteo model/grid identity and model run provenance | Live API grid centers captured; API model field is null and run/version provenance remains absent | Blocking for model facts |
| D7 | Confirm source-specific timezone behavior for naive timestamps | Current OpenAQ timestamps have offsets; Open-Meteo requests Africa/Cairo; historical naive fallback still differs | Blocking for mixed historical/streaming loads |
| D8 | Choose DWH batch ID algorithm and manifest contract | Draft JSON Schema validated; deterministic ID algorithm/writer not implemented | Before writer |
| D9 | Confirm partition strategy and target file sizing from volume profile | Small current snapshot; month-level partition proposed, sizing still needs decision | Before writer |
| D10 | Choose Azure runtime identity and network boundary | Developer Entra RBAC tested; workload identity/private network open | Before cloud writer |
| D11 | Approve Azure OLAP PostgreSQL cost/SKU/region | Not approved / not provisioned | Before cloud DB |
| D12 | Define forecast source issue-time/version retention contract | Open; provider model run identity not exposed in current API response | Before forecast schema extension |

## 9. Go / no-go before DWH schema work

**GO** for:
- Source mapping review and data profiling.
- Controlled dictionaries and unit/alias reference preparation.
- Contract and manifest design.
- Non-destructive local tests.
- Disposable ADLS connectivity test in a dedicated temporary prefix.
- Preparing isolated OLAP test bootstrap scripts without executing them against any existing DB.

**NO-GO** for:
- Freezing the final DWH DDL until source-label conflict policy, UM003 unit semantics, model provenance, timezone fallback, deterministic batch IDs and source-schema normalization are agreed.
- Loading OpenAQ facts until the CAPMAS 2017 boundary vintage/license and source-label conflict handling are approved and the historical/streaming Parquet schemas are normalized at the DWH boundary.
- Treating Open-Meteo model output as ground observation.
- Repointing the existing Gold loader.
- Overwriting existing Silver/Gold paths.
- Creating paid Azure PostgreSQL resources without approval.
- Production cutover or deleting local data.

## 10. First schema-ready slice

After blockers are resolved, implement one vertical slice:
1. Conform and validate the authoritative governorate/source/metric reference data.
2. Build required dimensions with stable natural-key resolution.
3. Build one hourly air-quality fact from a bounded OpenAQ window using source-scoped location/sensor IDs and CAPMAS point-in-polygon governorate assignment; preserve the original source governorate label and conflict flag.
4. Write to a new versioned Silver DWH batch prefix and commit manifest last.
5. Load into a fresh isolated OLAP test database, never the legacy `airquality` database or OLTP.
6. Run idempotency, referential-integrity, row-count, unit, timestamp and checksum reconciliation.
7. Only then expand to model facts and weather facts.

## Final status

**Pre-schema preparation is documented, not fully signed off.** The main blockers are data semantics and provenance—not the absence of an empty folder or a SQL file. The next safe step is resolving the coordinate, unit and identity decisions, then turning this contract baseline into executable validation tests.

## 11. Additional source-code audit findings

A follow-up code read exposed three additional pre-schema risks:

1. **OpenAQ coordinates are passed through directly and match the v3 API.** The local normalizer does not swap axes. CAPMAS 2017 point-in-polygon validation places location 352828 in Alexandria even though OpenAQ labels it Cairo; the DWH must preserve the provider label and assign the conformed governorate from the polygon with a conflict flag. Do not alter the existing Silver coordinates or labels.
2. **Ingestion still has a nearest-centroid fallback.** `_governorate_for_location()` first checks administrative labels, then assigns the nearest governorate centroid when the distance is <=80 km. That result is not authoritative. The DWH contract now uses the downloaded CAPMAS polygon, stores assignment method/boundary version, and retains the original source label separately.
3. **Naive timestamp handling differs between ingestion paths.** The streaming Silver parser interprets a timestamp without an explicit timezone as `Africa/Cairo` before converting to UTC. The historical OpenAQ Silver loader's `utc_naive()` instead treats a naive timestamp as UTC. This inconsistency must be resolved by source-specific timestamp contracts and tested before combining streaming and historical rows in one DWH fact.

### Required follow-up tests

- OpenAQ API/Bronze/Silver coordinate comparison and point-in-polygon checks are complete for all three current locations; no coordinate axis swap is present in the normalizer.
- CAPMAS 2017 polygon assignment resolves all three locations; a newer boundary vintage and redistribution terms still need confirmation before production/public release.
- For every source, test timestamps with explicit `Z`, explicit numeric offset, and no offset. The expected UTC instant must be specified per source and ingestion route.
- Keep the 6,366 AirNow source-label conflicts explicit; do not overwrite provider labels or existing Silver rows.


## 12. Superseding live source and runtime verification — 2026-12-06

This section supersedes earlier tentative findings where a live provider lookup now gives stronger evidence.

### OpenAQ coordinate finding corrected

- The OpenAQ v3 API was queried for location IDs 352828, 1621200 and 6528506 using the project's configured API credential. No credential was printed or written to project files.
- The API returned the exact same coordinates already present in local Bronze and Silver. The normalizer passes through the API coordinate object; it does not swap axes.
- Therefore, the earlier suspected local axis-swap bug is **not supported by the API evidence**. The CAPMAS 2017 polygon check places location 352828 in Alexandria while the provider label remains Cairo. Preserve the provider name/label and coordinates; use Alexandria as the conformed DWH governorate and set a source-label conflict flag.
- A sanitized metadata snapshot is saved at `docs/architecture/dwh/reference/openaq_location_sensor_snapshot_2026-12-06.json`.
- API metadata shows two AirNow `isMonitor=true` locations with US Public Domain license and one AirGradient `isMonitor=false` location with CC BY 4.0 license. Location-level provider, owner, monitor and license metadata must be captured with effective dates.

### Live Open-Meteo API contract verification

- A live AQ request using `cams_global`, `Africa/Cairo`, and the configured hourly variables returned HTTP 200, 48 timestamps at one-hour intervals, all configured pollutant fields, and all seven `us_aqi*` fields.
- The live weather request returned HTTP 200, 48 timestamps at one-hour intervals, and the six configured weather variables with expected units.
- Both responses returned timezone `Africa/Cairo`, offset 7200 seconds at the fetch time, and `model=null`. Neither response exposed a provider model run/version identifier.
- The returned AQ grid center was latitude 30.0, longitude 31.199997, elevation 22 m; the returned weather grid center was latitude 30.02866, longitude 31.219194, elevation 22 m. Both differ from the requested Cairo governorate centroid (30.0444, 31.2357).
- The current normalizer stores the requested governorate centroid and discards the actual API grid center, elevation, generation time, timezone offset, hourly_units and model provenance. This must be corrected in a separately reviewed ingestion change before model facts are loaded.
- The live API currently returns AQI fields, while the existing local Silver snapshot has no `us_aqi*` fields. This is likely a historical snapshot/configuration gap; verify after the next controlled ingestion run.
- Open-Meteo documentation describes CAMS Global native product resolution as 3-hourly, whereas the live API returns an hourly time axis. Treat the stored series as hourly API output, but do not claim native hourly model resolution until interpolation/resampling semantics are verified.

### Runtime and test verification updated

- `docker compose config -q`: PASS.
- Docker Compose services were running during this pass, including both PostgreSQL services, Kafka, MQTT, MQTT-Kafka bridge, Spark Bronze/Silver/Gold, Airflow API/scheduler/workers, and Streamlit services.
- `scripts/verify_warehouse_erd.py`: PASS, 31/31 logical OLAP tables covered by the four editable ERDs and four-page master diagram.
- `scripts/verify_db_separation.py`: PASS against live local databases. It verified separate OLTP/OLAP identities, no operational tables in OLAP, no analytical tables in OLTP, no FDW/dblink/foreign database objects, and role isolation. Observed 11 OLTP operational tables, 37 OLAP table relations, 15 analytics views and 340 notification events.
- Unit tests across PostgreSQL, Gold loader/schema snapshot, ingestion and Spark jobs: **153 passed**. On Windows, Spark tests require `PYSPARK_PYTHON` and `PYSPARK_DRIVER_PYTHON` to point to the active Conda environment's `python.exe`; without these environment variables the Python worker cannot start.
- Azure Bicep compilation: PASS.
- ADLS RBAC probe: temporary create/upload/download/SHA-256 comparison and cleanup all PASS under Entra ID. No business data was changed.
- Azure Storage still has public network access enabled. No Azure PostgreSQL Flexible Server exists. The current Azure account is Standard_LRS in `uaenorth`, HNS enabled, HTTPS-only, TLS 1.2.

### Additional blockers now confirmed

1. OpenAQ Silver has two physical Parquet schema variants: 172 streaming files and one historical backfill file. A permissive PyArrow schema union was verified across all 173 files and read all 20,429 rows; `record_id` values remain non-null and unique. The DWH reader must still assert those invariants and project a canonical output schema while treating `ingestion_date`/`batch_id` as optional; source files must not be rewritten.
2. OpenAQ has 2,189 rows with no source governorate label and 6,366 AirNow rows labelled Cairo whose coordinates fall inside Alexandria. The CAPMAS 2017 polygon layer now resolves all three locations; DWH conformance must derive the governorate key from point-in-polygon while preserving source labels and conflicts.
3. Ingestion configuration has 27 governorates; the OLAP seed also has 27, with one spelling difference (`Sharkia` vs `Sharqia`). A crosswalk file now maps both to one stable internal identifier.
4. The seed's 27 numeric governorate codes now match the retrieved CAPMAS Admin Level 1 2017 boundary layer (CAPMAS_ADMIN1_2017). Other CAPMAS products use different code orderings, so numeric codes must remain version-qualified. The 2017 layer's redistribution license and current-vintage status still require confirmation.
 5. The active source registry contains only the approved provider sources; the physical ESP32 remains a future candidate gated by calibration and QA evidence.
6. The target DWH contains only approved analytical source domains.

### New pre-schema artifacts

- `docs/architecture/dwh/DWH_SOURCE_PROFILE_2026-12-06.md`
- `docs/architecture/dwh/contracts/source_metric_mapping_v0.1.yaml`
- `docs/architecture/dwh/contracts/governorate_crosswalk_v0.1.yaml`
- `docs/architecture/dwh/contracts/silver_dwh_batch_manifest_v0.1.schema.json`
- `docs/architecture/dwh/reference/openaq_location_sensor_snapshot_2026-12-06.json`
- `data/reference/geography/capmas_governorates_2017.geojson` and its metadata snapshot
- `scripts/verify_dwh_geography.py` and `scripts/verify_dwh_pre_schema_contracts.py`

These are draft contracts/reference artifacts only. No DWH SQL schema, seed SQL, existing ingestion code, OLTP/OLAP database, or production lake dataset was modified.


## 13. Existing local OLAP schema state — important handoff note

The current working tree already contains `postgres/olap/schema.sql` and `postgres/olap/seed_dimensions.sql` as untracked files. The live local OLAP separation audit reports 37 table relations (31 logical parent tables plus partition children) and 15 analytics views, so a DWH schema has already been bootstrapped in the local OLAP database before this preparation pass.

These SQL files and the live database schema were **not modified or re-applied** in this pass. Before any further DDL work, review that existing local schema with the user and reconcile it against the new source contracts, geography crosswalk and model provenance requirements. Do not assume we are starting from an empty OLAP database.


## 14. Azure DWH prefix structure verified

- A live existence check passed for all expected directories: the four roots (dimensions, facts, lineage/source_batch_registry, manifests), ten dimension folders and six fact folders.
- A recursive listing of `silver/dwh/v1` returned directory entries only; no Parquet files or committed manifests exist in the new DWH prefix yet.
- The temporary ADLS RBAC probe was removed successfully. Existing Bronze/Silver/Gold datasets were not changed.


## 15. CAPMAS 2017 geography recovered and OpenAQ locations spatially resolved

A CAPMAS-provided Admin Level 1 governorate boundary layer was retrieved from the ArcGIS FeatureServer service `egy_bnd_admin1_govcapmas_2017` and saved locally:

- File: `data/reference/geography/capmas_governorates_2017.geojson`
- Metadata: `docs/architecture/dwh/reference/capmas_governorates_2017_metadata.json`
- 27 features; Polygon/MultiPolygon geometries; output EPSG:4326; 16,733,531 bytes.
- SHA-256: `f1f3b7a0d531ec22397dbaa44bd56f85c579371359e702199d9993fb30c8d68f`.
- The 27 code strings match all 27 candidate codes in the existing OLAP seed. The verified code system is specifically `CAPMAS_ADMIN1_2017`; other CAPMAS statistical products may use different numeric schemes.
- The source layer is a 2017 vintage. Its ArcGIS service metadata did not expose an explicit redistribution license, so confirm terms before publishing the GeoJSON in a public repository.

### Point-in-polygon result for all current OpenAQ locations

The local offline verifier `scripts/verify_dwh_geography.py` passed against the downloaded polygons and the sanitized OpenAQ API snapshot:

| OpenAQ location ID | Provider location name | Polygon result | CAPMAS 2017 code | Silver rows | Existing Silver governorate label |
|---|---|---|---:|---:|---|
| 352828 | Cairo (AirNow) | Alexandria | 02 | 6,367 | 6,366 Cairo; 1 null |
| 1621200 | Cairo (AirNow) | Cairo | 01 | 11,855 | 11,854 Cairo; 1 null |
| 6528506 | Walkthru Earth Main (AirGradient) | Cairo | 01 | 2,207 | 20 Cairo; 2,187 null |

Every location point matched exactly one governorate polygon. Therefore:
- The 2,189 missing governorate labels in the current OpenAQ snapshot can be resolved from the station coordinates using the CAPMAS 2017 polygon reference.
- 6,366 records from AirNow location 352828 carry a source label of Cairo, but the provider-supplied coordinates fall inside Alexandria. The source label must be retained as `source_governorate_label`; the conformed DWH `governorate_key` should be Alexandria with `assignment_method=point_in_polygon` and `boundary_version=CAPMAS_ADMIN1_2017`.
- Do not rewrite the existing Silver rows. Apply this correction only in the conformance/DWH layer and retain an explicit source-label conflict flag.
- The GeoJSON contains spelling variants `North Sinia` and `South Sinia`; the governorate crosswalk now maps these to the canonical North/South Sinai identities.

### Geography validation result

`python scripts/verify_dwh_geography.py`:
- PASS: 27/27 CAPMAS 2017 code/name pairs reconcile with the canonical crosswalk.
- PASS: all three OpenAQ locations resolve to exactly one governorate polygon.
- PASS: 352828 → Alexandria; 1621200 → Cairo; 6528506 → Cairo.

This closes the current-snapshot governorate assignment gap for the three OpenAQ locations, subject to confirming a newer boundary vintage and redistribution terms before production/public release. No existing Silver records or DWH tables were changed.


---

## Final audit supersedes this initial readiness snapshot

A more complete, source-profiled contract set was present in the working tree and was subsequently validated. Use `docs/architecture/dwh/contracts/silver_dwh_contracts_v0.2.yaml` as the current draft, not the initial v0.1 draft. The detailed final audit, exact test outcomes, current blockers D1–D15, Azure risks and schema freeze decision are recorded in `docs/architecture/DWH_PRE_SCHEMA_FINAL_AUDIT_2026-12-06.md`.

Current decision: **SCHEMA_FREEZE_GO=NO**. Offline pre-schema checks passed, but data-semantics, model provenance, source-registry, boundary licensing and Azure workload-security blockers remain. No SQL schema was applied.
