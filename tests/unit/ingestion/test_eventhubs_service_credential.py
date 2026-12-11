"""Tests for secretless Unity Catalog Event Hubs authentication."""

from ingestion.config import kafka_security


def test_spark_eventhubs_uses_unity_catalog_service_credential(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.setenv("DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL", "eaqi-eventhubs")
    monkeypatch.delenv("EVENTHUBS_CONNECTION_STRING", raising=False)
    monkeypatch.delenv("KAFKA_SASL_USERNAME", raising=False)
    monkeypatch.delenv("KAFKA_SASL_PASSWORD", raising=False)

    assert kafka_security.spark_kafka_security_options() == {
        "databricks.serviceCredential": "eaqi-eventhubs"
    }


def test_spark_eventhubs_service_credential_does_not_emit_sasl_options(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.setenv("DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL", "eaqi-eventhubs")
    options = kafka_security.spark_kafka_security_options()

    assert not any(key.startswith("kafka.sasl.") for key in options)
    assert "kafka.security.protocol" not in options
