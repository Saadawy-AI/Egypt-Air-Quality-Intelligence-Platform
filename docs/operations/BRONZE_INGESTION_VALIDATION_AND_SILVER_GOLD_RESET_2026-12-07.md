# Bronze Ingestion Validation and Silver/Gold Reset — 2026-12-07

## Scope and safety

Executed the requested source-to-Bronze smoke validation, verified an actual ADLS Gen2 Bronze upload, stopped the legacy Silver/Gold writers, and removed the old Silver/Gold data from local storage and Azure.

No backups were created. No Docker volumes were removed. No database schemas or database contents were deleted. Bronze data and all streaming checkpoints were preserved. No Git commit, push, reset, checkout, or clean was run.

## Source ingestion, normalization, and validation

Tests ran using the current repository ingestion source code.

| Source | Controlled input | Normalized/validated records | Rejected |
|---|---:|---:|---:|
| OpenAQ | Location 352828 | 1 | 0 |
| Open-Meteo Air Quality | Cairo response | 48 | 0 |
| Open-Meteo Weather | Cairo response | 48 | 0 |

The OpenAQ test exercised location lookup, sensor lookup, latest-measurement retrieval, normalization, and record validation. Open-Meteo tests exercised the current clients, UTC response validation, normalization, and record validation.

## Kafka producer, topics, and consumer

Kafka broker was healthy. The following topics were present:
- `air-quality`
- `openaq-measurements`
- `weather`
- `silver-batch-notifications`

The current-code producer successfully published one validated record per source and received broker acknowledgements:

| Topic | Partition | Offset | Source |
|---|---:|---:|---|
| `openaq-measurements` | 2 | 574 | `openaq` |
| `air-quality` | 1 | 20316 | `open_meteo_air_quality` |
| `weather` | 1 | 80796 | `open_meteo_weather` |

A separate Kafka consumer assigned the exact partitions, sought to the acknowledged offsets, and read back all three messages. The payload source identifiers matched the expected topic routing.

## Spark Bronze and Parquet verification

The running Spark Bronze application remained healthy and created one Parquet file for each current-code test message under the 2026-12-07 ingestion-date partition.

| Dataset | Parquet file | Size | Rows | Compression | Kafka offset |
|---|---|---:|---:|---|---:|
| `air_quality` | `part-00000-45ba0999-aaa2-45b8-8150-981cec843c61.c000.snappy.parquet` | 3,485 B | 1 | Snappy | 20316 |
| `openaq_measurements` | `part-00000-2293b1e3-8343-4088-8ae3-8f7626fb506f.c000.snappy.parquet` | 8,523 B | 1 | Snappy | 574 |
| `weather` | `part-00000-b775b939-9477-4e58-803a-d3754ed4679e.c000.snappy.parquet` | 9,735 B | 1 | Snappy | 80796 |

Parquet files were read with PyArrow. The schema retained the Kafka envelope fields: `kafka_key`, `raw_value`, `topic`, `partition`, `offset`, `kafka_timestamp`, and `ingestion_timestamp`; `ingestion_date` is the directory partition. All three files used Snappy compression.

The serialized payloads carried schema version `1.0`. OpenAQ metadata included provider, owner, license, location, and sensor metadata fields. Open-Meteo metadata included returned grid coordinates/elevation, UTC/timezone, hourly units/fields, observed timestamp intervals, and interpolation-semantics marker.

## Azure Bronze write verification

Uploaded the three current-code Parquet files to the existing ADLS Gen2 `bronze` filesystem using Azure CLI authentication. Downloaded each uploaded file and compared SHA-256 hashes against the local Parquet file; all three round-trip hashes matched.

Three earlier smoke-test files from the pre-rebuild Airflow image were also uploaded during the initial test pass. Those files are retained as real source-derived test records. The Azure Bronze filesystem now contains 1,219 Parquet files (1,213 before the two three-file smoke-test uploads).

**Important boundary:** the current local Spark Bronze writer writes to `/opt/project-data/bronze` by default. The verified ADLS uploads in this test were explicit file uploads after local Bronze output; this does not establish an automatic continuous Spark-to-ADLS writer. The target cloud ingestion/Databricks/Event Hubs path still needs its own deployment and end-to-end verification. The local Kafka payload is the normalized ingestion record, not an unmodified source API response.

## Legacy Silver and Gold shutdown and deletion

The old Spark Silver and Spark Gold streaming services were stopped gracefully and remain stopped.

The legacy Gold-to-OLAP loader was also stopped after it repeatedly reported that the old Gold directory no longer existed and completed cycles with zero records loaded. Its 30-second stop timeout expired and Docker terminated the idle loader (exit 137); it had reported zero loaded/failed rows. No OLTP/OLAP database volume or database contents were deleted.

Deleted data:
- Local repository paths `data/silver` and `data/gold`.
- Named-volume paths `/opt/project-data/silver` and `/opt/project-data/gold`.
- All directories and files inside Azure ADLS Gen2 filesystems `silver` and `gold`.

Pre-deletion inventory:
- Local repository: Silver 4,182 files / 12,892,924 bytes; Gold 1,770 files / 6,091,684 bytes.
- Named volume: Silver 4,753 files / about 30 MiB; Gold 3,215 files / about 22 MiB.
- Azure: Silver 2,209 entries including 1,645 Parquet files; Gold 795 entries including 502 Parquet files.

Post-deletion verification:
- Azure Silver entries: 0.
- Azure Gold entries: 0.
- Local repository Silver/Gold paths: absent.
- Named-volume Silver/Gold paths: absent.
- Azure filesystems themselves remain present; only their contents were removed.
- Local Bronze remains present (3,841 host files; named-volume Bronze about 38 MiB, 1,009 Parquet files at final check).
- Azure Bronze remains present with 1,219 Parquet files.
- Host and named-volume checkpoints remain present and were not deleted.

## Airflow runtime alignment

The running Airflow image was found to contain an older copy of the ingestion normalizer. Rebuilt the Airflow image from the current repository and recreated only:
- API server
- Scheduler
- DAG processor
- Triggerer

All four services returned healthy. The scheduler now imports the current OpenAQ provider/license metadata and Open-Meteo grid/cadence provenance code. Airflow DAG import errors: none. All four current EAQI DAGs remain paused; legacy DAGs also remain paused.

## Regression checks

- Non-Spark unit suite: 257 passed, 1 skipped, 1 warning, 3 subtests passed.
- Repository Ruff: passed.
- Current-code live source validation: OpenAQ 1/1, Open-Meteo AQ 48/48, Weather 48/48 valid.
- Kafka producer acknowledgements and exact-offset consumer readback: passed.
- Spark Bronze Parquet and metadata verification: passed.
- ADLS Bronze upload/download SHA-256 round-trip: passed.
- Silver/Gold deletion and Bronze/checkpoint preservation checks: passed.

## Remaining caveats

1. Automatic continuous local Spark Bronze-to-ADLS upload is not configured; the Azure write verified here was a controlled explicit upload.
2. The ADLS account currently exposes `bronze`, `silver`, and `gold` filesystems; a separate `checkpoints` filesystem was not present in the account listing. No filesystem was created.
3. Kafka logs have previously shown intermittent broker heartbeat timeouts. The broker was healthy and the controlled producer/consumer test succeeded, but longer-duration stability still needs monitoring.
4. The old Spark Silver/Gold service definitions remain in Compose but their containers are stopped. Do not start the legacy services when bringing the stack up; they must be retired or isolated before a full-stack restart.
5. Gate 0 remains open; this work does not authorize Silver DWH schema freeze or production Databricks writes.
