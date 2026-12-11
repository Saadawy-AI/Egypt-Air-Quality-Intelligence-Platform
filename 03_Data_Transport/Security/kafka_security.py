"""Broker-neutral Kafka client configuration.

The same ingestion and application code must run against the local Docker
Kafka broker (development) and the Azure Event Hubs Kafka endpoint
(production). The broker is selected at runtime with ``KAFKA_BROKER_KIND``:

* ``local`` (default): the self-hosted broker used for development and
  testing. Credentials come from ``KAFKA_SASL_USERNAME`` /
  ``KAFKA_SASL_PASSWORD`` and TLS trust material from the local files.
* ``eventhubs``: the Azure Event Hubs Kafka surface. Event Hubs requires the
  Kafka SASL/PLAIN mechanism with username ``$ConnectionString`` and a SAS
  connection string as the password, and its brokers accept TCP port 9093
  behind the namespace ``<namespace>.servicebus.windows.net``. A connection
  string is a secret, so it is read from the environment only.

Nothing in this module hard-codes broker addresses for production; the value
is injected from secret-backed configuration. See
``docs/architecture/BROKER_TRANSPORT_2026-12-07.md``.
"""

import os
from pathlib import Path

_PROJECT_ROOT = next(
    (
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "01_Data_Sources" / "Registry").is_dir()
    ),
    Path(__file__).resolve().parents[2],
)

BROKER_LOCAL = "local"
BROKER_EVENTHUBS = "eventhubs"
SUPPORTED_BROKERS = (BROKER_LOCAL, BROKER_EVENTHUBS)

EVENTHUBS_DEFAULT_PORT = "9093"
EVENTHUBS_DEFAULT_USERNAME = "$ConnectionString"
EVENTHUBS_KAFKA_SUFFIX = ".servicebus.windows.net"


def _resolve_secret_file(env_var, container_default, local_relative):
    configured = os.getenv(env_var)
    if configured:
        return configured
    if os.path.exists(container_default):
        return container_default
    local_candidate = _PROJECT_ROOT / local_relative
    if local_candidate.is_file():
        return str(local_candidate)
    return container_default


def broker_kind():
    """Return the validated broker kind ("local" or "eventhubs")."""
    kind = (os.getenv("KAFKA_BROKER_KIND") or BROKER_LOCAL).strip().lower()
    if kind not in SUPPORTED_BROKERS:
        raise RuntimeError(
            "Unsupported KAFKA_BROKER_KIND: "
            f"{kind!r}; expected one of {', '.join(SUPPORTED_BROKERS)}."
        )
    return kind


def default_bootstrap_servers():
    """Return the broker address appropriate to the selected broker kind."""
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
        return f"{namespace}{EVENTHUBS_KAFKA_SUFFIX}:{port}"
    return "kafka:29092"


def _eventhubs_connection_string():
    connection_string = os.getenv("EVENTHUBS_CONNECTION_STRING")
    if not connection_string:
        raise RuntimeError(
            "KAFKA_BROKER_KIND=eventhubs requires EVENTHUBS_CONNECTION_STRING "
            "(a SAS connection string supplied from secret-backed configuration)."
        )
    return connection_string


def _credentials():
    """Return (kind, username, password) or None when no secrets are configured.

    Local brokers may be used without credentials for isolated unit tests.
    Event Hubs always requires a connection string, so it never degrades to a
    credential-free configuration.
    """
    kind = broker_kind()
    if kind == BROKER_EVENTHUBS:
        return (
            kind,
            EVENTHUBS_DEFAULT_USERNAME,
            _eventhubs_connection_string(),
        )

    username = os.getenv("KAFKA_SASL_USERNAME")
    password = os.getenv("KAFKA_SASL_PASSWORD")
    if not username and not password:
        # Keep unit tests and explicitly isolated local tooling usable without
        # Kafka; Docker Compose requires both values for the running platform.
        return None
    if not username or not password:
        raise RuntimeError(
            "Both KAFKA_SASL_USERNAME and KAFKA_SASL_PASSWORD are required."
        )
    return kind, username, password


def kafka_python_security_config():
    credentials = _credentials()
    if credentials is None:
        return {}
    kind, username, password = credentials
    config = {
        "security_protocol": "SASL_SSL",
        "sasl_mechanism": "PLAIN",
        "sasl_plain_username": username,
        "sasl_plain_password": password,
    }
    if kind == BROKER_EVENTHUBS:
        # kafka-python has no `socket_keepalive_enabled` producer option;
        # rely on its supported socket defaults and periodic metadata refresh.
        return config
    config["ssl_cafile"] = _resolve_secret_file(
        "KAFKA_SSL_CA_LOCATION",
        "/etc/kafka/secrets/kafka.crt",
        "data/kafka-certs/kafka.crt",
    )
    config["ssl_check_hostname"] = True
    return config


def spark_kafka_security_options():
    # Databricks Runtime 16.1+ can resolve a Unity Catalog service credential
    # for Event Hubs without exposing SAS keys or OAuth client secrets.
    # This is the preferred cloud path; the SAS branch remains for explicit
    # legacy compatibility only.
    if broker_kind() == BROKER_EVENTHUBS:
        service_credential = os.getenv("DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL")
        if service_credential:
            return {"databricks.serviceCredential": service_credential}

    credentials = _credentials()
    if credentials is None:
        return {}
    kind, username, password = credentials
    jaas = (
        "org.apache.kafka.common.security.plain.PlainLoginModule required "
        f'username="{username}" password="{password}";'
    )
    options = {
        "kafka.security.protocol": "SASL_SSL",
        "kafka.sasl.mechanism": "PLAIN",
        "kafka.sasl.jaas.config": jaas,
    }
    if kind == BROKER_EVENTHUBS:
        # Event Hubs enforces a 20-second minimum request timeout, caps the
        # producer request size below 1,046,528 bytes and only supports gzip
        # compression. Metadata must be refreshed before Azure closes idle
        # connections at 240 seconds.
        options.update(
            {
                "kafka.request.timeout.ms": "60000",
                "kafka.max.request.size": "1000000",
                "kafka.compression.type": "gzip",
                "kafka.metadata.max.age.ms": "180000",
                "kafka.socket.keepalive.enable": "true",
            }
        )
        return options
    tls_password = os.getenv("KAFKA_TLS_STORE_PASSWORD")
    if not tls_password:
        raise RuntimeError("KAFKA_TLS_STORE_PASSWORD is required for Kafka TLS.")
    options.update(
        {
            "kafka.ssl.truststore.location": _resolve_secret_file(
                "KAFKA_SSL_TRUSTSTORE_LOCATION",
                "/etc/kafka/secrets/kafka.truststore.p12",
                "data/kafka-certs/kafka.truststore.p12",
            ),
            "kafka.ssl.truststore.password": tls_password,
            "kafka.ssl.truststore.type": "PKCS12",
            "kafka.ssl.endpoint.identification.algorithm": "https",
        }
    )
    return options
