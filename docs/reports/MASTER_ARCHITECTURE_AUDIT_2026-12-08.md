# Master Architecture Audit

**Audit date:** 2026-12-08
**Scope:** Repository implementation and documentation against the master architecture specification supplied for this audit.
**Azure resource changes:** None.
**Persistent-data changes:** None.
**Git operations:** None. No commit or push was created.

## Executive decision

**Current status: LOCALLY OPERATIONAL, NOT PRODUCTION-READY.**

The repository implements substantial local-first ingestion, local Spark processing, separate OLTP/OLAP PostgreSQL services, broker-neutral transport, Gold loading, monitoring, and orchestration preparation. However, the canonical dimensional Silver DWH, Azure Databricks execution, Azure Event Hubs deployment, Azure PostgreSQL deployment, production ML inference, seven-day forecasts, private Azure networking, and complete cloud cutover remain incomplete or unverified.

## Validation performed

| Check | Result | Evidence |
|---|---|---|
| Deterministic pytest suite | PASS | 283 passed, 3 subtests passed, 4 deprecation warnings |
| Ruff lint | PASS after edit | Initial run found one unused `LongType` import; removed it, rerun passed |
| Docker Compose model | PASS | `docker compose config -q` exited 0 |
| Azure deployment | NOT TESTED | No Azure resource was read or modified |
| Live Docker runtime | NOT RE-RUN | Existing runtime evidence is preserved from repository reports |
| Live Spark/ML/Kafka workflows | NOT TRIGGERED | External-side-effect workflows were not run |

## Architecture report

### Implemented

- Source ingestion modules exist for OpenAQ, Open-Meteo air quality, and Open-Meteo weather.
- Kafka transport is broker-neutral through `KAFKA_BROKER_KIND`.
- Local Kafka and Bronze/Silver/Gold lake paths are implemented.
- Bronze, Silver, and Gold Spark jobs exist and remain outside Airflow.
- Independent local OLTP and OLAP PostgreSQL servers, volumes, roles, networks, and schemas exist.
- Streamlit Operations and Streamlit Analytics are separated into OLTP-only and OLAP-only containers.
- The Gold loader reconciles analytical batches and maintains OLTP/OLAP status handoff.
- Airflow uses the local Docker executor and has Databricks Jobs API orchestration adapters for cloud work.
- Azure Bicep defines storage, Event Hubs, Databricks, Container Apps, and isolated PostgreSQL resource boundaries.
- CI performs lint, Python tests, Compose validation, and Bicep compilation.

### Partial

- Bronze/Silver processing is implemented as current curated datasets, but the canonical versioned Silver dimensional DWH is not published.
- OLAP contains the target warehouse schema and is served locally, while the current Gold-to-OLAP loader does not load committed Silver DWH manifests.
- Gold aggregation produces analytical/hourly products, but provider forecast vintages and forecast facts are not fully modeled in the active pipeline.
- ML training has one-hour-ahead candidate PM2.5 evaluation and OLAP registry metadata, but no approved production deployment or production inference adapter.
- Azure infrastructure is prepared as cost-controlled IaC, but private network dependencies and workload identity are incomplete.

### Not implemented or not verified

- Azure Databricks workspace and live jobs.
- Live Azure Event Hubs and Kafka-compatible producer/consumer operation.
- Azure PostgreSQL deployment and cloud cutover.
- Production seven-day air-quality and weather forecast publication.
- Silver batch-manifest-gated Gold and ML loading.
- Container Apps deployment.
- Unity Catalog/workspace credential objects.
- Azure private endpoints/DNS and Databricks VNet injection.
- Full source parity and historical legacy-migration certification.

## Architecture compliance matrix

| Requirement | Current implementation | Evidence | Status | Required action |
|---|---|---|---|---|
| Bronze is raw data | Bronze ingestion preserves source payload and Kafka metadata | `ingestion/build_bronze.py`, `spark/bronze/ingestion.py` | PASS | Maintain raw retention and reject only documented invalid transport data |
| Silver is dimensional DWH | Current curated Silver datasets exist; canonical dimensions/facts are not published | `spark/silver/ingestion.py`, `docs/architecture/AZURE_DWH_IMPLEMENTATION_READINESS_2026-12-06.md` | FAIL | Implement versioned DWH dimensions/facts/manifests |
| Gold is ML/analytics products | Gold hourly aggregation and analytical products exist | `spark/gold/aggregation.py`, `postgres/loaders/gold_loader.py` | PARTIAL | Separate/provider-vintage forecasts and validated DWH products |
| OLTP/OLAP separated | Independent local servers, networks, roles, and containers | `docker-compose.yml`, `postgres/oltp/schema.sql`, `postgres/olap/schema.sql` | PASS | Preserve boundary through Azure cutover |
| PostgreSQL does not replace Silver | Silver lake DWH target remains separate | `spark/lake_paths.py`, target architecture docs | PASS | Implement the intended DWH rather than conflating OLAP with Silver |
| Streamlit operations uses OLTP only | Operations container/credentials are OLTP-scoped | `streamlit/pages/03_Platform_Operations.py`, Compose separation | PASS | Add automated runtime-boundary verification to CI |
| Streamlit analytics uses OLAP only | Analytics container/credentials are OLAP-scoped | `streamlit/pages/02_Machine_Learning.py`, Compose separation | PASS | Add automated runtime-boundary verification to CI |
| ML consumes Silver/Gold or OLAP; not OLTP | PM2.5 trainer reads OLAP; no production inference adapter | `ml/training/train_pm25.py`, `ml/inference/README.md` | PARTIAL | Add explicit approved-model and Silver/Gold lineage |
| Airflow orchestrates; Databricks executes production Spark | Databricks DAG adapters exist; live jobs not deployed | `airflow/dags/eaqi_databricks_data_pipeline.py`, `eaqi_databricks_ml.py` | PARTIAL | Deploy jobs/workspace and verify live execution |
| Kafka local / Event Hubs production | Local Kafka implemented; Event Hubs is IaC-only | `ingestion/config/kafka_security.py`, `spark/kafka_security.py`, Bicep | PARTIAL | Deploy and test Event Hubs under explicit approval |
| Historical/streaming identity contract shared | Batch and measurement identity utilities exist | `ingestion/utils/measurement_identity.py`, `batch_identity.py`, identity tests | PASS | Extend the contract to provider forecast vintage if implemented |
| Identity and fingerprint remain separate | Separate concepts exist | `ingestion/utils/measurement_identity.py`, Silver implementation/tests | PASS | Preserve them in DWH and lineage |
| Conflict detection before dedupe | Documented and represented in ingestion/Silver logic | Silver validation/deduplication tests | PARTIAL | Verify with edge-case integration tests |
| Published DWH batch manifest required | DWH manifest schema/contracts exist; live publication not implemented | `docs/architecture/dwh/contracts/silver_dwh_batch_manifest_v0.1.schema.json` | FAIL | Implement atomic publication and validation |
| Gold references committed Silver batches | Current Gold consumes existing Silver datasets but does not enforce canonical Silver manifests | `spark/gold/aggregation.py` | FAIL | Gate notifications and Gold batches on committed manifests |
| Provider forecasts and ML predictions separated | Forecast schemas exist, but active provider forecast loading is incomplete | `postgres/olap/schema.sql`, forecasting gap report | FAIL | Preserve vintage and route separately |
| US AQI and European AQI distinguishable | AQI metric handling exists; distinction needs end-to-end contract verification | Gold metric selection and OLAP dimensions | PARTIAL | Add explicit standards/sources tests |
| IoT/MQTT excluded from active scope | No active IoT services found | Repository composition and target docs | PASS | Preserve retained historical migration data |
| Azure paid resources unchanged | No deployment performed | Audit action record | PASS | Remain guarded until separate approval |

## Data flow

### 1. External sources to Bronze

```mermaid
flowchart LR
  A[OpenAQ] --> I[Python ingestion]
  B[Open-Meteo AQ] --> I
  C[Open-Meteo Weather] --> I
  I --> K[Kafka or Event Hubs endpoint]
  K --> BZ[ADLS/local Bronze raw]
```

### 2. Bronze to Silver

```mermaid
flowchart LR
  BZ[Bronze raw] --> V[Validation]
  V --> C[Conflict detection]
  C --> D[Deduplication]
  D --> I[Curated Silver datasets]
  I -. target gap .-> DH[Dimensional DWH dimensions/facts]
```

### 3. Silver to Gold

```mermaid
flowchart LR
  S[Committed Silver batch] --> G[Gold aggregation]
  G --> ML[ML feature/training products]
  G --> AN[Analytics aggregates]
  DH[Validated DWH manifest] -. not yet gated .-> G
```

### 4. Gold to OLAP

```mermaid
flowchart LR
  Gold[Gold immutable batch] --> L[Gold loader]
  L --> OLAP[egypt_air_warehouse]
  L --> OLTP[egypt_air_operations ledger]
  OLAP --> ST[Streamlit Analytics]
```

### 5. ML training and forecasting

```mermaid
flowchart LR
  OLAP[OLAP observed facts] --> T[Candidate PM2.5 training]
  T --> R[Model/evaluation registry]
  T -. not approved .-> INF[Production inference]
  INF -. not implemented .-> F[Seven-day forecast fact]
```

### 6. Airflow orchestration

```mermaid
flowchart LR
  AF[Airflow] --> DI[Databricks submit/poll]
  AF --> LI[Local ingestion]
  AF --> PH[Platform health]
  DI --> DBX[Azure Databricks jobs]
```

### 7. OLTP operations

```mermaid
flowchart LR
  OPS[Streamlit Operations] -->|OLTP credentials only| O[egypt_air_operations]
  MON[Monitoring] -->|read/write| O
  LOADER[Gold loader bridge] -->|status only| O
```

### 8. Full architecture

```mermaid
flowchart LR
  SRC[External sources] --> ING[Python ingestion]
  ING --> BUS[Kafka / Event Hubs]
  BUS --> B[Bronze]
  B --> SP[Spark/Databricks]
  SP --> S[Silver dimensional DWH]
  S --> G[Gold ML/analytics]
  G --> L[Gold loader]
  L --> OLP[OLTP operations]
  L --> OLA[OLAP analytics]
  AF[Airflow] -->|orchestrates| SP
  ST1[Operations UI] --> OLP
  ST2[Analytics/ML UI] --> OLA
```

## Repository dependency map

| Area | Critical modules | Dependencies |
|---|---|---|
| Ingestion | `ingestion/main.py`, `ingestion/openaq/pipeline.py`, `ingestion/common/open_meteo_pipeline.py` | Source APIs, Kafka/Event Hubs, Bronze lake |
| Bronze | `spark/bronze/ingestion.py` | Kafka, Bronze lake, checkpoints |
| Silver | `spark/silver/ingestion.py`, `spark/dwh/openaq_observation.py` | Bronze lake, Spark, Kafka security, DWH contracts |
| Gold | `spark/gold/aggregation.py` | Committed Silver, lake notifications |
| OLTP | `postgres/oltp/schema.sql`, monitoring/loaders | PostgreSQL, Gold loader bridge |
| OLAP | `postgres/olap/schema.sql`, `postgres/loaders/gold_loader.py` | PostgreSQL, Gold batches |
| ML | `ml/training/train_pm25.py`, `ml/training/experiment_pm25_weather.py` | OLAP actual observations, scikit-learn, joblib |
| Orchestration | `airflow/dags/*.py` | Airflow, Databricks API, Kafka/Spark/PostgreSQL health |
| Applications | `streamlit/app.py`, `streamlit/pages/*.py` | Isolated database roles and networks |
| Infrastructure | `infra/azure/main.bicep`, `infra/azure/modules/*.bicep` | Azure CLI/Bicep, explicit deployment approval |
| Tests | `testing/unit`, `testing/integration`, `postgres/tests` | pytest, optional PySpark environment |

## Risk register

| ID | Risk | Severity | Impact | Likelihood | Evidence | Mitigation | Dependencies |
|---|---|---|---:|---:|---|---|---|
| R1 | Canonical Silver DWH not implemented | Critical | ML/analytics may diverge from conformed dimensions | High | `silver/dwh/v1` empty; existing Silver is curated ingestion output | Implement dimensional contracts, manifests and DQ gates | DWH contract approval, Spark implementation |
| R2 | Production forecasting is not implemented | Critical | Platform cannot meet seven-day forecast requirement | High | Forecast and verification tables are empty; forecast gap report | Implement vintage-aware provider facts or a qualified direct model | Silver/OLAP actual facts, model approval |
| R3 | Azure runtime unverified | Critical | Cloud architecture may fail on deployment | High | No workspace/jobs/resources deployed | Run read-only reviews, what-if, pilot deployment, parity tests | Explicit owner approval |
| R4 | Azure private networking incomplete | Critical | Secure workloads cannot connect | High | Public/private gaps documented in IaC readiness | Implement private endpoints, DNS and Databricks VNet | Networking and identity design |
| R5 | ML is based on a one-hour horizon | High | One-hour performance may not support seven-day inference | High | `train_pm25.py` and forecasting gap report | Direct multi-horizon training or recursive validation | Holdout coverage and horizon evaluation |
| R6 | Gold-to-OLAP still uses legacy aggregate path | High | Semantic lineage can be incorrect | High | Gold loader reads `hourly_measurements_v4` | Compatibility load only, then gate new loads by Silver manifest | Silver DWH milestone |
| R7 | Host memory and Windows-backed data I/O | High | Transient service/import failures | Medium | Existing runtime reports document memory pressure and OSError 12 | Preserve named Linux volumes, tune resources, soak test | Docker/WSL capacity |
| R8 | Legacy migration data unresolved | High | Historical operational data may be lost or duplicated | Medium | Legacy `airquality` database remains retained | Reconcile and certify migration dependencies | Legacy schema audit and owner approval |
| R9 | Provider forecast metadata may be lost | High | Revisions cannot be distinguished or verified | Medium | Current normalization does not preserve issue/vintage metadata | Extend contracts and add provider-forecast loading | Source payload and API documentation |
| R10 | Azure identity bridge incomplete | High | Local Airflow may fail to authenticate to Databricks | Medium | DefaultAzureCredential prepared; live credential path unverified | Configure workload identity/federated credential | Entra/Databricks setup |

## Implementation roadmap

### P0 — data correctness and architectural violations

- Complete the Silver dimensional DWH: dimensions, facts, lineage, schemas and batch manifests.
- Implement atomic, validated Silver batch publication.
- Gate Gold creation on committed Silver batches.
- Separate provider forecasts from ML predictions and generic model estimates.
- Preserve provider forecast issue/vintage metadata.

### P1 — integrity, lineage and publication reliability

- Load only committed Silver manifests into OLAP.
- Add referential-integrity, duplicate-business-key, UTC-hour, unit, and checksum gates.
- Retain a compatibility Gold loader until Silver/Gold/OLAP reconciliation passes.
- Certify legacy `airquality` migration dependencies before any archive removal.

### P2 — ML and analytics completeness

- Qualify one-hour PM2.5 candidate and decide direct or recursive seven-day modeling.
- Implement approved-model selection and production inference.
- Implement period and hourly forecast completeness, revisions and verification.
- Separate AQI standards and AQI subindices throughout the model.

### P3 — performance, security and operational maturity

- Verify Event Hubs and Databricks live jobs.
- Implement Azure private networking, Key Vault, identity, RBAC, monitoring and diagnostics.
- Configure cost budgets and automatic/manual spending controls.
- Complete DR, replay, checkpoint and source-freshness soak tests.

### P4 — documentation and deployment readiness

- Convert the current preparation IaC into an owner-approved deployment package.
- Automate deployment with separate approval and what-if evidence.
- Document complete runbooks and update acceptance evidence.
- Maintain a current readiness assessment after every cutover.

## Readiness assessment

| Area | Status |
|---|---|
| Local development | PASS |
| Data ingestion readiness | PARTIAL — local transport verified; Azure/Historical edge cases remain |
| Data quality readiness | PARTIAL |
| Silver DWH readiness | FAIL |
| Gold analytics readiness | PARTIAL |
| ML readiness | PARTIAL |
| OLTP readiness | PASS locally |
| OLAP readiness | PASS locally |
| Airflow readiness | PARTIAL |
| Security readiness | PARTIAL |
| Azure deployment readiness | NOT READY |

## Final readiness

**Do not give the platform an overall production-ready status.** Local data separation and local orchestration are implemented and the deterministic suite passes, but the Silver DWH, forecast workflow, Azure runtime, private networking, and Azure identity deployment gates remain open.

## Change in this audit

- Removed unused `LongType` import in `spark/dwh/openaq_observation.py`.
- Added this architecture audit report.
- No data, Docker volume, database, Kafka offset, checkpoint, Azure resource, Git branch, commit, or remote was modified.


## 2026-12-08 late Gate 0A evidence addendum

- Produced a bounded OpenAQ historical Silver sample (168 PM2.5 hourly rows from one location/sensor) and verified provider/owner/license/timezone/monitor provenance through the canonical projection.
- Fixed a canonical-reader mapping defect that had silently dropped nested OpenAQ provider/owner/license metadata and location timezone/monitor flags.
- Verified mixed physical schema union between historical-loader Parquet and the current Spark foreachBatch writer output: 2 schema variants, 3 files, 170 rows, unique IDs, canonical projection PASS. The Spark probe was isolated and did not start the long-lived stream or touch its checkpoint.
- Reviewed current OpenAQ terms and the official CAPMAS 2017 ArcGIS layer metadata. One OpenAQ location's CC BY 4.0 license metadata is verified; CAPMAS redistribution terms and other location-specific source rights remain unresolved.
- Latest non-Spark unit suite: 360 passed, 9 skipped, 25 deselected. Ruff, compileall, pre-schema artifact validation, Docker Compose config and git diff checks pass.
- Overall platform production readiness remains NOT APPROVED. Gate 0A remains open for owner approvals, source rights and checkpointed-stream rollout evidence. Gate 0B remains out of scope for the LinkedIn-only objective.
- No active production stream/checkpoint, database, Azure resource, Gold dataset or Git history was changed; no files were deleted.


## Later addendum — isolated Structured Streaming Silver probe (2026-12-08)

- Added a safe runtime override for Silver trigger cadence: SILVER_TRIGGER_INTERVAL defaults to the existing production value of 10 minutes; isolated probes can use a short trigger without editing source. Production default is unchanged.
- Added scripts/probe_silver_stream_isolated.py. It enforces dedicated staging/probe roots, uses an isolated checkpoint, suppresses Kafka notifications, and never targets the active Silver or checkpoint paths.
- Ran the actual create_stream Structured Streaming query on Spark 3.5.7 against five staged Bronze Parquet files. The source measurements and source envelopes were real OpenAQ normalized records; the temporary Bronze Kafka partition/offset/timestamp envelope was synthetic. Probe settings used a 2-second trigger and 0-second watermark solely to flush the bounded test window; production defaults remain unchanged.
- Result: **5 input rows, 5 persisted Silver rows, 5 Parquet files, 10 microbatches, 0 invalid/quarantined rows**. The query used a new isolated checkpoint at /opt/project-data/checkpoints_probe_stream_final_20261208 and was stopped gracefully.
- Combined the five Structured Streaming outputs with the 168-row historical Silver batch in a fresh staging union. Compatibility audit: **2 physical schema variants, 6 files, 173 rows**, all record IDs non-null/unique, unified timestamp[ns], optional historical fields handled, SOURCE_SCHEMA_COMPATIBILITY=PASS. Canonical projection passed for all 173 rows and retained provider/owner/license/attribution/timezone/monitor metadata.
- This now exercises the actual Spark Silver readStream file source, watermark/deduplication operator, foreachBatch callback and isolated checkpoint. It does not exercise real Kafka offsets into Bronze, the production 48-hour watermark behavior, production notification publishing, or migration/reuse of the active checkpoint. The long-lived Silver service remains stopped.
- Updated docs/reports/OPENAQ_SILVER_SCHEMA_UNION_PROBE_2026-12-08.md and the pre-schema validator wording. D15 physical compatibility is now PASS across historical and isolated Structured Streaming output; production Kafka/checkpoint cutover remains untested and schema freeze remains NO-GO.


## Gate 0A follow-up — source-governorate conflict false-negative fixed (2026-12-08)

- Found a real defect in spark/dwh/openaq_observation.py: the Spark label normalizer used regex [A-Za-z0-9]+, replacing alphanumeric names with underscores instead of replacing separators. Alphabetic labels such as Cairo and Alexandria therefore collapsed to the same token and genuine source-vs-polygon conflicts could be missed.
- Fixed normalization to replace non-alphanumeric separators, trim boundary underscores, and apply one shared canonical alias map for Sharkia/Sharqia and North/South Sinia/Sinai. Null and whitespace-only source labels are treated as missing, not as conflicts.
- Added an eight-case Spark regression probe: Cairo vs Alexandria flags conflict; exact matches, punctuation/spacing variants, approved aliases, null and blank labels behave as expected. Containerized Spark 3.5.7 probe: SOURCE_LABEL_CONFLICT_PROBE=PASS.
- Rebuilt isolated DWH prototype run_20261208_03 from 1,476 Bronze rows: 1,285 accepted, 191 quarantined, 636 hourly fact rows. The corrected logic flags exactly one source-label conflict fact row and one monitoring-location dimension row. The real mismatch is OpenAQ location 352828: original source label Cairo, CAPMAS_ADMIN1_2017 point-in-polygon governorate Alexandria. Original source label is retained; the conformed governorate is Alexandria; conflict flag=true.
- Extended scripts/validate_dwh_prototype.py with three checks for conflict flag/normalized-label consistency, non-null flags, and both labels present. Prototype reconciliation now passes **35/35 checks**; conflict flag mismatches=0 and conflict rows missing labels=0.
- The Windows-host PySpark worker cannot reliably start in this environment; the Spark regression test is marked to run in the containerized Spark runtime on Windows. The container probe and full prototype reconciliation are the passing runtime evidence.
- This closes the technical false-negative in the prototype conflict detector. Owner approval of the conflict policy and CAPMAS boundary rights remain open; the 168-row recent historical Silver batch has null source labels and does not contain a conflict case.
