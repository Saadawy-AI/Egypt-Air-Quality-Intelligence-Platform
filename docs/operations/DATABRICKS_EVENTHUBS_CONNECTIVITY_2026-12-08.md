# Databricks ↔ Event Hubs Connectivity — 2026-12-08

## Azure resources

- Namespace: `eaqi-eventhubs-uaenorth-01` (Standard, 1 TU, Kafka enabled, TLS 1.2).
- Topics: `openaq-measurements`, `air-quality`, `weather` (4 partitions each, 24-hour retention).
- Kafka bootstrap: `eaqi-eventhubs-uaenorth-01.servicebus.windows.net:9093`.
- Unity Catalog service credential: `eaqi-eventhubs` backed by `eaqi-databricks-access-connector`.
- Access Connector has `Azure Event Hubs Data Receiver` at namespace scope.
- Airflow has a Send-only SAS policy `eaqi-airflow-send`; the corresponding `eaqi_eventhubs_kafka` Connection is present and its password is encrypted in Airflow metadata.

## Connectivity validation

Databricks SQL `read_kafka` using `serviceCredential => 'eaqi-eventhubs'` succeeded against all three Event Hubs. After publishing fresh data, a real sample was read from each topic:

| Event Hub | Read state | Sample position |
|---|---|---|
| `openaq-measurements` | SUCCEEDED | partition 0, offset 0 |
| `air-quality` | SUCCEEDED | partition 0, offset 0 |
| `weather` | SUCCEEDED | partition 0, offset 0 |

The `air-quality` payload was a real Open-Meteo Cairo record with measurements and source provenance. This confirms authentication and actual Kafka consumption, not just DNS or empty-topic connectivity.

## Producer validation

The Airflow task `publish_fresh_sources_to_eventhubs` completed successfully:

- OpenAQ: 7 valid / 7 sent / 0 failed.
- Open-Meteo: 2,592 valid / 2,592 sent / 0 failed.
- Total: 2,599 records sent successfully across the three topics.

The first Event Hubs producer attempt returned `UnsupportedForMessageFormatError`. The Event Hubs-specific kafka-python producer configuration was adjusted to disable idempotence and compression. The subsequent run returned 100% delivery success. Local Kafka producer settings remain unchanged.

## Bronze outcome

A Databricks Serverless Structured Streaming `AvailableNow` job consumed the actual messages and wrote them to ADLS Gen2 Bronze. Verified Parquet row counts:

- `air_quality`: 1,296
- `openaq_measurements`: 7
- `weather`: 1,296
- Total: 2,599

The separate Checkpoints filesystem contains checkpoint directories for all three datasets. The Serverless smoke job completed successfully in approximately 33 seconds. See `DATABRICKS_EVENTHUBS_BRONZE_SMOKE_2026-12-08.md` for detailed validation and remaining production gates.

## Classic Compute note

The long-running Classic Dedicated Bronze job is configured but was not successfully started because Azure VM capacity acquisition in UAE North remained pending. All pending Classic runs were canceled before VM allocation. The Serverless `AvailableNow` run proves the finite streaming ingestion path, but it does not replace the need to validate the long-running `processingTime` job and checkpoint recovery on Classic Runtime 16.4 / Spark 3.5.2.
