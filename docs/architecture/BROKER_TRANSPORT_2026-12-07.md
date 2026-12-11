# Broker Transport — Kafka (local) and Event Hubs (production)

Date: 2026-12-07
Status: implemented in code; Event Hubs path is configured but **not deployed**.

The platform ingests from OpenAQ and Open-Meteo through a Kafka-compatible
broker. Development uses the local Docker Kafka broker; production uses the
Azure Event Hubs Kafka endpoint. The same ingestion and Spark code runs in both
cases because the broker is selected at runtime.

## 1. Selecting the broker

| Variable | Local (default) | Event Hubs |
| --- | --- | --- |
| `KAFKA_BROKER_KIND` | `local` or unset | `eventhubs` |
| `KAFKA_BOOTSTRAP_SERVERS` | `kafka:29092` | derived or explicit |
| `EVENTHUBS_NAMESPACE` | — | `eaqi-<suffix>-eh` |
| `EVENTHUBS_CONNECTION_STRING` | — | SAS connection string (secret) |

When `KAFKA_BROKER_KIND=eventhubs` and `KAFKA_BOOTSTRAP_SERVERS` is unset, the
address is derived as `<EVENTHUBS_NAMESPACE>.servicebus.windows.net:9093`.

## 2. Why the settings differ

Event Hubs' Kafka surface is SASL/PLAIN over TLS with a fixed username and a
connection-string password, and it enforces broker limits:

| Setting | Reason |
| --- | --- |
| username `$ConnectionString` | Event Hubs SASL contract |
| password = connection string | SAS authentication |
| port `9093` | Event Hubs Kafka endpoint |
| `request.timeout.ms` 60000 | Event Hubs enforces a 20 s minimum |
| `max.request.size` < 1046528 | connections close when exceeded |
| `compression.type` gzip | only gzip is supported |
| `metadata.max.age.ms` 180000 | Azure closes idle connections at 240 s |

These values are applied centrally in `03_Data_Transport/Security/kafka_security.py` (legacy import alias: `ingestion/config/kafka_security.py`) and
`spark/kafka_security.py`; individual jobs never hard-code them. Source:
[Apache Kafka client configurations for Azure Event Hubs](https://learn.microsoft.com/en-us/azure/event-hubs/apache-kafka-configurations).

## 3. Topics

The local broker and the Event Hubs namespace use the same topic names, so a
consumer group and a Spark subscription are portable:

| Kafka topic | Event hub |
| --- | --- |
| `air-quality` | `air-quality` |
| `weather` | `weather` |
| `openaq-measurements` | `openaq-measurements` |
| `silver-batch-notifications` | `silver-batch-notifications` |

## 4. Secrets

- Local: `KAFKA_SASL_PASSWORD` and `KAFKA_TLS_STORE_PASSWORD` from the ignored
  `.env`.
- Event Hubs: `EVENTHUBS_CONNECTION_STRING` is a secret. Supply it from the
  environment or a secret store at runtime. It must never be committed, baked
  into an image, or written into a Databricks notebook.

## 5. Validation

```bash
# broker-neutral unit contract (no broker needed)
python -m pytest testing/unit/ingestion/test_kafka_security.py -q

# local round trip through the running broker
python scripts/kafka_sasl_ssl_smoke.sh
```

The round-trip smoke test requires a running broker and is not part of the
offline unit suite.
