# OpenAQ Silver Historical / Spark Writer Schema Union Probe — 2026-12-08

## Objective

Verify the real Parquet schema emitted by the current Spark Silver batch writer against the historical OpenAQ Silver loader output, without starting the long-lived Silver streaming service or touching its existing checkpoint.

## Inputs

### Historical Silver batch

- Source: authenticated OpenAQ v3 hourly history, bounded recent seven-day PM2.5 window.
- Location/sensor: 6528506 / 17538372.
- Rows: 168.
- Output: /opt/project-data/silver/openaq_measurements/batch_id=gate0a_openaq_recent_7d_20261208_01.
- Physical event_time type: timestamp[us].
- Source metadata: AirGradient provider, Walkthru Earth owner, CC BY 4.0, attribution Walkthru Earth.

### Isolated Spark writer probe

- A separate bounded eight-day API export returned 192 PM2.5 rows. Two unique records before the seven-day historical window were selected (2026-11-30 10:00 UTC and 11:00 UTC).
- Those two real normalized source records were wrapped in a temporary Bronze Parquet envelope with synthetic Kafka partition/offset/timestamps. The original source envelope, source batch reference, response hash, location/sensor metadata and measurements were retained.
- Executed Spark 3.5.7 in local mode and invoked the current production-code functions parse_bronze_records and write_batch from spark/silver/ingestion.py.
- Spark writer result: 2 valid rows, 0 invalid, 0 quarantined. The batch notification function was suppressed; no Kafka message was published.
- Output was written only under /opt/project-data/silver_probe_20261208. No production Silver path was written by the probe.

## Mixed-schema verification

The historical Parquet file and two Spark writer Parquet files were copied into an isolated staging-only union fixture:

/opt/project-data/staging/schema_union_probe_20261208

The compatibility validator reported:
- 2 physical schema variants across 3 Parquet files.
- 170 rows read after permissive schema union.
- All record IDs non-null and unique.
- Unified event_time type: timestamp[ns].
- Optional ingestion_date and batch_id columns handled correctly.
- SOURCE_SCHEMA_COMPATIBILITY=PASS.
- No source Parquet files were rewritten.

The canonical read-time projection also passed on all 170 rows and retained:
- provider AirGradient;
- owner Walkthru Earth;
- license CC BY 4.0;
- attribution Walkthru Earth;
- Africa/Cairo timezone;
- is_monitor=false and is_mobile=false.

## Interpretation and limitations

This verifies physical compatibility between the historical loader output and Parquet emitted by the current Spark Silver foreachBatch writer code. The two probe rows are real normalized OpenAQ records, but their temporary Bronze Kafka envelope fields are synthetic and the probe ran as a bounded Spark batch writer invocation.

This does **not** verify:
- the long-lived Structured Streaming readStream query;
- stateful watermark/deduplication behavior across real Kafka offsets;
- compatibility or migration of the existing production checkpoint;
- production notification publishing or the active streaming service.

The long-lived Silver service remains stopped. Its checkpoint was not opened, migrated, reset, or modified. The isolated probe used no checkpoint.

## Safety

- No Kafka publishing.
- No active Silver/Gold writer service started.
- No existing checkpoint touched.
- No active Bronze/Silver/Gold files rewritten.
- No database or Azure resource modified.
- No files deleted.
- Existing Git working-tree changes and history preserved.

## Disposition

**D15 physical schema compatibility: PASS for historical loader + current Spark foreachBatch writer outputs (170-row mixed-schema union).**  
**Long-lived streaming/checkpoint rollout compatibility: NOT TESTED.**  
Gate 0A remains open for owner approvals and remaining source/consumer contracts; schema freeze remains NO-GO.


## Later addendum — isolated Structured Streaming Silver probe (2026-12-08)

- Added a safe runtime override for Silver trigger cadence: SILVER_TRIGGER_INTERVAL defaults to the existing production value of 10 minutes; isolated probes can use a short trigger without editing source. Production default is unchanged.
- Added scripts/probe_silver_stream_isolated.py. It enforces dedicated staging/probe roots, uses an isolated checkpoint, suppresses Kafka notifications, and never targets the active Silver or checkpoint paths.
- Ran the actual create_stream Structured Streaming query on Spark 3.5.7 against five staged Bronze Parquet files. The source measurements and source envelopes were real OpenAQ normalized records; the temporary Bronze Kafka partition/offset/timestamp envelope was synthetic. Probe settings used a 2-second trigger and 0-second watermark solely to flush the bounded test window; production defaults remain unchanged.
- Result: **5 input rows, 5 persisted Silver rows, 5 Parquet files, 10 microbatches, 0 invalid/quarantined rows**. The query used a new isolated checkpoint at /opt/project-data/checkpoints_probe_stream_final_20261208 and was stopped gracefully.
- Combined the five Structured Streaming outputs with the 168-row historical Silver batch in a fresh staging union. Compatibility audit: **2 physical schema variants, 6 files, 173 rows**, all record IDs non-null/unique, unified timestamp[ns], optional historical fields handled, SOURCE_SCHEMA_COMPATIBILITY=PASS. Canonical projection passed for all 173 rows and retained provider/owner/license/attribution/timezone/monitor metadata.
- This now exercises the actual Spark Silver readStream file source, watermark/deduplication operator, foreachBatch callback and isolated checkpoint. It does not exercise real Kafka offsets into Bronze, the production 48-hour watermark behavior, production notification publishing, or migration/reuse of the active checkpoint. The long-lived Silver service remains stopped.
- Updated docs/reports/OPENAQ_SILVER_SCHEMA_UNION_PROBE_2026-12-08.md and the pre-schema validator wording. D15 physical compatibility is now PASS across historical and isolated Structured Streaming output; production Kafka/checkpoint cutover remains untested and schema freeze remains NO-GO.
