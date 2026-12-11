import pytest

from unittest.mock import MagicMock

from ingestion.producers.kafka_producer import KafkaProducerClient
from ingestion.config.settings import settings


# ==========================================
# FIXTURES
# ==========================================


@pytest.fixture
def kafka_client(monkeypatch):
    # Keep broker auth deterministic even when a developer shell has partial credentials.
    monkeypatch.delenv("KAFKA_SASL_USERNAME", raising=False)
    monkeypatch.delenv("KAFKA_SASL_PASSWORD", raising=False)

    mock_producer = MagicMock()

    mock_metadata = MagicMock()
    mock_metadata.topic = "test_topic"
    mock_metadata.partition = 0
    mock_metadata.offset = 10

    mock_future = MagicMock()
    mock_future.get.return_value = mock_metadata

    mock_producer.send.return_value = mock_future

    monkeypatch.setattr(
        "ingestion.producers.kafka_producer.KafkaProducer",
        lambda **kwargs: mock_producer,
    )

    client = KafkaProducerClient(bootstrap_servers="localhost:9092")

    return client, mock_producer


# ==========================================
# TOPIC ROUTING TESTS
# ==========================================


@pytest.mark.parametrize(
    "source, expected_topic",
    [
        ("openaq", settings.KAFKA_OPENAQ_TOPIC),
        ("open_meteo_air_quality", settings.KAFKA_AIR_QUALITY_TOPIC),
        ("open_meteo_weather", settings.KAFKA_WEATHER_TOPIC),
    ],
)
def test_get_topic(source, expected_topic):

    record = {"source": source}

    assert KafkaProducerClient.get_topic(record) == expected_topic


def test_unsupported_source():

    record = {"source": "unsupported_source"}

    with pytest.raises(ValueError):
        KafkaProducerClient.get_topic(record)


def test_get_topic_rejects_non_dictionary_record():

    with pytest.raises(TypeError, match="dictionary"):
        KafkaProducerClient.get_topic(None)


# ==========================================
# RECORD KEY TESTS
# ==========================================


def test_get_record_key():

    record = {
        "source": "openaq",
        "governorate": "Cairo",
        "timestamp": "2026-11-14T12:00:00Z",
    }

    key = KafkaProducerClient.get_record_key(record)

    assert key == ("openaq:Cairo:2026-11-14T12:00:00Z")


def test_get_record_key_metadata_fallback():

    record = {
        "source": "openaq",
        "metadata": {"location_id": 123},
        "timestamp": "2026-11-14T12:00:00Z",
    }

    key = KafkaProducerClient.get_record_key(record)

    assert key == ("openaq:123:2026-11-14T12:00:00Z")


@pytest.mark.parametrize("metadata", [None, [], "invalid", 42])
def test_get_record_key_handles_invalid_metadata(metadata):

    record = {
        "source": "openaq",
        "metadata": metadata,
        "timestamp": "2026-11-14T12:00:00Z",
    }

    assert KafkaProducerClient.get_record_key(record) == (
        "openaq:unknown:2026-11-14T12:00:00Z"
    )


# ==========================================
# SEND RECORD TESTS
# ==========================================


def test_send_record_success(kafka_client):

    client, producer = kafka_client

    record = {
        "source": "openaq",
        "governorate": "Cairo",
        "timestamp": "2026-11-14T12:00:00Z",
    }

    metadata = client.send_record(record)

    assert metadata.offset == 10

    producer.send.assert_called_once()

    call_kwargs = producer.send.call_args.kwargs

    assert call_kwargs["value"] == record

    assert call_kwargs["key"] == ("openaq:Cairo:2026-11-14T12:00:00Z")


def test_send_record_custom_topic(kafka_client):

    client, producer = kafka_client

    record = {
        "source": "openaq",
        "governorate": "Cairo",
        "timestamp": "2026-11-14T12:00:00Z",
    }

    client.send_record(record, topic="custom_topic")

    assert producer.send.call_args.args[0] == "custom_topic"


def test_send_record_invalid_type(kafka_client):

    client, producer = kafka_client

    with pytest.raises(TypeError):
        client.send_record("invalid_record")

    producer.send.assert_not_called()


# ==========================================
# SEND MULTIPLE RECORDS
# ==========================================


def test_send_records(kafka_client):

    client, producer = kafka_client

    records = [
        {
            "source": "openaq",
            "governorate": "Cairo",
            "timestamp": "2026-11-14T10:00:00Z",
        },
        {
            "source": "openaq",
            "governorate": "Giza",
            "timestamp": "2026-11-14T11:00:00Z",
        },
    ]

    sent = client.send_records(records)

    assert sent == 2

    assert producer.send.call_count == 2


def test_send_records_empty(kafka_client):

    client, producer = kafka_client

    sent = client.send_records([])

    assert sent == 0

    producer.send.assert_not_called()


# ==========================================
# FLUSH AND CLOSE
# ==========================================


def test_flush(kafka_client):

    client, producer = kafka_client

    client.flush()

    producer.flush.assert_called_once()


def test_close(kafka_client):

    client, producer = kafka_client

    client.close()

    producer.flush.assert_called_once()

    producer.close.assert_called_once()


# ==========================================
# CONTEXT MANAGER
# ==========================================


def test_context_manager(monkeypatch):
    monkeypatch.delenv("KAFKA_SASL_USERNAME", raising=False)
    monkeypatch.delenv("KAFKA_SASL_PASSWORD", raising=False)

    mock_producer = MagicMock()

    monkeypatch.setattr(
        "ingestion.producers.kafka_producer.KafkaProducer",
        lambda **kwargs: mock_producer,
    )

    with KafkaProducerClient() as client:
        assert isinstance(client, KafkaProducerClient)

    mock_producer.flush.assert_called_once()

    mock_producer.close.assert_called_once()


def test_openaq_key_is_per_sensor_and_metric():

    def key(sensor, metric, timestamp):
        return KafkaProducerClient.get_record_key(
            {
                "source": "openaq",
                "country_code": "EG",
                "governorate": "Cairo",
                "latitude": 30.1,
                "longitude": 31.6,
                "timestamp": timestamp,
                "metadata": {"sensor_id": sensor, "location_id": 123},
                "data": {"pollutant": metric, "value": "18.5", "unit": "µg/m³"},
            }
        )

    assert key(1, "pm25", "2026-11-14T12:00:00Z").startswith("m1-")
    assert key(1, "PM25", "2026-11-14T12:00:00Z") == key(
        1, "pm25", "2026-11-14T12:00:00Z"
    )
    assert key(1, "pm25", "2026-11-14T12:00:00Z") != key(
        1, "pm25", "2026-11-14T13:00:00Z"
    )
    assert (
        len(
            {
                key(1, "pm25", "2026-11-14T12:00:00Z"),
                key(2, "pm25", "2026-11-14T12:00:00Z"),
                key(1, "pm10", "2026-11-14T12:00:00Z"),
            }
        )
        == 3
    )
