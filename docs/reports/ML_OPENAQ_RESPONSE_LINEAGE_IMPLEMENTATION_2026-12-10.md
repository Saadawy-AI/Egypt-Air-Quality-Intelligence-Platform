# EAQI OpenAQ Exact-Response Lineage — Implementation Checkpoint (2026-12-10)

## Status

Local implementation and test verification completed. The live OpenAQ API ingestion was not executed; historical Bronze events were not modified. The v6 panel rebuild and audits are prepared for the next separately approved ingestion.

## Changes implemented

### HTTP response capture

- \`ingestion/openaq/client.py\` captures request-start and response-received UTC timestamps around each successful HTTP response.
- Uses the exact \`requests.Response.content\` bytes to compute SHA-256 and byte length.
- Captures HTTP status, URL origin/path with query parameters removed, and allowlisted non-sensitive response headers.
- API keys and authorization headers are never copied into lineage metadata.
- Pagination records a per-page response descriptor with endpoint, page number, safe request parameters, and the inclusive/exclusive record range in the flattened result list.
- Added \`get_response_batches(endpoint)\` to retrieve the exact response descriptors for the most recent fetch of an endpoint.

### Normalization and event metadata

- \`ingestion/openaq/pipeline.py\` attaches the exact measurement-page response descriptor to each normalized measurement by its page record range.
- It also preserves the sensor-catalogue and previously fetched location-catalogue response descriptors.
- Each event receives \`http_response_body_sha256\`, \`http_response_received_at_utc\`, \`source_response_lineage_json\`, and \`provider_availability_verified=false\`.
- The source envelope's canonical JSON response digest remains separate from the raw HTTP body digest.
- The exact response retrieval timestamp is not represented as provider publication/availability time. Provider availability remains explicitly unverified.
- Existing clients/mocks without response-capture support continue to run, but their events are marked as missing exact measurement-response evidence.

### v6 panel extraction preparation

- Added \`ingestion/utils/openaq_response_vintage.py\`, a fail-closed extractor for the new OpenAQ response lineage.
- It validates SHA-256 format and timezone-aware response timestamps, extracts response status/date/ETag/byte count, and records sensor-catalogue response hashes.
- It always sets \`availability_verified=false\` and \`available_at_utc=null\`; station observation retrieval is not provider publication evidence.
- Prepared \`scripts/build_multisource_bronze_panels_v6.py\` to populate OpenAQ Bronze panel retrieval time, raw response hash, response binding, HTTP status and response byte count.
- Prepared \`scripts/build_multisource_ml_panels_v6.py\` to build v6 as a copy-forward from v5, preserving non-Bronze panels.
- Prepared \`scripts/run_multisource_v6_audits.py\` to rerun canonical adapter, PIT and artifact-integrity checks after v6 is built.
- v6 was not built yet because the current Bronze records predate the new response metadata.

## Tests and verification

- Full unit suite: **500 passed, 13 skipped**.
- Ruff on all changed/new implementation and test files: passed.
- Python compileall: passed.
- \`git diff --check\`: passed (existing CRLF normalization warnings only).
- New tests cover exact raw response hashing, query-string removal, page-to-record range mapping, pipeline propagation of measurement and sensor response hashes, malformed/missing evidence rejection, and the non-promotion of retrieval time to provider availability.
- Existing Silver \`RECORD_SCHEMA.metadata\` is a string map, so the serialized lineage JSON and scalar response fields fit the current record metadata contract without changing the Silver schema.

## Remaining gates

1. A separately approved OpenAQ API ingestion run is required to create new Bronze events containing the captured response metadata. No API request, Kafka publish, or ingestion job was started in this pass.
2. After that ingestion, run \`python scripts/build_multisource_ml_panels_v6.py\`, then \`python scripts/run_multisource_v6_audits.py\`.
3. OpenAQ remains a station-point reference/label candidate only after sensor QA, coordinate verification, unit/averaging-period checks, temporal coverage and spatial-support review. It is not a national governorate-area label.
4. Provider publication time is not established by retrieval timestamp; therefore this work does not make OpenAQ an operational predictor or set PIT eligibility to true.

## Change boundary

No model training or tuning, Databricks/Azure job, paid compute, production deployment, model registry, ML Gold publication, scheduled inference, Git commit or push occurred. Existing v4/v5 outputs and backups were preserved.

## Follow-up checkpoint — strict page lineage and completed v6 build (2026-12-10)

### OpenAQ pipeline hardening
- The pipeline now requires valid exact-response descriptors for every record returned by each of the three OpenAQ API scopes: Egypt locations, each location's sensor catalogue, and its latest-measurement pages.
- Page descriptors must contain a response-bound marker, timezone-aware response-received timestamp, lowercase SHA-256 body hash, valid page record range, and (when supplied) a successful 2xx HTTP status.
- Each measurement event is associated with exactly one measurement page, its specific sensor-catalogue page, and the specific location-catalogue page. This prevents attaching an unrelated page's response hash and avoids copying the entire country's location-page list into every event.
- Missing, overlapping, malformed or incomplete page evidence rejects that location before normalization. It cannot silently fall back to a local ingestion time.
- `openaq_response_vintage.py` marks lineage complete only when exact response evidence exists for the measurement, sensor metadata and location metadata. It still never sets provider availability to true.
- Tests include rejection for missing response evidence, overlapping page ranges, and timezone-naive timestamps.

### v6 panels built and audited
- Successfully built `data/processed/ml_multisource_v6` as a versioned copy-forward from v5.
- All 19 registry panel paths now point to their v6 copies (rather than retaining v4/v5 paths); each copied file's SHA-256 was checked against the inherited registry digest before rebinding.
- Updated Bronze panel rows:
  - Open-Meteo AQ: 1,258,572.
  - Open-Meteo Weather: 974,010.
  - OpenAQ measurements: 1,015.
- These are historical Bronze records collected before the new API response metadata was added. Consequently OpenAQ currently still has 0 retrieval timestamps and 0 raw response hashes; this is expected and confirms we did not fabricate historical lineage.
- 22 unreadable Bronze Parquet files remain reported as warnings (18 AQ, 2 Weather, 2 OpenAQ). Original Bronze files remain untouched.
- v6 canonical adapter audit: 19 panels covered, 5 canonical adapter panels, 14 metadata-only panels, 1,026,359 canonical rows; every row remains `BLOCKED_MISSING_REQUIRED_SOURCE_EVIDENCE`.
- v6 PIT audit: 19 registered panels audited, 0 missing panels, 0 PIT-ready rows.
- Canonical Parquet verification passed: 1,026,359 rows, 44 row groups, 13,623,855 bytes, all statuses blocked; all artifact hashes and source panel registry hash verified.
- v6 reports:
  - `docs/reports/ML_MULTI_SOURCE_PANEL_BUILD_V6_2026-12-10.md`
  - `docs/reports/ML_MULTI_SOURCE_CANONICAL_ADAPTER_AUDIT_V6_2026-12-10.md`
  - `docs/reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V6_2026-12-10.md`

### Final local verification
- Full unit suite after strict OpenAQ page-lineage changes: **502 passed, 13 skipped**, one non-blocking Joblib Windows physical-core detection warning.
- Ruff, compileall, git diff --check and v6 canonical Parquet/artifact verification passed.

### Remaining boundary
No OpenAQ API fetch or ingestion job was executed, no Kafka publish occurred, and no model was trained. The v6 build is a local reconstruction of existing v5 data, not evidence that the new response-capture path has already been exercised against live OpenAQ. A separately authorized ingestion is still needed to generate fresh Bronze events using the new location/sensor/measurement response lineage. Even then, provider publication time remains unverified and OpenAQ is a station-point reference only pending sensor/coordinate/unit/averaging-period and temporal QA.
