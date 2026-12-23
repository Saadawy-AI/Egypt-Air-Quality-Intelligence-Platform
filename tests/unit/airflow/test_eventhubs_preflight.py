"""Preflight contract tests for the production Event Hubs ingestion task."""

from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

DAGS_DIR = Path(__file__).resolve().parents[3] / "05_Orchestration" / "Airflow" / "dags"
if str(DAGS_DIR) not in sys.path:
    sys.path.insert(0, str(DAGS_DIR))

import eaqi_databricks_data_pipeline as pipeline  # noqa: E402


def _connection(
    host="eaqi-prod.servicebus.windows.net",
    endpoint="sb://eaqi-prod.servicebus.windows.net/",
):
    return SimpleNamespace(
        host=host,
        password=(
            f"Endpoint={endpoint};SharedAccessKeyName=ListenOnly;"
            "SharedAccessKey=test-secret"
        ),
    )


def test_eventhubs_connection_details_accept_matching_namespace_and_endpoint():
    host, connection_string = pipeline._eventhubs_connection_details(_connection())
    assert host == "eaqi-prod.servicebus.windows.net"
    assert "SharedAccessKey=test-secret" in connection_string


def test_eventhubs_connection_details_reject_endpoint_host_mismatch():
    with pytest.raises(RuntimeError, match="does not match"):
        pipeline._eventhubs_connection_details(
            _connection(endpoint="sb://different-namespace.servicebus.windows.net/")
        )


def test_eventhubs_connection_details_reject_missing_sas_key():
    connection = SimpleNamespace(
        host="eaqi-prod.servicebus.windows.net",
        password="Endpoint=sb://eaqi-prod.servicebus.windows.net/;SharedAccessKeyName=ListenOnly",
    )
    with pytest.raises(RuntimeError, match="connection string is invalid"):
        pipeline._eventhubs_connection_details(connection)


def test_eventhubs_connection_details_reject_namespace_environment_drift(monkeypatch):
    monkeypatch.setenv("EVENTHUBS_NAMESPACE", "another-namespace")
    with pytest.raises(RuntimeError, match="does not match"):
        pipeline._eventhubs_connection_details(_connection())


def test_eventhubs_preflight_fails_fast_when_tcp_endpoint_is_unreachable():
    def fail_connect(*_args, **_kwargs):
        raise OSError("Name or service not known")

    with pytest.raises(RuntimeError, match="No source extraction or Databricks job was started"):
        pipeline._preflight_eventhubs_endpoint(
            "eaqi-prod.servicebus.windows.net",
            _connection(),
            connector=fail_connect,
        )


def test_eventhubs_preflight_verifies_sasl_and_required_topics():
    class FakeAdmin:
        def __init__(self, **_kwargs):
            self.closed = False

        def list_topics(self):
            return {"air-quality", "weather", "openaq-measurements", "extra-topic"}

        def close(self):
            self.closed = True

    class FakeSocket:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    result = pipeline._preflight_eventhubs_endpoint(
        "eaqi-prod.servicebus.windows.net",
        _connection(),
        connector=lambda *_args, **_kwargs: FakeSocket(),
        admin_client_class=FakeAdmin,
    )
    assert result["status"] == "healthy"
    assert result["required_topics"] == [
        "air-quality",
        "openaq-measurements",
        "weather",
    ]


def test_eventhubs_preflight_rejects_sasl_or_metadata_failure():
    class FakeAdmin:
        def __init__(self, **_kwargs):
            pass

        def list_topics(self):
            raise RuntimeError("Invalid tenant name")

        def close(self):
            pass

    class FakeSocket:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    with pytest.raises(RuntimeError, match="No source extraction or Databricks job was started"):
        pipeline._preflight_eventhubs_endpoint(
            "eaqi-prod.servicebus.windows.net",
            _connection(),
            connector=lambda *_args, **_kwargs: FakeSocket(),
            admin_client_class=FakeAdmin,
        )
