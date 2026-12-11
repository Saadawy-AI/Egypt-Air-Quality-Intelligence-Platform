# Local Platform Remediation Audit

**Date:** 2026-12-08
**Scope:** Local repository, local Docker configuration, local Python/Spark contracts, tests and documentation
**Azure:** Excluded; no Azure resource or infrastructure was inspected or modified

## Executive status

**PARTIAL — critical P0/P1 defects remain outside the safe local offline remediation scope.**

The local deterministic suite passes, Compose validates, IoT active source/service definitions were removed, measurement identity and source-batch utilities were implemented, conflict-aware historical replay was strengthened, and ML training was moved away from OLAP. The canonical Silver DWH publisher, live Spark integration, live Docker runtime, seven-day forecasting, and end-to-end lineage remain blocked or not executed safely.

## Baseline and safety

- Git status was inspected before edits.
- Existing modified and untracked user work was preserved.
- No reset, clean, checkout, stash, commit or push was performed.
- No Docker volume, container data, Kafka topic, PostgreSQL database, Spark checkpoint or Bronze/Silver/Gold data was deleted or overwritten.
- No real ingestion, backfill, ML training, DAG or Docker service restart was triggered.
- No Azure operation was performed.

## Implemented fixes

| Area | Status | Evidence |
|---|---|---|
| IoT active source removal | PASS | `ingestion/sources/__init__.py` contains exactly the three approved sources; removed MQTT and MQTT-Kafka Bridge rows from the active OLTP seed |
| Source registry tests | PASS | Registry tests verify exactly OpenAQ and both Open-Meteo sources |
| Canonical OpenAQ identity | PARTIAL | Versioned `m1` identity and `c1` fingerprint exist and exclude value from identity |
| Historical replay | PARTIAL | Missing legacy IDs are now reconstructed as canonical identities; exact duplicates and published conflicts are audited |
| Kafka key lineage | PARTIAL | OpenAQ Kafka keys use canonical measurement identity when all required identity fields are valid |
| Source batch metadata | PARTIAL | Deterministic source-batch helper added and integrated for latest/historical OpenAQ collection |
| Record lineage primitives | PARTIAL | Lineage event and sidecar helpers exist; historical delivery does not fabricate Kafka metadata |
| DWH publication helpers | PARTIAL | SHA256, manifest validation and manifest-written-last staging helpers exist |
| Spark within-microbatch conflict detection | PARTIAL | Conflicting fingerprint variants are marked and quarantined before exact-duplicate drop |
| Canonical DWH grain review | PARTIAL | Prototype removes the unsupported `dim_sensor` dimension; fact design preserves sensor/key and now includes `source_sensor_id` |
| ML lake dependency | PARTIAL | PM2.5 trainer reads Gold Parquet under the lake root and no longer reads OLAP |
| Compose ML boundary | PASS | ML trainer has no OLTP/OLAP network or database credentials |
| Documentation status | PARTIAL | Added this remediation and retained historical IoT documents as archive/obsolete context |

## Changed files

### Source and identity

- `ingestion/load_openaq_historical_silver.py`
- `ingestion/producers/kafka_producer.py`
- `ingestion/openaq/pipeline.py`
- `ingestion/backfill_openaq.py`
- `ingestion/utils/source_batch.py`
- `ingestion/utils/record_lineage.py`
- `ingestion/utils/dwh_publication.py`

### Spark and DWH

- `spark/silver/ingestion.py`
- `spark/dwh/openaq_observation.py`

### Database and ML

- `postgres/oltp/schema.sql`
- `ml/training/train_pm25.py`
- `ml/requirements.txt`
- `docker-compose.yml`

### Tests

- `testing/unit/ingestion/test_openaq_historical_loader.py`
- `testing/unit/ingestion/test_source_registry.py`
- `testing/unit/ingestion/test_kafka.py`
- `testing/unit/postgres/test_database_separation_contract.py`
- `testing/unit/ml/test_train_pm25.py`
- `testing/unit/ingestion/test_source_batch_lineage_publication.py`

## Test evidence

| Validation | Result |
|---|---|
| Python pytest suite | PASS — 289 passed, 3 subtests passed |
| Ruff | PASS — all checks passed |
| Docker Compose validation | PASS — `docker compose config -q` exited 0 |
| VS Code test discovery | NOT TESTED — no test controller available |
| Live Docker container integration | NOT TESTED — no services restarted or data workflow triggered |
| Live Kafka replay/conflict | NOT TESTED — no Kafka state or offsets changed |
| Live Spark publication | NOT TESTED — no checkpoints or lake datasets changed |
| Live OLTP/OLAP database separation | NOT TESTED in this remediation run; existing repository tests and static configuration passed |
| Azure | EXCLUDED |

## Root causes and remediations

1. **Legacy MQTT and Wokwi definitions remained in active database service seed data.**
   - Root cause: IoT removal had deleted code but left seed rows.
   - Fix: removed MQTT and MQTT-Kafka Bridge rows from the active OLTP schema seed.

2. **Historical replay used legacy string IDs instead of canonical measurement identity.**
   - Root cause: `source:sensor:metric:timestamp` fallback was performed before canonical content classification.
   - Fix: canonical `m1` identity is reconstructed by the historical loader.

3. **Historical and streaming conflict handling diverged.**
   - Root cause: streaming deduplicated by `record_id` with watermark state only.
   - Fix: Spark now computes canonical fingerprint variants and quarantines conflicting variants within a micro-batch before exact duplicate drop.

4. **Kafka keys were not tied to the approved measurement identity contract.**
   - Root cause: OpenAQ keys used a sensor/metric partition string.
   - Fix: valid OpenAQ records now use `m1` identity as the Kafka key.

5. **ML training read OLAP directly.**
   - Root cause: `train_pm25.py` executed SQL against `core.fact...`.
   - Fix: trainer reads lake-backed Gold Parquet; Compose no longer grants it OLTP or OLAP database credentials.

6. **Canonical Silver/Gold publication lacked reusable manifest helpers.**
   - Root cause: existing Spark writers used `_SUCCESS` or `_SUCCESS`-style commit indicators.
   - Fix: added SHA256 and manifest-written-last staging helpers, but the live Spark writers are not yet converted end-to-end.

## Remaining blockers

| Priority | Requirement | Status | Exact blocker |
|---|---|---|---|
| P0 | Canonical Silver DWH publication | BLOCKED | Contract owner approval and live staged publication run are still required |
| P0 | Conflict against already-published Silver streaming records | PARTIAL | Historical loader compares published records; live Spark does not yet maintain a durable cross-batch published-record index |
| P0 | Delivery/source lineage persisted in Lake | PARTIAL | Utility primitives exist; Bronze-to-Silver sidecar is not emitted by live Spark jobs |
| P0 | Gold consumers require manifests | FAIL | Current Gold writer still consumes `_SUCCESS` notification paths and has no canonical Silver manifest gate |
| P1 | Silver DWH fact/dimension build | PARTIAL | Prototype exists, but it is explicitly not production and not fully published |
| P1 | 7-day/8-hour forecast contract | NOT IMPLEMENTED | Provider vintage, 168-hour completeness, period aggregation and forecast verification are not wired |
| P1 | Gold ML feature product | PARTIAL | Trainer consumes existing Gold aggregates; a versioned Gold ML feature manifest/dataset is not published |
| P2 | Live Kafka/Spark integration | NOT TESTED | Requires safe local integration approval and may affect running state |
| P2 | Live Docker runtime | NOT TESTED | Existing runtime evidence remains separate; no restart or data workflow was triggered |
| P2 | Forecast verification | NOT IMPLEMENTED | No 7-day actual-versus-prediction verification pipeline |

## IoT assessment

Active source registry, ingestion code paths and tests contain no MQTT/Wokwi/ESP32 IoT source. Archive SQL and historical reports may mention removed IoT components; those files are historical or explicitly archived and must not be treated as active implementation.

## Data integrity assessment

- Exact duplicate and conflict semantics are improved for historical replay.
- Streaming conflict variants are now detectable within a micro-batch.
- Cross-watermark and cross-published-batch conflict detection is not fully durable.
- Existing Silver data was not modified.
- Historical replay remains idempotent in dry-run and rejects publication overwrite of existing batch IDs.

## Idempotency assessment

- Batch identity utility remains deterministic.
- Historical batch publication refuses existing batch/audit directories.
- Gold current stable batch IDs remain compatibility behavior, not canonical Silver manifest publication.
- Live reprocessing must still be integrated and tested against committed manifests.

## Lineage assessment

- Source-batch helper: PARTIAL.
- Kafka transport metadata: PARTIAL.
- Bronze-to-Silver sidecar: BLOCKED until live Spark output integration.
- Historical lineage: PARTIAL.

## Architecture compliance

| Requirement | Status |
|---|---|
| Exactly three active ingestion sources | PASS |
| OLTP/OLAP separation | PASS at static/local test level |
| ML not sourced from OLTP/OLAP | PASS for the local PM2.5 trainer after remediation |
| Airflow no Spark transformation execution | PARTIAL / unchanged and not live-tested |
| Streaming and historical canonical identity | PARTIAL |
| Conflict before dedupe | PARTIAL |
| Canonical Silver DWH | BLOCKED |
| Gold manifest publication | BLOCKED |
| 7-day/8-hour forecasts | NOT IMPLEMENTED |
| Docker Compose validation | PASS |

## Final decision

The platform is not ready for final production or local end-to-end certification. P0 remains open for committed Silver DWH publication, durable cross-batch conflict detection, Gold manifest gates and live record lineage. No Azure deployment readiness claim is made.
