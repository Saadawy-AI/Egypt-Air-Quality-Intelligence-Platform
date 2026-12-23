"""Airflow-independent Event Hubs connection validation and preflight checks."""

from __future__ import annotations

import os
import re
import socket
from urllib.parse import urlsplit


def eventhubs_connection_details(connection) -> tuple[str, str]:
    """Validate an Airflow-style connection without exposing its SAS key."""
    namespace = (connection.host or "").strip().lower().removesuffix(
        ".servicebus.windows.net"
    )
    sas_connection_string = (connection.password or "").strip()
    if not re.fullmatch(r"[a-z0-9-]{6,50}", namespace):
        raise RuntimeError(
            "The Airflow Event Hubs connection has an invalid namespace host."
        )

    fields = {}
    for item in sas_connection_string.split(";"):
        if "=" in item:
            key, value = item.split("=", 1)
            fields[key.strip().lower()] = value.strip()

    endpoint = fields.get("endpoint", "")
    endpoint_host = urlsplit(endpoint).hostname if endpoint else None
    if (
        not endpoint.startswith("sb://")
        or endpoint_host is None
        or endpoint_host.lower().removesuffix(".servicebus.windows.net") != namespace
        or not fields.get("sharedaccesskeyname")
        or not fields.get("sharedaccesskey")
    ):
        raise RuntimeError(
            "The Airflow Event Hubs SAS connection string is invalid or its "
            "Endpoint does not match the configured connection host."
        )

    configured_namespace = os.getenv("EVENTHUBS_NAMESPACE", "").strip().lower()
    if configured_namespace:
        configured_namespace = configured_namespace.removesuffix(
            ".servicebus.windows.net"
        )
        if configured_namespace != namespace:
            raise RuntimeError(
                "EVENTHUBS_NAMESPACE does not match the Airflow Event Hubs connection host."
            )

    return namespace + ".servicebus.windows.net", sas_connection_string


def preflight_eventhubs_endpoint(
    host: str,
    connection,
    connector=None,
    admin_client_class=None,
) -> dict:
    """Verify TCP reachability, SASL authentication, and topics before extraction."""
    connect = connector or socket.create_connection
    try:
        with connect((host, 9093), timeout=8):
            pass
    except OSError as exc:
        raise RuntimeError(
            f"Event Hubs endpoint {host}:9093 is not reachable from the Airflow "
            f"container ({type(exc).__name__}: {exc}). Verify that the namespace "
            "exists, its DNS record is current, and outbound TCP/9093 is allowed. "
            "No source extraction or Databricks job was started."
        ) from exc

    try:
        # Imported lazily so this pure validation module remains usable in unit tests
        # and tools that do not install the Airflow runtime.
        from platform_health_checks import check_eventhubs_topics

        return check_eventhubs_topics(
            connection=connection,
            admin_client_class=admin_client_class,
        )
    except Exception as exc:
        raise RuntimeError(
            f"Event Hubs Kafka metadata/SASL preflight failed for {host} "
            f"({type(exc).__name__}: {exc}). Verify the live namespace and its "
            "SAS connection string. No source extraction or Databricks job was started."
        ) from exc
