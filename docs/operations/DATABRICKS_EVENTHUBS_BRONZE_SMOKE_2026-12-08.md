# Databricks + Event Hubs Bronze Validation — 2026-12-08

## Confirmed resources and identities

- Azure Databricks workspace: `eaqi-databricks-workspace`.
- ADLS Gen2 account: `egypthairqualitylake`.
- Unity Catalog external locations: `eaqi_bronze_location` and `eaqi_checkpoints_location`, pointing to the dedicated Bronze and Checkpoints filesystems.
- Both external locations are owned by the workspace user who owns the Bronze jobs.
- Event Hubs namespace: `eaqi-eventhubs-uaenorth-01` (Standard, 1 TU, Kafka enabled, TLS 1.2).
- Event Hubs: `openaq-measurements`, `air-quality`, and `weather` (4 partitions each, 24-hour retention).
- Unity Catalog service credential: `eaqi-eventhubs`, backed by `eaqi-databricks-access-connector`.
- Access Connector identity has `Azure Event Hubs Data Receiver` on the namespace.
- Airflow sender SAS policy: `eaqi-airflow-send` with Send-only rights. Its connection string is stored in the Airflow metadata database using Airflow Connection encryption; it was not printed or committed.

## Source ingestion to Event Hubs — PASS

Executed the Airflow task `publish_fresh_sources_to_eventhubs` in isolation (the downstream Databricks job was not triggered by this task test).

- OpenAQ fetched 7 valid records; 0 rejected; 7/7 published.
- Open-Meteo fetched 2,592 valid records; 0 rejected; 2,592/2,592 published.
- Total: **2,599 valid records, 2,599 delivered, 0 failed**.
- Producer acknowledgements included all three Event Hubs topics.

The first producer attempt surfaced `UnsupportedForMessageFormatError`. The Event Hubs producer path was adjusted to disable idempotence and compression, while the local Kafka path retains its existing behavior. The subsequent ingestion run completed with 100% successful sends. Event Hubs Kafka does not support Kafka transactions/EOS; the current producer uses no compression for compatibility.

## Databricks consumption from Event Hubs — PASS

Databricks SQL `read_kafka` statements using `serviceCredential => 'eaqi-eventhubs'` successfully read real messages from all three Event Hubs:

| Event Hub | Read result | Example Kafka position |
|---|---|---|
| `openaq-measurements` | SUCCEEDED | partition 0, offset 0 |
| `air-quality` | SUCCEEDED | partition 0, offset 0 |
| `weather` | SUCCEEDED | partition 0, offset 0 |

The `air-quality` sample contained a real Open-Meteo Cairo payload with schema version, source metadata, timestamp, measurements, and provenance fields.

## Bronze ingestion to ADLS Gen2 — PASS (Serverless AvailableNow smoke)

The initial `Standard_DS3_v2` driver + worker shape exceeded the subscription's UAE North DSv2 family quota (4 vCPUs) and was canceled before allocation. Smaller D2ds_v6 driver/worker and single-node attempts, followed by a single-node `Standard_DS3_v2` attempt (4 vCPUs total), remained in `PENDING` with state message `Finding instances for new nodes, acquiring more instances if necessary`. All pending Classic runs were canceled before VM allocation. The Classic job manifest is currently configured for a single-node Dedicated `Standard_DS3_v2` cluster on DBR 16.4, but Classic continuous execution is not yet validated. The successful Serverless AvailableNow smoke below is the actual Bronze proof.

### Classic capacity retry — 2026-12-08 17:10–17:14 (BLOCKED)

- Rechecked UAE North quota: **0/4 regional vCPUs in use**, with 4 total regional vCPUs available; the relevant VM-family quotas were also unused.
- Confirmed Azure lists `Standard_F4s_v2` as a regional VM size and Databricks accepts it as a supported node type. A single-node Classic run nevertheless remained `PENDING` with `Finding instances for new nodes, acquiring more instances if necessary`.
- Tested `Standard_D2ads_v6` (also accepted by Databricks) with the same result: `PENDING` while acquiring instances.
- A trial of `Standard_D2s_v3` was rejected by Databricks as an unsupported node type; it was not launched.
- Both pending trials were canceled before allocation. The job configuration was restored to the known-supported `Standard_DS3_v2` baseline and reset in the workspace.
- Final verification: no active Classic cluster was returned; the SQL Warehouse remains `STOPPED`.

Conclusion: this is an Azure/Databricks regional capacity issue, not exhausted subscription vCPU quota. Per the project decision on 2026-12-08, Classic Compute is no longer part of the Bronze execution plan. No further Classic node-size or region retries will be made.

### Replacement execution model — Serverless incremental Structured Streaming (PASS)

The production path now uses Databricks Serverless Jobs with `trigger(availableNow=True)`. Each bounded Spark Structured Streaming run reads only offsets not yet committed in its existing checkpoint, writes Parquet to the same Bronze paths, then terminates. A Databricks schedule is configured for every 5 minutes (`Africa/Cairo`) but deliberately remains **PAUSED** until recurring serverless spend is approved. This is incremental streaming with up to roughly 5 minutes of scheduling latency, not an always-on `processingTime` query.

- Job: `eaqi-bronze-serverless-incremental`.
- Job ID: `958782656785206`.
- Workspace notebook: `/Shared/eaqi/notebooks/bronze_available_now`.
- Trigger: `AvailableNow`; no Classic cluster or SQL Warehouse is used.
- Checkpoint root: the existing Serverless checkpoint root `abfss://checkpoints@egypthairqualitylake.dfs.core.windows.net/eaqi`.
- Successful incremental runs: `989236803482059`, `910343012277562`, and `769540030997722` (all `TERMINATED / SUCCESS`).
- A separate successful validation run: `1003523737550632` (offset-integrity validation job).

All restart/incremental runs used Serverless Spark 4.2.0, the same runtime family that created the checkpoints. Therefore the Classic DBR 16.4 / Spark 3.5.2 cross-runtime checkpoint migration is no longer required for the chosen execution path. The checkpoints were reused in place; no checkpoint directory was deleted or reset.

### Fresh-message and duplicate-position validation — PASS

A fresh Open-Meteo source extraction was executed through the Airflow task test. It fetched 2,592 valid Open-Meteo records (1,296 air-quality + 1,296 weather). All published offsets were consumed by successive Serverless AvailableNow runs using the same checkpoints. OpenAQ was skipped because `OPENAQ_API_KEY` is not configured in the Airflow container; the task ultimately entered `UP_FOR_RETRY` due to that missing key, so this is an outstanding ingestion configuration issue, not a Bronze streaming failure.

The Serverless validation notebook read all Bronze Parquet files and grouped by `(topic, partition, offset)`:

| Bronze dataset | Rows after incremental runs | Duplicate Kafka positions |
|---|---:|---:|
| `air_quality` | 2,592 | 0 |
| `openaq_measurements` | 7 | 0 |
| `weather` | 2,592 | 0 |
| **Total** | **5,191** | **0** |

This confirms that the original 2,599 rows remained present, the new Open-Meteo messages were appended, and no duplicate Kafka positions were found after repeated job restarts. This is an offset-level duplicate check; it does not yet provide business-key deduplication for semantically repeated source measurements.

To complete an actual Structured Streaming validation without waiting for Classic VM capacity, a separate Databricks Serverless job was created and run using `trigger(availableNow=True)`. This is a finite catch-up smoke test, not the long-running production trigger.

- Serverless job: `eaqi-bronze-available-now-smoke`.
- Job ID: `697019739941002`.
- Run ID: `184902910860746`.
- Task run ID: `7515319826203`.
- Result: **TERMINATED / SUCCESS**.
- Runtime: approximately 33 seconds.
- Read Kafka from all three Event Hubs using the Unity Catalog service credential.
- Wrote Parquet files directly to the ADLS Gen2 Bronze filesystem.
- Wrote Structured Streaming checkpoints to the separate Checkpoints filesystem.

### Verified Bronze row counts

Queried the actual Parquet paths from Databricks SQL after the job completed:

| Bronze dataset | Records verified |
|---|---:|
| `air_quality` | 1,296 |
| `openaq_measurements` | 7 |
| `weather` | 1,296 |
| **Total** | **2,599** |

The Checkpoints root was listed after the run and contained all three dataset checkpoint directories: `air_quality/`, `openaq_measurements/`, and `weather/`. The `air_quality` checkpoint directory contained `metadata`, `commits/`, `offsets/`, and `sources/` entries.

## Code and deployment changes

- `ingestion/config/kafka_security.py` no longer passes the unsupported `socket_keepalive_enabled` producer option.
- Event Hubs producer mode disables idempotence and compression to avoid the observed broker message-format failure; local Kafka mode remains unchanged.
- `spark/bronze/ingestion.py` now delegates Azure ADLS authentication to Unity Catalog external locations instead of directly configuring Hadoop MSI token provider properties.
- `infra/databricks/jobs/bronze_stream.json` remains a dormant legacy Classic configuration and is not used by the approved Bronze execution path.
- Added `infra/databricks/jobs/bronze_serverless_incremental.json` with the Serverless AvailableNow task and a 5-minute schedule initially paused.
- Added `spark/bronze/available_now_smoke.py` as the recurring incremental ingestion implementation; each run reuses the validated Serverless checkpoint paths.
- Added `spark/bronze/validate_bronze_offsets.py` to count Bronze rows and detect duplicate `(topic, partition, offset)` positions.
- Uploaded the Bronze Spark code and helpers as Workspace FILE objects under `/Shared/eaqi/spark/`; the AvailableNow and validator notebooks are deployed under `/Shared/eaqi/notebooks/`.
- The Airflow → Databricks helper still supports both long-running jobs (`start_databricks_job`) and finite jobs (`run_databricks_job`). The new Serverless job is finite per run and must use the latter if triggered from Airflow.
- Focused orchestration tests from the earlier change: **14 passed**. Airflow reported no DAG import errors after that change.

## Regression tests

`python -m pytest testing/unit/spark testing/unit/ingestion -q`

Result: **287 passed, 9 skipped**. The skipped tests require an isolated PostgreSQL test DSN and are unrelated to this Event Hubs/Bronze path.

## Remaining production gates

1. Approve recurring Serverless usage before unpausing the 5-minute Databricks schedule. Until then, the new job remains manually triggerable and the schedule stays PAUSED to prevent unapproved recurring spend.
2. Configure `OPENAQ_API_KEY` in the Airflow runtime (or explicitly disable OpenAQ as a required source) so source ingestion does not finish in `UP_FOR_RETRY` after successfully publishing Open-Meteo data.
3. Add producer replay/idempotency protection and a reliable recurring source-ingestion schedule. Event Hubs Kafka does not provide transactional exactly-once delivery for the current producer.
4. Validate Silver data contracts, schema evolution, quarantine, and idempotent merge semantics separately. Silver and Gold are not approved for production yet.

## Cost and safety

The Event Hubs Standard namespace (1 TU) is billable. The Serverless smoke job completed and terminated. The Serverless SQL Warehouse used for verification was explicitly stopped. Classic job runs that remained pending were canceled before VM allocation. No Azure storage objects were deleted or synchronized destructively.
