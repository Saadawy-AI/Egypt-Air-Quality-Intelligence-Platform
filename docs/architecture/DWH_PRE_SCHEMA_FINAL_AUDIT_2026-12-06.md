# Final Pre-DWH-Schema Audit — 2026-12-06

## Executive status

**Pre-schema readiness is partially validated; DWH schema freeze is NO-GO.** The source profiling, dimensional contract drafts, reference data, manifest schema and several offline verification checks are in place. The remaining blockers are specific data semantics, provenance, source-registry alignment and Azure production security decisions. They cannot responsibly be marked 100% complete without evidence or an explicit project decision.

This audit deliberately does not create, modify, apply, seed or migrate a DWH SQL schema. The existing `postgres/olap/schema.sql` and `postgres/olap/seed_dimensions.sql` were left untouched and unapplied. No Azure paid resources were provisioned. No existing data was overwritten or deleted.

## 1. Current authoritative pre-schema artifacts

Use the following as the current preparation baseline:

- `docs/architecture/dwh/contracts/silver_dwh_contracts_v0.2.yaml` — current dimensional subject areas, grains, layer paths, source policies, publication and partition policies, and unresolved decision register.
- `docs/architecture/dwh/contracts/source_metric_mapping_v0.1.yaml` — source metric aliases, canonical units, quarantine rules and provider observations.
- `docs/architecture/dwh/contracts/governorate_crosswalk_v0.1.yaml` — 27-governorate canonical crosswalk and external code/boundary evidence.
- `docs/architecture/dwh/contracts/silver_dwh_batch_manifest_v0.1.schema.json` — JSON Schema Draft 2020-12 for committed Silver DWH batch manifests.
- `data/reference/geography/capmas_governorates_2017.geojson` — local 27-polygon reference snapshot; vintage CAPMAS_ADMIN1_2017.
- `docs/architecture/dwh/reference/openaq_location_sensor_snapshot_2026-12-06.json` — provider metadata snapshot for the three current OpenAQ locations and seven sensors.
- `scripts/verify_dwh_pre_schema_contracts.py`
- `scripts/verify_dwh_source_schema_compatibility.py`
- `scripts/verify_dwh_geography.py`

The earlier `silver_dwh_contracts_v0.1.yaml` created during the first readiness pass is superseded by v0.2 and must not be treated as authoritative.

## 2. Verified source-data findings

### OpenAQ

- Current Silver snapshot: 173 Parquet files, 20,429 rows.
- Two physical Parquet schema variants; permissive Arrow schema union succeeded.
- All 20,429 `record_id` values are non-null and unique.
- Three source location IDs and seven sensor IDs are represented.
- Observed pollutant distribution: pm25=20,105; pm1=81; temperature=81; relativehumidity=81; um003=81.
- 2,189 rows have no source governorate label.
- All three current location points resolve to exactly one governorate polygon in the local 2017 boundary reference.
- Location 352828 has 6,366 rows whose provider label says Cairo while the point falls inside Alexandria in the 2017 polygon. Keep the original provider label, derived polygon assignment, assignment method, boundary version and conflict flag separately. Do not silently overwrite either label or coordinate.
- The source snapshot reports location 352828 coordinates exactly match provider Bronze/Silver values; therefore an axis swap is not justified by current evidence.
- UM003 is a particle-count metric (`particles/cm³`), not a mass-concentration metric. It remains quarantined/unmapped; do not map it to PM1 or PM2.5.
- The historical loader creates `record_id` from source/sensor/parameter/timestamp when missing; DWH must use a stable source-scoped business key and reject conflicting duplicates.

### Open-Meteo air quality

- Current source contract identifies `cams_global`.
- The live API contract snapshot returned 48 hourly timestamps and the requested AQI/sub-index variables.
- The current normalized Silver records do not retain enough model-vintage provenance (run/issue time, provider model identifier, grid-cell center, elevation, generation time, timezone offset, hourly units) to reconstruct a forecast vintage reliably.
- Open-Meteo's current official Air Quality API documentation describes CAMS Global at 0.4° as 3-hourly underlying model data, while the API can expose hourly output. Its model-update documentation explains that the API may interpolate underlying 3- or 6-hour model steps to hourly resolution. Therefore hourly timestamps must not be described as native hourly model observations without recording the underlying temporal resolution and interpolation policy.
- The API's returned grid center is not necessarily the requested governorate coordinate; both must be retained distinctly.

### Open-Meteo weather

- Current Silver records do not preserve selected model/provider version, grid-cell center, elevation, generation time, timezone offset and returned hourly units as a complete vintage record.
- Weather model outputs must remain separate from physical weather observations.
- Precipitation is an interval amount over the preceding hour, not an instantaneous state; wind direction requires circular aggregation.

## 3. Geography reference

- The local reference contains 27 polygons.
- The canonical crosswalk contains 27 unique IDs and covers all current ingestion governorate names.
- The current OLAP seed governorate codes/names match the 27 CAPMAS 2017 polygon code/name pairs.
- The three current OpenAQ locations each resolve to exactly one polygon.
- The reference's boundary vintage is 2017. Publicly available official information confirms Egypt has 27 governorates, but this alone does not establish that a newer polygon release is available or authorize redistribution of this exact service extract.
- Before production/public release, retain the authoritative source, version/date, attribution, redistribution terms and checksum. Do not assume the current ArcGIS service's copyright/metadata text is a redistribution license.

## 4. Dimensional design preparation

The current draft identifies 10 conformed dimensions:
- `dim_date`, `dim_time`, `dim_governorate`, `dim_data_source`, `dim_metric`
- `dim_aqi_standard`, `dim_aqi_category`, `dim_forecast_period`
- `dim_monitoring_location`, `dim_sensor`

Six candidate fact subjects are documented:
- Air-quality physical observation hourly.
- Air-quality governorate physical observation hourly.
- Air-quality model hourly.
- Weather physical observation hourly.
- Weather governorate physical observation hourly.
- Weather model hourly.

The exact grain, natural keys, dimensional role, source eligibility, temporal meaning, unit policy and late-arrival behavior must be frozen per table before SQL DDL. Provider model forecasts, ML forecasts and physical observations are separate semantic classes. 

## 5. Silver DWH publication contract

Target root: `silver/dwh/v1/`

The v0.2 contract proposes:
- Explicit Parquet schemas; no inferred production schemas.
- UTC event time; Cairo reporting calendar derived using IANA `Africa/Cairo`.
- Original timestamp, original metric, original value/unit and ingestion time preserved.
- Facts partitioned by UTC event year/month; no partitioning by high-cardinality source, governorate, metric, sensor or device.
- Preferred compressed Parquet file size 128–512 MB, with a low-volume exception to avoid artificial compaction.
- Deterministic batch ID from canonical JSON identity and SHA-256.
- Unique staging prefix per batch; validate files, row counts and SHA-256; publish the committed manifest last.
- Consumers read committed manifests only.
- Replays must be idempotent; existing Silver landing paths are immutable inputs and are never rewritten by the DWH reader.

The manifest JSON Schema and its representative sample passed the pre-schema verifier.

## 6. Validation executed on 2026-12-06

| Check | Result | Evidence |
|---|---|---|
| Pre-schema contract validation | PASS | 27 governorates, source registry coverage, source metric maps, geography policy, manifest schema/sample and partition/idempotency policies |
| OpenAQ Parquet schema compatibility | PASS | 2 physical schemas unified; 20,429 rows read; all record IDs non-null and unique; no source rewrite |
| Geography reference validation | PASS | 27/27 codes/names match; three current OpenAQ locations each resolve to one polygon |
| Focused PostgreSQL unit tests | PASS | 24 passed, 4 warnings |
| Docker Compose static config | PASS | `docker compose config -q` |
| Azure Bicep compilation | PASS | `az bicep build --file infra/azure/main.bicep --stdout` |

### Not verified in this pass

- Live OLTP/OLAP container identities, database roles, grants, schemas, migrations and runtime isolation. Docker CLI `ps`/Compose exec did not return within the verification window, so the live database separation verifier was not marked PASS.
- Live DWH SQL execution against a disposable PostgreSQL database. SQL files were not applied.
- End-to-end Spark/Airflow run against Azure.
- Full SHA-256 of every historical Azure object. Prior path/count/size parity and representative Parquet SHA-256 checks are recorded in the Azure readiness document; they are not a full-object cryptographic audit.
- Azure production Managed Identity, private networking, private DNS and firewall behavior.
- Production OpenAQ attribution/license refresh and authoritative current boundary redistribution permission.

## 7. Azure readiness

Previously verified:
- Storage account: `egypthairqualitylake`.
- ADLS Gen2 hierarchical namespace enabled.
- File systems: `bronze`, `silver`, `gold`.
- Empty versioned Silver DWH folder layout exists under `silver/dwh/v1/`.
- Entra ID/AzCopy developer authentication worked in the prior readiness pass.
- Existing cloud upload parity checks passed for the previously uploaded snapshot.

Current risks / pending:
- Storage Account `publicNetworkAccess` was observed as `Enabled`.
- Developer Entra login is not a production workload identity design.
- No Azure OLAP PostgreSQL Flexible Server has been provisioned.
- No private endpoint/private DNS/firewall design has been validated.
- Azure DWH production write test and manifest publication have not yet been executed.
- Do not create paid database/compute resources until region, SKU, HA, backup, networking and monthly cost are explicitly approved.

## 8. Remaining blockers before schema freeze

| ID | Blocker | Required closure evidence |
|---|---|---|
| D1 | OpenAQ provider-label vs polygon conflict | Approve a documented policy for source label, conformed governorate, conflict flag and affected 6,366 rows |
| D2 | UM003 unit semantics | Keep UM003 quarantined until its physical meaning and unit are verified |
| D3 | Source-scoped station/sensor identity | Confirm uniqueness scope, provider ownership, monitor status, sensor parameter and SCD2 rules |
| D5 | Boundary vintage/license | Record authoritative source/version, attribution, redistribution terms and boundary checksum |
| D6 | Open-Meteo model/grid/run provenance | Capture returned grid, model/run metadata where exposed, retrieval time and response hash |
| D7 | Timezone fallback | Specify source-specific behavior for naive timestamps; test explicit offsets and DST edge cases |
| D8 | Batch ID | Confirm canonical JSON field ordering/normalization and deterministic ID test vectors |
| D9 | Partition/file sizing | Profile expected monthly volumes and file counts; approve event year/month layout |
| D10 | Azure workload identity/network | Choose Managed Identity, RBAC scope, private endpoint/DNS/firewall and public access policy |
| D11 | Source registry alignment | Reconcile ingestion source codes, Silver source labels, contract source codes and OLAP `dim_data_source` seeds |
| D12 | CAMS native vs API cadence | Record underlying 3-hour temporal resolution vs API hourly interpolation; decide whether fact stores provider valid time, interpolation flag and native interval |
| D13 | AQI fields in Silver | Prove configured US AQI/sub-index fields are actually persisted and survive Silver deduplication/backfill |
| D14 | Location metadata history | Define refresh/versioning of provider, owner, timezone, monitor flag, license and attribution metadata |
| D15 | OpenAQ schema projection | Implement a canonical read-time projection over both streaming and historical schemas; source Parquet stays immutable |

## 9. Explicit go/no-go

**GO:** Continue non-destructive source audits, contract refinement, reference dictionary validation, source metadata capture, canonical reader design and isolated connectivity tests.

**NO-GO:** Freeze or apply DWH DDL, load production facts, repoint the legacy Gold loader, overwrite existing Silver data, cut over production or delete local data while blockers remain open.

The existing OLAP schema draft in `postgres/olap/schema.sql` is not proof of readiness and has not been applied. It will be reviewed and built together only after this blocker register is closed or the remaining exceptions are explicitly accepted.

## 10. Official documentation references checked

- Open-Meteo Air Quality API: https://open-meteo.com/en/docs/air-quality-api
- Open-Meteo model update metadata: https://open-meteo.com/en/docs/model-updates
- Open-Meteo Single Runs API: https://open-meteo.com/en/docs/single-runs-api
- CAPMAS 2017 governorate boundary FeatureServer: https://services3.arcgis.com/t6lYS2Pmd8iVx1fy/ArcGIS/rest/services/egy_bnd_admin1_govcapmas_2017/FeatureServer
- Egypt administrative division count (IDSC 2024 reference): https://idsc.gov.eg/

## Final conclusion

The preparation package is substantially advanced and its offline validators pass. It is **not honestly certifiable as 100% ready yet** because the remaining blockers affect correctness, lineage, legal use and production security. Keep the DWH schema unapplied until these are closed and the user reviews the final dimensional decisions.
