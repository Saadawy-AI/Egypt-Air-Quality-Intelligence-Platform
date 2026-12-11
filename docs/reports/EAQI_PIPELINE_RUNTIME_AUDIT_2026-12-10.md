# EAQI Pipeline Runtime Audit — 2026-12-10

## Execution summary

This pass continued the OpenAQ V2 work and executed a fresh, isolated Spark DWH prototype against the active local Bronze snapshot. Production ingestion, Silver checkpoints, Gold outputs, and Databricks schedules were not reset or modified.

## 1. Automated validation

- Targeted Spark, ingestion, OpenAQ lineage, and forecast-vintage tests: **54 passed**.
- Docker Compose configuration validation: passed.
- Airflow DAG import errors: none reported.
- Git whitespace validation (`git diff --check`): passed.
- Streamlit health endpoints on ports 18501 and 18502: both returned `ok`.

## 2. Live Databricks orchestration

The latest scheduled `eaqi_databricks_data_pipeline` run was `scheduled__2026-12-09T22:25:00+00:00`, with overall state SUCCESS.

All five tasks succeeded:
1. `publish_fresh_sources_to_eventhubs`
2. `run_bronze_available_now`
3. `run_silver_available_now`
4. `publish_aqi_gold`
5. `export_aqi_snapshot`

The preceding 21:25 UTC run completed ingestion, Bronze, Silver, and AQI Gold successfully but failed at the final export task. The subsequent 22:25 UTC run completed all five tasks successfully.

### Published AQI snapshot verification

- Path: `/opt/eaqi-analytics/aqi_snapshot.json`
- File size: 2,197,607 bytes
- `validation_status`: passed
- Current governorates: 27, all unique
- Hourly series rows: 1,323
- Latest source retrieval: 2026-12-10 00:27:00 +02:00
- Retrieval age at export: 8.63 minutes
- Freshness checked at: 2026-12-10 00:35:35 +02:00

The dashboard health endpoints are responding. The local ingestion DAG remains paused; it was not unpaused because the active Databricks pipeline already performs source publishing and Bronze/Silver/Gold orchestration, and enabling a second ingestion route could duplicate source traffic.

## 3. Local Bronze streaming state

Spark Structured Streaming application `EgyptAirQuality-Bronze-Ingestion` was observed active on Spark 3.5.7.

Latest checkpoint offset/commit batch IDs:
- air_quality: 94
- openaq_measurements: 203
- weather: 637

The local Bronze volume contains:
- air_quality: 95 Parquet files
- openaq_measurements: 243 Parquet files
- weather: 777 Parquet files

No ERROR, Exception, or Traceback lines were found in the recent Spark Bronze logs. The observed AdminClientConfig warnings relate to consumer options not used by the AdminClient; they were not accompanied by a streaming failure.

The local Silver service/profile was not started. Existing Silver checkpoint state was preserved. The latest Databricks orchestration already completed its Silver AvailableNow job successfully.

## 4. Fresh isolated Spark DWH prototype

Executed `spark/dwh/openaq_observation.py` through the Spark Standalone cluster with one executor core and 512 MiB executor memory. The CAPMAS GeoJSON was decompressed to a temporary path; the original compressed reference file was not changed.

Output:
`/opt/project-data/silver/dwh_prototype/run_20261210_01`

Input and quality results:
- Bronze OpenAQ rows read: 1,574
- Accepted source rows: 1,369
- Quarantined source rows: 205
- Quarantine reason: all 205 were `unmapped_metric_quarantined`
- Hourly fact rows: 680
- Incomplete location metadata: 0
- Fact rows with source-label conflict: 1
- Locations with coordinate variants: 0

Physical output verification:
- 4 partitioned fact Parquet files were committed across event-year/month partitions.
- 10 Parquet dataset success markers were present.
- Dimension, fact, quarantine, lineage, and quality-report outputs were created.

Publication remains `LOCAL_PROTOTYPE_ONLY`; no production manifest or Gold publication was created. Gate 0 and the documented DWH contract blockers remain open. The 205 unmapped metric rows remain quarantined; no forced mapping was applied.

## 5. Operational decisions and safeguards

- Did not unpause `eaqi_local_ingestion`; Databricks source publishing is already active.
- Did not start the local Silver profile against pre-existing checkpoints.
- Did not reset or delete Kafka offsets, Spark checkpoints, Docker volumes, source Bronze data, or Gold outputs.
- Did not change Airflow DAG definitions or schedules.
- Did not train/register an ML model.
- Did not commit, push, reset, clean, or checkout Git state.
- Pre-existing tracked modification to `ingestion/common/open_meteo_pipeline.py` and pre-existing untracked research files were preserved.

## 6. Remaining engineering work

1. Inspect and resolve the intermittent AQI snapshot export failure from the earlier 21:25 UTC run; the later run succeeded, but the failure cause has not yet been retrieved from its task log.
2. Perform a read-only comparison between current Bronze offsets, Silver checkpoints, and ADLS/Databricks manifests to prove end-to-end recovery and idempotency.
3. Complete CAMS EAC4 source checksum/manifest verification.
4. Close DWH Gate 0 blockers: boundary vintage/license approval, source-label conflict policy, UM003 semantics, effective-dated metadata, provider/model/grid provenance, timezone fallback, deterministic batch identity, and Azure identity/network review.
5. Only after those gates are approved, design the next supervised ML dataset and training run.

## Final status

The latest production Databricks data pipeline run is green and the AQI dashboard snapshot is valid and fresh. A new local Spark DWH prototype also completed successfully in an isolated output path. Production DWH publication and ML training remain intentionally blocked by documented data-contract and provenance gates.
