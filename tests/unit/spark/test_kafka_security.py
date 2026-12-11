"""Spark Kafka security helper tests without a live Spark session."""

import sys
from pathlib import Path

import pytest

SPARK_DIR = (
    Path(__file__).resolve().parents[3]
    / "04_Big_Data_Processing"
    / "Shared_Components"
    / "spark"
)
if str(SPARK_DIR) not in sys.path:
    sys.path.insert(0, str(SPARK_DIR))

from spark import kafka_security  # noqa: E402


class OptionBuilder:
    def __init__(self):
        self.options = {}

    def option(self, key, value):
        self.options[key] = value
        return self


def test_spark_eventhubs_uses_uc_service_credential_only(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.setenv("DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL", "eaqi-eventhubs")
    monkeypatch.delenv("EVENTHUBS_CONNECTION_STRING", raising=False)

    builder = OptionBuilder()
    result = kafka_security.with_kafka_security_options(builder)

    assert result.options == {"databricks.serviceCredential": "eaqi-eventhubs"}


def test_spark_eventhubs_requires_explicit_auth_when_no_uc_credential(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.delenv("DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL", raising=False)
    monkeypatch.delenv("EVENTHUBS_CONNECTION_STRING", raising=False)

    with pytest.raises(RuntimeError, match="EVENTHUBS_CONNECTION_STRING"):
        kafka_security.with_kafka_security_options(OptionBuilder())


def test_local_spark_kafka_still_uses_sasl_ssl(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "local")
    monkeypatch.setenv("KAFKA_SASL_USERNAME", "local-user")
    monkeypatch.setenv("KAFKA_SASL_PASSWORD", "local-password")
    monkeypatch.setenv("KAFKA_TLS_STORE_PASSWORD", "local-store-password")
    monkeypatch.setenv("KAFKA_SSL_TRUSTSTORE_LOCATION", "truststore.p12")

    options = kafka_security.with_kafka_security_options(OptionBuilder()).options
    assert options["kafka.security.protocol"] == "SASL_SSL"
    assert options["kafka.sasl.mechanism"] == "PLAIN"
    assert "databricks.serviceCredential" not in options
