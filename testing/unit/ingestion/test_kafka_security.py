"""Unit tests for Kafka SASL/SSL security configuration helpers."""

import pytest

from ingestion.config import kafka_security


def test_kafka_security_returns_empty_when_unconfigured(monkeypatch):
    monkeypatch.delenv("KAFKA_SASL_USERNAME", raising=False)
    monkeypatch.delenv("KAFKA_SASL_PASSWORD", raising=False)

    assert kafka_security.kafka_python_security_config() == {}
    assert kafka_security.spark_kafka_security_options() == {}


def test_kafka_security_rejects_partial_credentials(monkeypatch):
    monkeypatch.setenv("KAFKA_SASL_USERNAME", "airquality")
    monkeypatch.delenv("KAFKA_SASL_PASSWORD", raising=False)

    with pytest.raises(
        RuntimeError, match="Both KAFKA_SASL_USERNAME and KAFKA_SASL_PASSWORD"
    ):
        kafka_security.kafka_python_security_config()


def test_kafka_python_security_config_builds_sasl_ssl(monkeypatch, tmp_path):
    ca_file = tmp_path / "kafka.crt"
    ca_file.write_text("CERT", encoding="utf-8")
    monkeypatch.setenv("KAFKA_SASL_USERNAME", "airquality")
    monkeypatch.setenv("KAFKA_SASL_PASSWORD", "test-secret")
    monkeypatch.setenv("KAFKA_SSL_CA_LOCATION", str(ca_file))

    config = kafka_security.kafka_python_security_config()
    assert config == {
        "security_protocol": "SASL_SSL",
        "sasl_mechanism": "PLAIN",
        "sasl_plain_username": "airquality",
        "sasl_plain_password": "test-secret",
        "ssl_cafile": str(ca_file),
        "ssl_check_hostname": True,
    }


def test_spark_kafka_security_options_requires_truststore_password(monkeypatch):
    monkeypatch.setenv("KAFKA_SASL_USERNAME", "airquality")
    monkeypatch.setenv("KAFKA_SASL_PASSWORD", "test-secret")
    monkeypatch.delenv("KAFKA_TLS_STORE_PASSWORD", raising=False)

    with pytest.raises(RuntimeError, match="KAFKA_TLS_STORE_PASSWORD is required"):
        kafka_security.spark_kafka_security_options()


def test_spark_kafka_security_options_builds_pkcs12_options(monkeypatch, tmp_path):
    truststore = tmp_path / "kafka.truststore.p12"
    truststore.write_bytes(b"p12")
    monkeypatch.setenv("KAFKA_SASL_USERNAME", "airquality")
    monkeypatch.setenv("KAFKA_SASL_PASSWORD", "test-secret")
    monkeypatch.setenv("KAFKA_TLS_STORE_PASSWORD", "store-secret")
    monkeypatch.setenv("KAFKA_SSL_TRUSTSTORE_LOCATION", str(truststore))

    options = kafka_security.spark_kafka_security_options()
    assert options["kafka.security.protocol"] == "SASL_SSL"
    assert options["kafka.sasl.mechanism"] == "PLAIN"
    assert 'username="airquality"' in options["kafka.sasl.jaas.config"]
    assert options["kafka.ssl.truststore.location"] == str(truststore)
    assert options["kafka.ssl.truststore.password"] == "store-secret"
    assert options["kafka.ssl.truststore.type"] == "PKCS12"
    assert options["kafka.ssl.endpoint.identification.algorithm"] == "https"


def test_broker_kind_defaults_to_local(monkeypatch):
    monkeypatch.delenv("KAFKA_BROKER_KIND", raising=False)
    monkeypatch.delenv("KAFKA_BOOTSTRAP_SERVERS", raising=False)

    assert kafka_security.broker_kind() == "local"
    assert kafka_security.default_bootstrap_servers() == "kafka:29092"


def test_broker_kind_rejects_unknown_value(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "confluent")

    with pytest.raises(RuntimeError, match="Unsupported KAFKA_BROKER_KIND"):
        kafka_security.broker_kind()


def test_eventhubs_bootstrap_requires_namespace(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.delenv("KAFKA_BOOTSTRAP_SERVERS", raising=False)
    monkeypatch.delenv("EVENTHUBS_NAMESPACE", raising=False)

    with pytest.raises(RuntimeError, match="EVENTHUBS_NAMESPACE"):
        kafka_security.default_bootstrap_servers()


def test_eventhubs_bootstrap_derives_kafka_endpoint(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.delenv("KAFKA_BOOTSTRAP_SERVERS", raising=False)
    monkeypatch.setenv("EVENTHUBS_NAMESPACE", "eaqi-eh")

    assert (
        kafka_security.default_bootstrap_servers()
        == "eaqi-eh.servicebus.windows.net:9093"
    )


def test_eventhubs_requires_connection_string(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.delenv("EVENTHUBS_CONNECTION_STRING", raising=False)

    with pytest.raises(RuntimeError, match="EVENTHUBS_CONNECTION_STRING"):
        kafka_security.kafka_python_security_config()


def test_eventhubs_python_config_uses_connection_string_password(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.setenv(
        "EVENTHUBS_CONNECTION_STRING",
        "Endpoint=sb://eaqi-eh.servicebus.windows.net/;SharedAccessKeyName=send;SharedAccessKey=secret",
    )
    monkeypatch.delenv("KAFKA_SASL_USERNAME", raising=False)
    monkeypatch.delenv("KAFKA_SASL_PASSWORD", raising=False)
    monkeypatch.delenv("KAFKA_SSL_CA_LOCATION", raising=False)

    config = kafka_security.kafka_python_security_config()
    assert config["security_protocol"] == "SASL_SSL"
    assert config["sasl_mechanism"] == "PLAIN"
    assert config["sasl_plain_username"] == "$ConnectionString"
    assert config["sasl_plain_password"].startswith("Endpoint=sb://")
    # Event Hubs uses a trusted certificate chain, not the local CA bundle.
    assert "ssl_cafile" not in config


def test_eventhubs_spark_options_apply_required_constraints(monkeypatch):
    monkeypatch.setenv("KAFKA_BROKER_KIND", "eventhubs")
    monkeypatch.setenv(
        "EVENTHUBS_CONNECTION_STRING",
        "Endpoint=sb://eaqi-eh.servicebus.windows.net/;SharedAccessKey=secret",
    )
    monkeypatch.delenv("KAFKA_TLS_STORE_PASSWORD", raising=False)

    options = kafka_security.spark_kafka_security_options()
    assert options["kafka.security.protocol"] == "SASL_SSL"
    assert options["kafka.sasl.mechanism"] == "PLAIN"
    assert 'username="$ConnectionString"' in options["kafka.sasl.jaas.config"]
    assert options["kafka.request.timeout.ms"] == "60000"
    assert int(options["kafka.max.request.size"]) < 1046528
    assert options["kafka.compression.type"] == "gzip"
    assert options["kafka.metadata.max.age.ms"] == "180000"
    assert "kafka.ssl.truststore.location" not in options
