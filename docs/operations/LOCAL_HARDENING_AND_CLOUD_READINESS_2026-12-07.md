# Local Environment Hardening & Cloud Readiness Gate

Date: 2026-12-07
Status: **LOCAL HARDENING IMPROVED — AZURE READINESS NOT APPROVED**

This report records the follow-up work after the local Python and DevTools audit. It distinguishes completed local fixes from cloud and data-contract gates that remain open.

## Completed changes

1. Open-Meteo Air Quality and Weather clients now request `timezone=UTC`. The normalizer interprets naive timestamps as UTC only under that explicit request contract, converts offset-aware timestamps to UTC, emits canonical `Z` timestamps, and rejects malformed timestamps. `Africa/Cairo` remains a reporting/display timezone.
2. Added unit tests for UTC request parameters, naive UTC timestamps, offset conversion, and malformed timestamps.
3. Hardened `infra/docker/ingestion.Dockerfile`: Python 3.12, pinned dependency installation, build-time `pip check`, non-root UID/GID 10001, and a writable application log directory. The image was built and smoke-tested. Verified versions: pandas 2.2.3, pydantic 2.14.3, pyarrow 26.0.1; imports and logging succeeded; `pip check` passed.
4. Built the Python 3.12 DevTools image. It runs as UID 10001 with a read-only source mount, temporary log/cache directories, and the required Compose files mounted read-only. Its dependency check passed.
5. Expanded Ruff's repository policy to `E4,E7,E9,F`. All findings were resolved or explicitly marked where import order is intentionally changed for Spark module path setup. Repository-wide `ruff check .` passes.
6. Aligned `.env.example` with current Compose/Airflow settings, including the dedicated Airflow metadata password, API secret, Open-Meteo domain, polling settings, and the current Databricks job-ID variable names. Removed the obsolete sample `AIRFLOW_DB_PASSWORD` entry.
7. Removed Airflow role/database creation from the OLTP first-boot script. New OLTP bootstrap creates only `egypt_air_operations`; Airflow metadata belongs to the independent `airflow-meta-postgres` service, volume, credentials and private network. A regression test now enforces this boundary.
8. Corrected the approved architecture and OLTP documentation for the LocalExecutor / Databricks Jobs API design, UTC event-time handling, and separate Airflow metadata database.
9. Ran Gitleaks against Git history: 54 commits / approximately 25.67 MB scanned. Four findings were exact false positives for a Kafka *message key* field in deleted Wokwi lineage documentation, not authentication credentials. Their four exact fingerprints are allowlisted in `.gitleaksignore`; the repeat history scan reported **no leaks**.

## Validation results

- DevTools Python 3.12 suite: **210 passed, 1 skipped, 3 subtests passed**. The skipped test requires PySpark, which is not installed in the DevTools image.
- Host Windows suite previously deselected six Spark tests because Spark worker execution is not reliable in that host environment.
- DevTools `pip check`: PASS.
- DevTools and host `ruff check .`: PASS.
- Ingestion image runtime: Python 3.12.16, UID 10001, exact pinned versions, writable log directory, imports PASS, `pip check` PASS.
- Main, local and DevTools Compose configuration validation: PASS.
- Ingestion/Airflow module imports: PASS.
- `bash -n postgres/init/01-create-databases.sh`: PASS.
- `git diff --check`: PASS.

## Important preserved legacy state

A read-only query confirmed that the existing OLTP PostgreSQL server still contains a legacy `airflow` database and `airflow` role, alongside `egypt_air_operations`. The live Airflow service uses the separate `airflow_meta` database on `airflow-meta-postgres`. Runtime inspection also confirmed that the scheduler has no `PGDATABASE`, `OLAP_PGDATABASE`, `AIRFLOW_DB_PASSWORD`, or `AZURE_CLIENT_SECRET` environment variable and is not attached to either business-database network; OLTP and OLAP each remain on their own private network. The old OLTP database/role were **not dropped, modified, or migrated**; they are retained pending a separately reviewed cleanup decision. New OLTP volumes will no longer create them.

## Remaining blockers — do not call the platform 100% cloud-ready

1. **Spark validation:** the Spark-marked test remains skipped in DevTools because PySpark is absent. The six host Spark tests were not executed. A Linux Spark-capable test runtime is still required.
2. **Ingestion integration:** no live source-to-Kafka-to-Bronze end-to-end ingestion was triggered. Unit tests and image smoke tests do not prove full pipeline behavior.
3. **Azure identity bridge:** Airflow's Databricks client uses `DefaultAzureCredential`, but the Airflow image does not contain Azure CLI and no approved local developer credential bridge has been implemented or verified. No client secret is passed through the current Compose configuration. Resolve this with the approved Entra ID/workload-identity approach before enabling Databricks DAGs.
4. **Gate 0 remains NOT PASSED:** source rights/attribution, UM003 physical meaning and unit, source-scoped identities, provider/model vintage metadata, timezone fallback/DST evidence, deterministic batch-ID test vectors, partition sizing, identity/RBAC/networking, source registry reconciliation, and canonical OpenAQ projection remain open.
5. **Silver DWH and Gold contracts:** canonical dimensional Silver DWH publication and the new Gold ML/analytics product contracts are not implemented/frozen. Existing streaming Silver and legacy Gold remain in place; do not relabel or replace them.
6. **Azure deployment:** Databricks, Event Hubs, private endpoints, identities/RBAC, Container Apps, MLflow registry and CI/CD deployment workflows are not fully deployed/verified. No Azure deployment or resource write was performed.
7. **Security scope:** the Gitleaks run covered Git history. A separate full filesystem scan of ignored local environment files and generated runtime directories was not claimed.

## Safety and change boundary

- No backup was created or run.
- No database, data-lake, checkpoint, Docker volume or legacy data was deleted.
- No service was restarted as part of this hardening pass.
- No ingestion, ML training, Databricks job or backup workflow was triggered.
- No Azure resources were created or modified.
- No Git commit, push, reset, checkout or cleanup was performed.
- Existing user modifications and untracked files were preserved.

## Readiness decision

**Local Python and DevTools hardening: materially improved and validated.**  
**Complete local E2E and Spark validation: still incomplete.**  
**Gate 0: NOT PASSED.**  
**Azure production/deployment readiness: NO-GO.**

Proceed to cloud only after the remaining identity, Spark, integration, data-contract, networking/security, and cost gates are closed and separately approved.


## Follow-up: Entra ID boundary and regression verification (2026-12-07)

- Removed the `AZURE_CLIENT_SECRET` placeholder from `.env.example`; the template now explicitly prohibits client-secret, PAT, SAS, and account-key configuration for local Airflow.
- Reconciled `DATABRICKS_ORCHESTRATION.md` and the approved target architecture: local Airflow has no approved credential source configured, and the image has no Azure CLI. A short-lived OIDC workload-identity federation bridge must be designed and reviewed before cloud DAGs can be enabled. `DefaultAzureCredential` alone does not prove that credentials are available.
- Re-ran the non-Spark Python suite: **210 passed, 6 deselected**, with 4 warnings and 3 subtests passed.
- Repository Ruff: **PASS**. Main, local, and DevTools Compose configurations: **PASS**. `git diff --check`: **PASS** (line-ending warnings only).
- Confirmed the active Spark worker's system Python is 3.8.10 and has neither PySpark nor pytest importable. Spark tests therefore remain unexecuted; no package installation or image rebuild was attempted in the running worker.
- No Azure authentication request, Databricks job, ingestion E2E, deployment, backup, volume deletion, service restart, or Git operation was performed.

### Current decision
Local non-Spark regression checks are green. Local Airflow-to-Azure identity remains **NOT READY**; Spark integration remains **NOT VERIFIED**; Gate 0 remains **NOT PASSED**. Do not enable cloud DAGs or claim Azure deployment readiness.


## Follow-up: Spark test isolation and timezone evidence (2026-12-07)

### Spark test runner preparation
- Confirmed the existing `apache/spark:3.5.7` runtime uses Python 3.8.10 and Java 11. The Spark distribution contains its own `pyspark.zip` and Py4J archive, but the worker container does not expose `pyspark` as an installed Python package and does not include pytest.
- Parsed all 9 Python files under `spark/` and the Spark test folders using Python 3.8 grammar: **0 syntax incompatibilities**.
- Added `infra/docker/spark-test.Dockerfile` and `docker-compose.spark-test.yml` to provide an isolated, non-root, read-only, network-disabled Spark test runner with pytest 8.3.5. Compose config validation and compileall passed.
- Did not build or run the image: host available physical memory was only **1,336 MB** while the current Docker stack and other projects were active. Building/installing dependencies under this pressure risks destabilizing the running platform. Spark tests remain **NOT EXECUTED**; run the isolated profile only after memory headroom is available.

### D7 timezone/source semantics review
- Both Open-Meteo clients explicitly request `timezone=UTC`.
- `normalize_meteo_records` treats timezone-naive hourly values as UTC and converts offset-aware values to UTC.
- Current client/normalizer path does not validate the response's `timezone` and `utc_offset_seconds` metadata before accepting naive timestamps. Add this validation with source-specific fixtures before marking D7 closed.
- OpenAQ normalization uses the API's `datetime.utc` as the event timestamp and retains `datetime.local` as metadata. No fallback from missing UTC to local time is implemented; that is safer than silently guessing, but the authoritative fallback/quarantine behavior and DST edge cases still need a documented decision and tests.
- D7 remains OPEN. Do not infer UTC from Egypt local wall time or apply a fixed offset; Egypt's IANA timezone rules must govern any reporting projection.

Validation: `docker compose -f docker-compose.spark-test.yml config --quiet` PASS; `python -m compileall -q spark testing/unit/spark_jobs` PASS; `git diff --check` PASS (line-ending warnings only). No image build, service restart, backup, data/volume operation, Azure action, or Git history operation was performed.


## Follow-up: D7 source-time contract enforcement (2026-12-07)

- Added `ingestion/utils/time_contract.py` to validate Open-Meteo response timezone metadata before records enter the ingestion pipeline. Only UTC/GMT with an explicit numeric zero `utc_offset_seconds` and a valid hourly time array are accepted. Missing, non-zero, boolean, or unexpected metadata fails closed.
- Both Open-Meteo clients now enforce that validator after receiving the response. They still request `timezone=UTC`; the returned response is no longer trusted solely because the request asked for UTC.
- OpenAQ normalization now requires authoritative `datetime.utc`, requires an explicit zero UTC offset, and canonicalizes the instant to `Z`. It never falls back to `datetime.local`; missing/naive/non-zero-offset values are rejected for upstream quarantine handling.
- Added regression coverage for invalid/missing Open-Meteo timezone metadata, valid GMT/UTC zero-offset responses, and missing/naive/non-UTC OpenAQ timestamps.
- Current non-Spark suite: **205 passed, 6 deselected, 4 warnings, 3 subtests passed**. Ruff on all touched Python files: PASS. `compileall` for affected ingestion packages: PASS. Spark test Compose validation: PASS. `git diff --check`: PASS (existing line-ending warnings only).
- The temporary patch script was removed after execution. No backup was created.

### Remaining D7 work
The source event-time ingestion path now fails closed for timezone contract violations. D7 is still not fully closed: add and execute reporting-time conversion tests using the IANA `Africa/Cairo` zone across the relevant DST transition dates, and validate the exact Open-Meteo timezone metadata shape against a controlled live API response before approving the contract. Do not apply a fixed UTC offset.

### Safety / execution boundary
No live ingestion, Kafka publication, Spark image build, Spark test execution, service restart, Azure authentication, Azure deployment, database write, backup, volume deletion, or Git history operation was performed. Host memory pressure still prevents a safe Spark test image build in this session.


## Follow-up: Cairo reporting timezone and DST validation (2026-12-07)

- Added `to_reporting_timezone()` in `ingestion/utils/time_contract.py`. It requires an explicit-offset instant and an IANA timezone, converts through UTC, and returns an aware reporting-zone datetime. It does not alter the canonical stored event timestamp.
- Added tests for `Africa/Cairo` winter UTC+02, summer UTC+03, and both 2026 DST transition boundaries (spring-forward and fall-back). Also tests reject naive/missing timestamps and invalid timezone names.
- Added direct OpenAQ normalizer regression tests: missing, naive, and non-zero-offset `datetime.utc` are rejected; a valid UTC timestamp is canonicalized while the local timestamp remains metadata.
- Latest complete non-Spark suite: **221 passed, 6 deselected, 4 warnings, 3 subtests passed**. Full repository Ruff: PASS. `compileall`: PASS. `git diff --check`: PASS (line-ending warnings only).
- Focused timezone/Open-Meteo tests previously passed 20 tests; final focused time-contract suite passed 16 tests.

D7 status: source UTC validation and Cairo/DST reporting conversion tests are implemented and passing. D7 remains OPEN pending a controlled live Open-Meteo response metadata verification and review of source-specific fallback/quarantine operational handling. No live ingestion was run.


## Follow-up: deterministic Silver batch identity test vectors (2026-12-07)

- Added `ingestion/utils/batch_identity.py` as a contract-only identity primitive for the future isolated Silver DWH publisher. It implements the approved six identity fields, canonical JSON (UTF-8, sorted object keys, compact separators, no NaN), canonical sorting of source batch references, SHA-256, and `b1-` plus the first 24 digest hex characters.
- The helper is intentionally not wired into the existing streaming Silver writer. Existing pipeline publication behavior remains unchanged until a separately validated DWH publisher is approved.
- Added `docs/architecture/dwh/contracts/batch_identity_test_vectors_v0.1.json` with a fixed canonical JSON string, full SHA-256 digest, and expected batch ID: `b1-8ae55d4ac48348fcaea93600`.
- Added tests for fixed-vector parity, mapping/reference order invariance, identity-field sensitivity, validation of required fields and hash/schema types. Focused tests for batch identity and time contract: **32 passed**; vector JSON parse: PASS; Ruff on changed modules/tests: PASS.
- D8 is now implementation/test-vector evidence complete for the approved canonicalization algorithm. It remains subject to owner review of the exact contract and does not authorize production batch publication or schema freeze.


## Follow-up: source registry and DWH seed reconciliation (2026-12-07)

- Added an immutable canonical registry in `ingestion/sources/__init__.py` for the three supported external sources: OpenAQ (ground observation), Open-Meteo Air Quality (model output), and Open-Meteo Weather (model output). It records source type, current status, dataset, Kafka topic, client module, and pipeline module.
- `ingestion/processors/schema.py` now derives its supported source-code set from that registry rather than maintaining a separate hard-coded list.
- Aligned Silver DWH source definitions and source-metric profiles to the same three sources. Removed the ESP32/IoT candidate source from the future DWH contract and fresh OLAP seed script to honor the approved removal of IoT/Wokwi from project scope. This edits the seed file only; no database row was deleted or changed.
- Added static regression tests proving the ingestion registry, Silver contract, and OLAP seed source codes/types match exactly, and that all active adapter modules exist. Four focused tests passed.
- Updated `scripts/verify_dwh_pre_schema_contracts.py` to expect exactly three approved external API sources.
- Latest complete non-Spark suite: **242 passed, 6 deselected, 4 warnings, 3 subtests passed**. Pre-schema contract validator: PASS (`PRE_SCHEMA_ARTIFACTS_VALID=YES`, `SCHEMA_FREEZE_GO=NO`). Repository Ruff, compileall, and `git diff --check`: PASS (line-ending warnings only).

D11 static source-code/type reconciliation is implemented. D11 remains OPEN until a read-only audit confirms the already-running local OLAP database contents match the seed contract; no SQL write was run. Existing database rows, if any, were not deleted or modified.


## Additional validation and fresh database preparation — 2026-12-07

- Live OLAP source registry audit passed read-only: exactly three active source codes/types match the canonical ingestion registry. No SQL writes.
- Open-Meteo Air Quality and Weather live UTC response metadata checks passed: both returned `utc_offset_seconds=0` and 48 hourly records for the controlled request.
- Spark 3.5.7 isolated test runner was built and executed: **6 passed**.
- Non-Spark Python suite rerun: **242 passed, 6 deselected**. Repository Ruff, compileall, database separation verifier, pre-schema validator, Compose config validation and `git diff --check` passed.
- Added `docker-compose.fresh-databases.yml` to prepare a clean-room OLTP/OLAP bootstrap on new, uniquely named volumes and isolated internal networks. Only Compose configuration was validated; the new database containers were not started and no current database/volume was modified.
- Current live OLTP/OLAP remain separated and pass 18 verifier checks. The fresh build and application cutover remain pending an approved execution window.
- Gate 0 remains open; `SCHEMA_FREEZE_GO=NO`. Source/licensing decisions, UM003, station identity, model provenance/cadence, monthly sizing, Azure identity/network, OpenAQ projection and Gold/forecast product contracts remain unresolved.


## Gate closure evidence — 2026-12-07

- Read-only partition sizing profile added and run. Active Silver baseline: OpenAQ 173 files / 20,429 rows / 2.039 MiB; Open-Meteo AQ 712 files / 7,129 rows / 4.970 MiB; Weather 760 files / 7,128 rows / 5.150 MiB. For this low-volume baseline the DWH should compact to one file per dataset/month, with dimensions unpartitioned; the 128–512 MiB target is a future scale target, not a reason to create many tiny partitions now.
- Implemented a canonical, read-time OpenAQ Silver reader at `ingestion/utils/openaq_silver_reader.py`. It unions historical and streaming schema variants, produces an explicit typed projection, preserves source labels/coordinates and optional lineage, normalizes event time to UTC, and rejects duplicate IDs. Focused tests: **3 passed**. Actual 173-file snapshot: **20,429 rows, 20,429 unique IDs**, no source rewrite.
- D2 remains safely quarantined; D7 live UTC response check, D9 current-volume sizing, D11 live source registry and D15 read-time projection have technical evidence.
- Remaining approval/evidence gates: D1/D5 boundary licensing/vintage; D3/D14 effective-dated provider metadata capture; D6/D12/D13 Open-Meteo provenance/cadence/AQI persistence; D8 owner approval; D10 Azure federation/RBAC/network; Gold/forecast contracts.
- `SCHEMA_FREEZE_GO=NO`; no production schema freeze, SQL writes, database bootstrap, Azure deployment, backup, volume deletion or Git operation.


### Final regression pass after D15 reader and D9 profile
- Full non-Spark suite: **245 passed, 6 deselected, 4 warnings, 3 subtests passed**.
- Repository-wide Ruff: PASS.
- Compileall for ingestion, ingestion tests and scripts: PASS.
- Fresh-database Compose and Spark-test Compose configuration validation: PASS.
- `git diff --check`: PASS; only existing/expected line-ending conversion warnings were emitted.
- Spark suite remains **6 passed** from the isolated Spark 3.5.7 run.

## 2026-12-07 — Source provenance capture follow-up

Implemented additional source metadata preservation in the ingestion normalizers.

**OpenAQ**
- Normalized measurement metadata now includes location timezone, monitor/mobile flags, provider, owner, license/attribution payloads, sensor name, parameter identity/display name/unit, and the sensor's last-known datetime payload.
- Nested provider/owner/license/datetime values are JSON-serialized so they remain representable in the existing string-valued metadata map.
- Read-only live check of location 352828 confirmed the detail endpoint returns provider AirNow, owner metadata, license US Public Domain with attribution, timezone Africa/Cairo, and isMonitor=true; its sensor response exposed parameter and datetimeLast metadata.
- A separate effective-dated metadata history/registry is still not implemented. D3/D14 remain open.

**Open-Meteo**
- Normalized records now preserve requested vs returned grid coordinates, elevation, request domain/forecast-days, generation time, UTC offset, timezone labels, model field if present, hourly units, returned field inventory, and observed timestamp interval.
- Both Air Quality and Weather were checked through controlled read-only live GETs. Each returned 48 hourly records with an observed 3600-second step. The Air Quality response included all configured us_aqi* metrics. Neither response exposed a model field or interpolation semantics.
- Unknown provider model/run and interpolation details remain null/explicitly unknown; no inference was added. D6/D12/D13 remain partially implemented and open.

**Validation**
- Targeted ingestion/time/client tests: 27 passed.
- Full non-Spark suite: 247 passed, 6 deselected.
- Host-Windows direct Spark run: 6 Spark tests failed due Python worker crashes (Python worker exited unexpectedly, WinError 10038). Do not treat this as a code pass. The isolated Linux/Docker Spark runner was rerun after this provenance change and passed 6 tests (3 non-blocking warnings).
- No Kafka publishing, source Parquet rewrite, DB write, backup, Azure resource operation, or Git operation was performed.

## 2026-12-07 — OpenAQ metadata history contract and snapshot builder

Added draft contract and schema:
- `docs/architecture/dwh/contracts/openaq_metadata_history_contract_v0.1.yaml`
- `docs/architecture/dwh/contracts/openaq_metadata_snapshot_v0.1.schema.json`

Added an isolated deterministic snapshot builder and unit tests:
- `ingestion/utils/source_metadata_snapshot.py`
- `testing/unit/ingestion/test_source_metadata_snapshot.py`

The builder produces source-scoped location and location-scoped sensor metadata snapshots. Snapshot IDs are deterministic SHA-256 content identities. Observation time is separate from content identity. Source effective-from/effective-to remain null unless the provider exposes authoritative validity times; observation time is never misrepresented as effective time.

The builder is deliberately not wired to the existing OpenAQ measurement Kafka topic. A separate metadata destination, retention policy and publisher require approval and implementation. No production data write was performed.

Validation: 11 snapshot-focused tests passed; combined snapshot/provenance tests 12 passed; full non-Spark suite 257 passed with 6 Spark tests deselected; repository-wide Ruff passed; isolated Docker Spark suite rerun 6 passed (3 non-blocking pytest/cache warnings); YAML and JSON Schema parsing passed; git diff --check passed (line-ending conversion warnings only).

### Live OpenAQ snapshot-builder smoke check (read-only, 2026-12-07)
- Fetched location details and sensors for location 352828 using the existing authenticated client; one sensor was returned.
- Built two in-memory metadata snapshots (one location, one location-scoped sensor) using the new builder. No Kafka publication or persistence occurred.
- The first /locations?iso=EG page returned four records in this response. The record for location 352828 included provider, owner, licenses, timezone, isMonitor and isMobile fields in the list response itself. This confirms those fields are available on the current list payload for this sampled location; it is not a statistical completeness guarantee for every location/page.
- The separate /locations/352828 details response and /locations/352828/sensors response were also consumed successfully by the builder.

### Docker layout update (2026-12-09)
The former standalone docker-compose.fresh-databases.yml has been retired into archive/compose_legacy/. The clean-room OLTP instance is now an opt-in profile in the canonical docker-compose.yml, so all EAQI service containers share the egypt-air-quality Compose project. Existing named volumes and private network were preserved.
