# Source Identity & Fingerprint Contract Audit
**Date:** 2026-12-08  
**Scope:** OpenAQ v3, Open-Meteo Air Quality, Open-Meteo Weather; ingestion → Kafka → Bronze → Silver; source-batch lineage.  
**Status:** RESEARCH / CONTRACT REVIEW ONLY — no production contract or pipeline changes made.

## Executive decision

**Do not wire the cross-batch identity registry into the streaming path yet.** The current OpenAQ identity is a useful candidate, but its uniqueness scope and semantic completeness are not yet evidenced by a provider contract. Open-Meteo has a provisional event key but no content fingerprint or durable source-batch reference. The current source-batch helper also conflates identical response content with the same source batch, so repeated independent retrievals can be misclassified as a replay.

The current Kafka → Bronze → Silver path does not persist a source extraction batch reference as a first-class Bronze column. OpenAQ batch metadata is embedded in the JSON record metadata; it is not populated for Open-Meteo. Spark's micro-batch ID is only a Silver processing/output identifier and must not be used as source_batch_ref.

## Findings

### F-01 — OpenAQ candidate event identity is not yet contract-approved
**Evidence**
- `ingestion/utils/measurement_identity.py` defines `m1` as source + sensor_id + lowercased pollutant + UTC event timestamp.
- The module explicitly assumes OpenAQ sensor IDs are globally unique.
- `ingestion/openaq/pipeline.py` obtains a location's sensor list, maps measurements by `sensorsId`, and normalizes the measurement.
- `ingestion/processors/normalizer.py` preserves location_id, sensor_id, parameter IDs/names/units, interval, datetime_to, and measurement source metadata.

**Risk**
- The global uniqueness scope of sensor_id is an assumption in code, not a provider-contract assertion captured in this repository.
- The identity key omits location_id. If sensor IDs are only unique within a location or can be re-parented, identity collisions or identity drift are possible.
- Metric identity is based on a normalized text name, not a stable provider parameter ID. Renames/aliases/case or taxonomy changes can split or merge logical metrics.
- The identity key omits interval / period end. Two semantically different aggregation windows with the same start instant could collide if the endpoint semantics allow them.

**Disposition**
- Treat `m1` as provisional and OpenAQ-specific.
- Before approval, verify sensor ID uniqueness scope, sensor re-parenting behavior, stable parameter identity, and exact temporal semantics for each endpoint used (latest, measurements, hours).
- Consider a versioned `m2` identity using source + location scope + provider sensor ID + provider parameter ID (with a governed fallback only where no ID exists) + canonical UTC period start + period end/interval where applicable. Do not implement until endpoint semantics are confirmed.

### F-02 — OpenAQ content fingerprint is incomplete for some source-semantic changes
**Evidence**
- `measurement_identity.identify()` fingerprints numeric value, unit, location_id, latitude and longitude.
- The normalizer also captures `datetime_to`, `interval`, `has_flags`, `coverage_percent`, parameter/sensor metadata, and measurement source.

**Risk**
- A changed period end or aggregation interval can retain the same current fingerprint.
- Coverage / flag changes are not detected as content changes. Whether they belong in the observation fingerprint or in a separate quality/metadata fingerprint is a governance decision.
- The fingerprint uses unit text as received; unit normalization and parameter/unit compatibility are not enforced by this identity utility.
- Sensor metadata changes should not automatically be treated as a new measurement value, but some fields (e.g. sensor parameter identity) are part of the identity contract and need explicit versioning.

**Disposition**
- Keep the current `c1` as a provisional value/location fingerprint only; do not label it a complete source-record fingerprint.
- Define separate governed concepts if needed: measurement-value fingerprint, observation-semantics fingerprint (period/aggregation), and metadata snapshot/version. Explicitly decide whether coverage and flags are quality attributes or content.
- Add tests for numeric canonicalization, units, period semantics, coordinate changes, missing values, NaN/Infinity, and provider corrections.

### F-03 — OpenAQ source_batch_id is response-content-derived, not a unique retrieval occurrence
**Evidence**
- `ingestion/openaq/pipeline.py` calls `build_source_batch_metadata()` once per location latest response.
- `ingestion/utils/source_batch.py` hashes source, dataset, retrieval mode, endpoint, request parameters, requested range, and response SHA-256 into `source_batch_id`.
- `retrieval_timestamp_utc` is returned separately and is not included in the ID.
- The ID is serialized into every normalized record's metadata.
- The publisher sends each record independently to Kafka.

**Risk**
- Two independent retrievals that return byte-semantically identical canonical response payloads produce the same source_batch_id, even if retrieved hours or days apart.
- The registry will therefore classify the second retrieval as SAME_BATCH_REPLAY rather than DUPLICATE_SAME_CONTENT_CROSS_BATCH.
- Conversely, any provider payload change (including metadata ordering/content changes) creates a new batch ID, which is acceptable only if the desired unit is response snapshot identity.
- The current ID identifies a deterministic response snapshot, not an extraction occurrence.

**Disposition**
- Separate `source_batch_ref` (one durable extraction occurrence) from `response_content_sha256` (response integrity/content digest).
- Generate the occurrence reference once at extraction-run / endpoint-response boundary and persist it with every emitted record. Retries of the same logical extraction must reuse it; a genuinely new retrieval must get a new reference even when response bytes are unchanged.
- Persist extraction run ID, endpoint-response ID, retrieval mode, request parameters, requested range, retrieved_at_utc, and response hash. Define the retry/restart persistence mechanism before implementation.
- Do not simply use a random ID generated per record or Spark micro-batch ID.

### F-04 — Open-Meteo event identity is provisional and content fingerprint is absent
**Evidence**
- `ingestion/processors/normalizer.py` expands each hourly response into one record per returned timestamp.
- Each record's event identity in `spark/silver/ingestion.py` is currently `source:governorate:timestamp`, with an additional `aqi_v1` suffix for the enriched AQI payload.
- Open-Meteo response metadata retained by the normalizer includes requested coordinates/domain/forecast days, returned grid coordinates/elevation, provider model, timezone metadata, hourly units, returned time-step information and generationtime_ms.
- `spark/silver/ingestion.py` explicitly sets `content_fingerprint = NULL` for both Open-Meteo sources.
- The clients request `timezone=UTC` and `forecast_days=2`.

**Risk**
- A corrected forecast or revised historical value for the same source/governorate/timestamp has the same record_id and no fingerprint to distinguish old and new content.
- Governorate labels are not a stable spatial identity by themselves; the configured coordinates and provider-returned grid coordinates matter.
- Different provider models/domains or grid snapping can produce semantically different series under the same current key.
- Air-quality and weather variables are maps; the full field set can change over time. A fingerprint must account for values and units without including volatile retrieval metadata.
- The special `aqi_v1` suffix is a payload-shape workaround, not a general versioning strategy for changing source content.

**Disposition**
- Do not register Open-Meteo records in the cross-batch registry yet.
- Candidate identity requires a governed spatial key (configured location identifier plus requested coordinates and/or returned grid-cell coordinates), source product/model/domain where returned and contractually meaningful, variable/parameter identity, and canonical UTC valid time.
- Candidate content fingerprint: canonical sorted variable/value map + canonical units map + stable spatial/model semantics. Exclude ingestion time, request processing duration, Kafka offsets, and other delivery metadata.
- Determine whether a provider model identifier is reliably returned and whether it is sufficient to distinguish model runs. The current response capture does not establish a forecast issue/vintage timestamp; do not invent one or claim forecast revision lineage from `generationtime_ms`.
- Decide whether missing/null hourly variables are omitted, represented as null, or treated as distinct payload states before hashing.

### F-05 — Source batch lineage is not first-class in Kafka → Bronze → Silver
**Evidence**
- OpenAQ pipeline embeds source batch fields in the record's `metadata` map as strings.
- Open-Meteo normalization does not call `build_source_batch_metadata()` and does not attach source_batch_id.
- Kafka producer keys are partitioning/order keys; the code comments correctly state that the OpenAQ key is not a measurement identity. No source_batch_ref is attached as a Kafka header or envelope field.
- `spark/bronze/ingestion.py` writes kafka_key, raw_value, topic, partition, offset, kafka_timestamp, ingestion_timestamp and ingestion_date. It does not extract/persist source_batch_ref as a typed Bronze column.
- `spark/silver/ingestion.py` retains the JSON metadata map, but does not project or validate a source_batch_ref.
- Silver output path `batch_id=...` uses Spark Structured Streaming foreachBatch ID. This is a processing batch ID, not a source extraction batch ID.
- `ingestion/build_bronze.py` is a separate direct-API historical/raw path; its Bronze schema also has no source_batch_ref. Its global raw-payload hash dedupe is not a substitute for record identity or extraction lineage.

**Risk**
- Source-batch lineage depends on parsing nested metadata and is not consistently available across sources or ingestion paths.
- Kafka replay, producer retry, Spark replay and a new provider retrieval cannot be reliably distinguished using the current Bronze columns alone.
- Registry observation batches could be accidentally keyed by Spark micro-batch IDs, violating the registry contract.

**Disposition**
- Define a versioned source envelope with explicit source_code, dataset, source_batch_ref, extraction_run_ref, retrieved_at_utc, response_content_sha256, retrieval_mode and provider request scope.
- Bronze must persist those fields as typed, validated columns alongside raw_value and Kafka transport metadata.
- Keep Kafka topic/partition/offset and Spark micro-batch ID as separate delivery/processing lineage.
- Apply the same envelope to live Kafka ingestion and direct historical/backfill ingestion, with explicit transport mode.

### F-06 — Current stateful deduplication can hide conflicts before the registry sees them
**Evidence**
- `spark/silver/ingestion.py` applies watermark deduplication using `dropDuplicatesWithinWatermark(["record_id"])`.
- In the foreachBatch writer, same-batch conflicts are then searched by grouping surviving rows by record_id and counting distinct content_fingerprint.
- The registry is not currently wired into the stream.

**Risk**
- Because deduplication occurs before foreachBatch, multiple variants with the same record_id may be removed by streaming state before the conflict detector sees them. For OpenAQ, the key omits fingerprint by design, so a corrected value can be silently discarded within the watermark window rather than recorded as a conflict.
- Open-Meteo has null fingerprints, making distinct content variants indistinguishable to the existing same-batch conflict check.
- A registry added downstream of this dedupe would not receive all observations and would under-report conflicts.

**Disposition**
- Design conflict capture before lossy deduplication, or use a stateful operation whose output retains all identity/fingerprint variants required for audit.
- Keep a separate idempotent delivery dedupe keyed by Kafka topic/partition/offset (or a durable producer event ID) from source measurement identity dedupe.
- Add tests where same identity/different fingerprint arrives in one micro-batch, in separate micro-batches within watermark, after watermark expiry, and via Kafka replay.

## Cross-source contract proposal (not approved)

| Contract field | OpenAQ | Open-Meteo Air Quality / Weather |
|---|---|---|
| source_code | `openaq` | `open_meteo_air_quality` / `open_meteo_weather` |
| event identity | Provisional sensor + metric + UTC event period; confirm sensor scope and parameter IDs | Provisional product + governed spatial key + variable set/parameter + UTC valid time |
| content fingerprint | Provisional value/unit/location/coordinates; decide period and quality attributes | Missing today; canonical values + units + stable spatial/model semantics |
| source_batch_ref | Current response-derived ID is not a retrieval occurrence | Missing |
| response hash | Current OpenAQ helper computes it | Missing in live envelope |
| retrieval timestamp | Captured in OpenAQ metadata | Not captured in normalized record envelope |
| provider vintage / issue time | Not established by current pipeline | Not established by current pipeline |
| Bronze persistence | Nested metadata only | Missing |

## Required decisions before production integration

1. Confirm OpenAQ sensor ID uniqueness scope and sensor re-parenting semantics.
2. Confirm OpenAQ parameter identity and endpoint-specific event-period semantics.
3. Decide whether coverage, flags, period end and interval belong in measurement content fingerprint, a quality fingerprint, or metadata history.
4. Define source extraction occurrence identity separately from response content hash, including retry/restart semantics.
5. Define Open-Meteo spatial identity, provider model/domain semantics, variable/unit canonicalization, and null/missing-field behavior.
6. Confirm whether either provider exposes a trustworthy forecast/model issue timestamp. If not, explicitly mark vintage unavailable.
7. Approve a versioned source envelope and typed Bronze schema for Kafka and direct historical ingestion.
8. Redesign conflict detection so all distinct fingerprints reach the registry before lossy record deduplication.
9. Define retention, correction/revision policy, registry ownership, database HA/recovery, and backfill/reconciliation behavior.

## Validation / change boundary

- This audit is documentation-only.
- No production schema, source contract, model, registry database, Kafka topic, checkpoint, Silver/Gold data, or Azure resource was changed.
- The existing SQLite and PostgreSQL registry implementations remain reference backends and are not connected to the stream.
- Gate 0 remains **NO-GO** until the contract decisions above are reviewed and approved.

## Follow-up implementation (contract-only, 2026-12-08)

After the audit, two safe non-production changes were made:

1. Added `ingestion/utils/source_envelope.py` with a versioned v1 source-envelope builder/validator. It requires the caller to supply `source_batch_ref` and `extraction_run_ref`; it intentionally does not generate occurrence IDs because a retry must reuse the persisted original reference. It separates occurrence identity from canonical response-content SHA-256.
2. Clarified `ingestion/utils/source_batch.py`: its deterministic `sb1` value is now explicitly named `source_batch_snapshot_id`, and marked `source_batch_semantics=response_content_snapshot`. The legacy `source_batch_id` remains as a deprecated compatibility alias to avoid breaking existing consumers. It is explicitly prohibited from use as registry `batch_ref`.
3. Added contract tests in `testing/unit/ingestion/test_source_envelope.py` and a regression test demonstrating that independent retrieval timestamps with identical response content retain the same snapshot ID. This is the exact behavior that makes the legacy ID unsuitable as extraction-occurrence identity.

Validation after these changes:
- Ruff on the changed Python modules/tests: PASS.
- Focused source-envelope, source-batch, and SQLite registry tests: 38 passed.
- Full ingestion unit suite: 223 passed, 8 skipped (PostgreSQL integration suite skips without its isolated test DSN; its eight tests were separately run against disposable PostgreSQL 16 during the prior work and passed).

**Still deliberately not wired into producers, clients, Bronze, or Silver.** Durable occurrence-reference persistence and source semantics must be approved first. The v1 envelope is a contract primitive, not a claim that production lineage is fixed.

## Additional validation defect repaired

A full test collection exposed a separate Python import collision: this Windows environment has a third-party top-level `spark` package installed, and the repository's `spark/` directory had no package initializer. Python therefore imported the site-packages package and failed to resolve `spark.silver`. Added minimal `spark/__init__.py` and `spark/silver/__init__.py` package markers. The repository import now resolves to the project code.

- `import spark.silver.ingestion`: PASS.
- Full non-Spark unit suite: **314 passed, 8 skipped, 7 deselected**.
- The isolated Spark UDF test collected after the import fix, but execution on native Windows failed because the Spark Python worker process crashed (first without a configured Python worker path, then with Anaconda Python explicitly selected). This test is marked for the Linux/Docker Spark environment; it remains unverified on Windows and must be run in the project's supported Spark runtime before release.
- Ruff on changed Python files: PASS.
- Python compileall for ingestion, spark and unit tests: PASS.
- `docker compose config -q`: PASS.
- `git diff --check`: PASS (only pre-existing line-ending conversion warnings).

No attempt was made to weaken or skip the Spark test itself, and no Docker services/checkpoints/data were reset.

### Dedicated Spark test runtime result

The earlier native-Windows Spark UDF failure was followed by execution in the repository's supported isolated Docker Spark 3.5.7 test runner:
`docker compose -f docker-compose.spark-test.yml run --rm spark-tests` → **7 passed in 18.66s**, exit code 0. This includes the Spark invalid-identity/quarantine test. The temporary runner container was removed by `--rm`; the existing long-running platform services were not restarted.


## Follow-up implementation — Silver conflict-preserving payload fingerprint (2026-12-08)

A streaming correctness defect was confirmed: watermark deduplication by `record_id` ran before `foreachBatch`, so distinct content variants could be discarded before conflict detection. Open-Meteo records also carried null content fingerprints.

Implemented in `spark/silver/ingestion.py`:
- OpenAQ retains its existing provisional value/location fingerprint.
- Open-Meteo now receives a provisional payload-variant fingerprint over sorted data values and captured unit/request/grid/model metadata.
- The streaming dedupe uses a payload-aware composite string in the existing single-string `record_id` state-key column, then restores the original logical record ID immediately after the watermark operator. This preserves the state key column name/type while exact identity+payload replays remain deduplicated within the watermark and different payload variants can reach the existing foreachBatch conflict detector.
- The Open-Meteo fingerprint is explicitly **conflict-detection-only**. It is not approved as a cross-batch source-record fingerprint or model-vintage identifier.

Regression tests prove distinct OpenAQ and Open-Meteo payloads with the same logical record identity receive different fingerprints.

Validation: isolated Docker Spark 3.5.7 runner **10 passed in 20.93s**; Ruff PASS; Python compileall PASS.

Boundary: this does not solve cross-micro-batch conflict registration, source extraction occurrence identity, provider model vintage, or checkpoint migration. Existing checkpoints were not reset or rewritten. The changed dedupe key must be rolled out only with a separately reviewed checkpoint/state migration plan. No production data or Azure resources were changed.


## Provider documentation verification — event-period and forecast vintage constraints (2026-12-08)

Authoritative provider documentation was checked against the current implementation:

### OpenAQ
- The Sensors resource describes each sensor as having a unique ID and says one or more sensors belong to a Location. The documentation does not explicitly state the cross-location uniqueness/re-parenting guarantees required by this project's identity contract. Keep global sensor-ID scope as **not yet contract-approved**.
- The Measurements resource distinguishes raw upstream `/measurements` from `/hours`, which is an hourly mean. OpenAQ's datetime convention is exclusive time-ending: a 03:00 timestamp for an hourly record represents 02:00–02:59. The current Silver `m1` key uses sensor + pollutant text + UTC timestamp, but does not include period end/interval or an endpoint/resource semantic. Do not use the same identity version indiscriminately for raw and rolled-up resources.
- Required next identity-contract review: include stable provider parameter ID where available, endpoint/aggregation resource, canonical UTC period end/start semantics and interval. Any identity-version change requires a controlled backfill/checkpoint/consumer migration; do not silently mutate existing IDs.

Official references:
- https://docs.openaq.org/resources/sensors
- https://docs.openaq.org/resources/measurements
- https://docs.openaq.org/using-the-api/dates-datetimes
- https://docs.openaq.org/resources/latest

### Open-Meteo Air Quality
- The current official Air Quality API documentation lists CAMS Global as 0.4° (~45 km), 3-hourly, five-day forecast, updated every 12 hours; CAMS Europe is a different 0.1° product with hourly resolution and four-day forecast. The generic API parameter allows up to seven forecast days, but that generic maximum must not be misrepresented as seven days of CAMS Global product availability.
- The official model-updates documentation explains that API hourly output may be interpolated from underlying 3- or 6-hour model steps; temporal_resolution_seconds is the provider metadata field that distinguishes native resolution when exposed. Our captured response has no model field and does not include a trustworthy run-initialization timestamp.
- Open-Meteo's Single Runs API describes archived individual model runs and a `run` initialization parameter for supported models, with most model archives beginning 2026-04-02. The documentation reviewed does not establish that the current CAMS Global Air Quality request can use that exact run archive. Do not infer CAMS forecast vintage from request time, generationtime_ms, or the latest-model endpoint.
- Consequence: a seven-day provider CAMS Global air-quality forecast is not evidenced by the current provider product. The ML 168-hour research evaluator is a separate product and remains unqualified until adequate historical target coverage and leakage-safe evaluation exist.

Official references:
- https://open-meteo.com/en/docs/air-quality-api
- https://open-meteo.com/en/docs/model-updates
- https://open-meteo.com/en/docs/single-runs-api

### Gate impact
These sources sharpen the unresolved contract rather than close it. OpenAQ identity still needs explicit scope/period decisions and a versioned migration. Open-Meteo CAMS Global's documented native product horizon is five days, not seven, and run-vintage availability for this endpoint is not established. No production code, API client, DWH schema, or data was changed by this documentation review.


## Follow-up implementation — durable extraction occurrence references (2026-12-08)

The API-to-Kafka ingestion boundary now receives a retry-stable extraction-run reference from Airflow:
- `airflow/dags/eaqi_local_ingestion.py` passes `<dag_id>:<run_id>` into `run_ingestion`. Airflow task retries retain the same run ID.
- `derive_source_batch_ref()` hashes the run reference and endpoint request scope (source, dataset, endpoint, parameters, requested range). It deliberately excludes response hash and retrieval time. Thus retries reuse one source occurrence reference while new scheduled runs and different requests receive distinct references.
- OpenAQ adds the v1 envelope per location latest response. Open-Meteo clients retain request parameters, endpoint and retrieval timestamp; the shared pipeline adds the v1 envelope per source/governorate response.
- Each record carries `source_batch_ref`, `extraction_run_ref`, `retrieved_at_utc`, `response_content_sha256`, `retrieval_mode`, `source_envelope_version`, and canonical `source_envelope_json` inside the existing metadata map. The current Bronze raw JSON therefore retains the envelope without changing the Bronze schema.

Tests cover deterministic retry reuse, new-run separation and request-scope separation. Validation: focused source envelope/OpenAQ/Open-Meteo/Airflow tests **50 passed**; ingestion + Airflow suites **242 passed, 8 skipped**; Ruff and compileall PASS.

This improves F-03/F-05 at the source record boundary but does not close typed Bronze projection, cross-batch registry integration, durable registry HA/retention, or provider semantic approval. Standalone invocation generates a fresh UUID unless the caller supplies a stable extraction reference. No active services were restarted and no production records were rewritten.


## Additional authoritative evidence — UM003 and Azure Databricks network prerequisites (2026-12-08)

### OpenAQ UM003
The official OpenAQ country resource example includes parameter ID 125, name `um003`, and unit `particles/cm³`. The OpenAQ Parameters resource defines parameter metadata fields including ID, name, units, display name and description. This confirms the unit is a particle-count concentration, not a PM mass-concentration unit such as µg/m³. The current DWH prototype correctly keeps UM003 quarantined and does not map it to PM1 or PM2.5. The official parameter description for the exact ID/size-channel semantics still needs a live parameter-resource capture or provider confirmation before a conformed metric definition is approved.

References:
- https://docs.openaq.org/resources/countries
- https://docs.openaq.org/resources/parameters
- https://docs.openaq.org/api/operations/parameter_get_v3_parameters__parameters_id__get

### Azure Databricks IaC gap confirmed
Read-only review of `infra/azure/main.bicep` and `infra/azure/modules/platform.bicep` confirms:
- The Databricks workspace resource is created without VNet injection properties or dedicated host/container subnet references.
- The only platform VNet currently exists conditionally for the Container Apps environment, not as a Databricks workspace VNet.
- No dedicated Databricks host/container subnets, Databricks-managed subnet NSGs/delegations, private endpoint subnet, Storage/DFS private endpoints, Event Hubs private endpoint, or corresponding private DNS zones are declared in the platform module.
- The current template's `allowPublicNetworkAccess=false` default is not sufficient by itself: with no private endpoints and no egress path, workloads would not be able to reach required services.

Microsoft's current Databricks guidance requires a customer VNet with two dedicated workspace subnets (host/container), each /26 or larger, and explicit outbound connectivity for new VNets after 2026-03-31. Private Link designs may additionally require a transit VNet/private endpoint subnet and distinct private endpoints for workspace/UI and compute-plane connectivity. Event Hubs private endpoints require a VNet/subnet and can affect trusted-service integrations.

References:
- https://learn.microsoft.com/en-us/azure/databricks/security/network/classic/vnet-inject
- https://learn.microsoft.com/en-us/azure/databricks/security/network/concepts/privatelink-concepts
- https://learn.microsoft.com/en-us/azure/event-hubs/private-link-service

No Bicep change or deployment was made: the network CIDRs, topology, external VPN overlap, egress method, SKU/cost and security policy still need owner approval. Treat Azure private networking P0 as open.


## Typed Silver lineage projection — follow-up (2026-12-08)

The streaming Silver parser now validates the v1 envelope stored in Bronze `raw_value` and projects its core lineage into typed nullable Silver columns. Legacy rows without envelope metadata remain readable; partial/malformed envelopes are quarantined. The projected fields are source batch reference, extraction run reference, envelope version, UTC retrieval timestamp, response SHA-256, retrieval mode and the full JSON envelope. Source/dataset/type, reference format, timezone-aware timestamp, digest syntax and flattened-vs-JSON consistency are checked. Dedicated Spark 3.5.7 tests: 13 passed.

This does not change the Bronze Parquet schema or the canonical DWH. The legacy Gold reader currently ignores these additive Silver fields, so Gold-level source-batch provenance still needs an approved product contract. No active Silver streaming query was restarted; do not roll this change onto the existing checkpoint without an isolated compatibility test and rollout plan.


The typed Silver projection also exposes `source_dataset`, `source_type`, and `source_endpoint` as first-class columns. The Spark regression asserts these values against the serialized v1 envelope. This is an additive source-curation layer change only; the canonical DWH contract remains frozen pending Gate 0.
