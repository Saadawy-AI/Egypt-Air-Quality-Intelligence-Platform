"""Broker-neutral Kafka authentication options for Spark's Kafka connector.

Local development uses SASL/SSL. Azure Event Hubs on Databricks Runtime 16.1+
uses a Unity Catalog service credential backed by an Azure managed identity.
The UC service-credential path must not be combined with Kafka SASL options.
"""

import os

BROKER_LOCAL = "local"
BROKER_EVENTHUBS = "eventhubs"
SUPPORTED_BROKERS = (BROKER_LOCAL, BROKER_EVENTHUBS)

EVENTHUBS_DEFAULT_PORT = "9093"
EVENTHUBS_KAFKA_SUFFIX = ".servicebus.windows.net"
EVENTHUBS_REQUEST_TIMEOUT_MS = "60000"
EVENTHUBS_MAX_REQUEST_SIZE = "1000000"
EVENTHUBS_COMPRESSION_TYPE = "gzip"
EVENTHUBS_METADATA_MAX_AGE_MS = "180000"


def broker_kind():
    kind = (os.getenv("KAFKA_BROKER_KIND") or BROKER_LOCAL).strip().lower()
    if kind not in SUPPORTED_BROKERS:
        raise RuntimeError(
            "Unsupported KAFKA_BROKER_KIND: "
            f"{kind!r}; expected one of {', '.join(SUPPORTED_BROKERS)}."
        )
    return kind


def default_bootstrap_servers():
    configured = os.getenv("KAFKA_BOOTSTRAP_SERVERS")
    if configured:
        return configured
    if broker_kind() == BROKER_EVENTHUBS:
        namespace = os.getenv("EVENTHUBS_NAMESPACE")
        if not namespace:
            raise RuntimeError(
                "KAFKA_BROKER_KIND=eventhubs requires EVENTHUBS_NAMESPACE or "
                "an explicit KAFKA_BOOTSTRAP_SERVERS."
            )
        port = os.getenv("EVENTHUBS_KAFKA_PORT", EVENTHUBS_DEFAULT_PORT)
        return namespace + EVENTHUBS_KAFKA_SUFFIX + ":" + port
    return "kafka:29092"


def _credentials():
    kind = broker_kind()
    if kind == BROKER_EVENTHUBS:
        connection_string = os.getenv("EVENTHUBS_CONNECTION_STRING")
        if not connection_string:
            raise RuntimeError(
                "KAFKA_BROKER_KIND=eventhubs requires EVENTHUBS_CONNECTION_STRING "
                "unless DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL is configured."
            )
        return kind, "$ConnectionString", connection_string

    username = os.getenv("KAFKA_SASL_USERNAME")
    password = os.getenv("KAFKA_SASL_PASSWORD")
    if not username or not password:
        raise RuntimeError("KAFKA_SASL_USERNAME and KAFKA_SASL_PASSWORD are required.")
    return kind, username, password


def with_kafka_security_options(builder):
    """Add local SASL/SSL or secretless Unity Catalog Event Hubs auth."""
    kind = broker_kind()
    if kind == BROKER_EVENTHUBS:
        service_credential = os.getenv("DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL")
        if service_credential:
            return builder.option("databricks.serviceCredential", service_credential)

    kind, username, password = _credentials()
    jaas = (
        "org.apache.kafka.common.security.plain.PlainLoginModule required "
        'username="' + username + '" password="' + password + '";'
    )
    builder = (
        builder.option("kafka.security.protocol", "SASL_SSL")
        .option("kafka.sasl.mechanism", "PLAIN")
        .option("kafka.sasl.jaas.config", jaas)
    )
    if kind == BROKER_EVENTHUBS:
        return (
            builder.option("kafka.request.timeout.ms", EVENTHUBS_REQUEST_TIMEOUT_MS)
            .option("kafka.max.request.size", EVENTHUBS_MAX_REQUEST_SIZE)
            .option("kafka.compression.type", EVENTHUBS_COMPRESSION_TYPE)
            .option("kafka.metadata.max.age.ms", EVENTHUBS_METADATA_MAX_AGE_MS)
            .option("kafka.socket.keepalive.enable", "true")
        )
    tls_password = os.getenv("KAFKA_TLS_STORE_PASSWORD")
    if not tls_password:
        raise RuntimeError("KAFKA_TLS_STORE_PASSWORD is required for Kafka TLS.")
    return (
        builder.option(
            "kafka.ssl.truststore.location",
            os.getenv(
                "KAFKA_SSL_TRUSTSTORE_LOCATION",
                "/etc/kafka/secrets/kafka.truststore.p12",
            ),
        )
        .option("kafka.ssl.truststore.password", tls_password)
        .option("kafka.ssl.truststore.type", "PKCS12")
        .option("kafka.ssl.endpoint.identification.algorithm", "https")
    )
