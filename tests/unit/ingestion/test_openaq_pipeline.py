import json

import pytest

from ingestion.openaq import pipeline as openaq_pipeline
from ingestion.utils.source_envelope import response_sha256


class FakeOpenAQClient:
    def __init__(self, sensors, measurements):
        self.sensors = sensors
        self.measurements = measurements

    def get_sensors(self, location_id):
        return self.sensors.get(location_id, [])

    def get_latest_measurements(self, location_id):
        return self.measurements.get(location_id, [])

    def get_response_batches(self, endpoint):
        configured = getattr(self, "response_batches", {})
        if endpoint in configured:
            return configured[endpoint]
        if endpoint == "/locations":
            record_count = len(set(self.sensors) | set(self.measurements))
            page = 3
        elif endpoint.endswith("/sensors"):
            location_id = int(endpoint.split("/")[-2])
            record_count = len(self.sensors.get(location_id, []))
            page = 1
        elif endpoint.endswith("/latest"):
            location_id = int(endpoint.split("/")[-2])
            record_count = len(self.measurements.get(location_id, []))
            page = 2
        else:
            return []
        return [
            {
                "binding_status": "bound_to_exact_http_response",
                "response_received_at_utc": f"2026-12-10T10:0{page}:00Z",
                "response_body_sha256": str(page) * 64,
                "response_body_bytes": 100 + page,
                "endpoint": endpoint,
                "page": 1,
                "record_start": 0,
                "record_end": record_count,
            }
        ]


@pytest.fixture
def location():

    return {
        "id": 100,
        "name": "Cairo Station",
        "coordinates": {"latitude": 30.0444, "longitude": 31.2357},
    }


@pytest.fixture
def sensor():

    return {"id": 200, "parameter": {"name": "pm25", "units": "µg/m³"}}


def test_governorate_resolves_from_open_aq_coordinates():
    station = {
        "id": 6528506,
        "name": "Walkthru Earth Main",
        "coordinates": {
            "latitude": 30.099407670574287,
            "longitude": 31.63850168272893,
        },
    }
    assert openaq_pipeline._governorate_for_location(station) == "Cairo"


def test_pipeline_successful_processing(monkeypatch, location, sensor):

    client = FakeOpenAQClient(
        sensors={100: [sensor]}, measurements={100: [{"sensorsId": 200, "value": 35.5}]}
    )

    def fake_normalizer(measurement, location, sensor, governorate=None):

        return {
            "source": "openaq",
            "data": {"pollutant": "pm25", "value": measurement["value"]},
        }

    monkeypatch.setattr(
        openaq_pipeline, "normalize_openaq_measurement", fake_normalizer
    )

    monkeypatch.setattr(openaq_pipeline, "get_validation_errors", lambda record: [])

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        client, [location]
    )

    assert len(valid) == 1
    assert len(rejected) == 0

    assert valid[0]["data"]["value"] == 35.5


def test_pipeline_rejects_unknown_sensor(monkeypatch, location, sensor):

    client = FakeOpenAQClient(
        sensors={100: [sensor]}, measurements={100: [{"sensorsId": 999, "value": 35.5}]}
    )

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        client, [location]
    )

    assert len(valid) == 0
    assert len(rejected) == 1

    assert "Unknown sensor reference: 999" in (rejected[0]["errors"])


def test_pipeline_rejects_invalid_record(monkeypatch, location, sensor):

    client = FakeOpenAQClient(
        sensors={100: [sensor]}, measurements={100: [{"sensorsId": 200, "value": -10}]}
    )

    monkeypatch.setattr(
        openaq_pipeline,
        "normalize_openaq_measurement",
        lambda measurement, location, sensor, governorate=None: {
            "source": "openaq",
            "data": {"value": measurement["value"]},
        },
    )

    monkeypatch.setattr(
        openaq_pipeline,
        "get_validation_errors",
        lambda record: (
            ["Measurement value cannot be negative"]
            if record["data"]["value"] < 0
            else []
        ),
    )

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        client, [location]
    )

    assert len(valid) == 0
    assert len(rejected) == 1

    assert "Measurement value cannot be negative" in rejected[0]["errors"]


def test_pipeline_skips_location_without_id(monkeypatch):

    client = FakeOpenAQClient(sensors={}, measurements={})

    location_without_id = {"name": "Unknown Station"}

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        client, [location_without_id]
    )

    assert valid == []
    assert rejected == []


def test_pipeline_processes_multiple_measurements(monkeypatch, location, sensor):

    second_sensor = {"id": 201, "parameter": {"name": "pm1", "units": "µg/m³"}}

    client = FakeOpenAQClient(
        sensors={100: [sensor, second_sensor]},
        measurements={
            100: [{"sensorsId": 200, "value": 35.5}, {"sensorsId": 201, "value": 20.0}]
        },
    )

    monkeypatch.setattr(
        openaq_pipeline,
        "normalize_openaq_measurement",
        lambda measurement, location, sensor, governorate=None: {
            "data": {
                "value": measurement["value"],
                "pollutant": sensor["parameter"]["name"],
            }
        },
    )

    monkeypatch.setattr(openaq_pipeline, "get_validation_errors", lambda record: [])

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        client, [location]
    )

    assert len(valid) == 2
    assert len(rejected) == 0

    assert valid[0]["data"]["pollutant"] == "pm25"
    assert valid[1]["data"]["pollutant"] == "pm1"


def test_pipeline_continues_after_location_failure(monkeypatch, location, sensor):
    failed_location = {"id": 101, "name": "Failed Station"}

    successful_location = location

    class PartiallyFailingClient:
        def get_sensors(self, location_id):

            if location_id == 101:
                raise RuntimeError("API connection failed")

            return [sensor]

        def get_latest_measurements(self, location_id):
            return [{"sensorsId": 200, "value": 35.5}]

        def get_response_batches(self, endpoint):
            if endpoint == "/locations":
                record_count = 2
                page = 3
            else:
                record_count = 1
                page = 1 if endpoint.endswith("/sensors") else 2
            return [
                {
                    "binding_status": "bound_to_exact_http_response",
                    "response_received_at_utc": f"2026-12-10T10:0{page}:00Z",
                    "response_body_sha256": str(page) * 64,
                    "response_body_bytes": 100 + page,
                    "record_start": 0,
                    "record_end": record_count,
                }
            ]

    monkeypatch.setattr(
        openaq_pipeline,
        "normalize_openaq_measurement",
        lambda measurement, location, sensor, governorate=None: {
            "source": "openaq",
            "data": {"value": measurement["value"]},
        },
    )

    monkeypatch.setattr(openaq_pipeline, "get_validation_errors", lambda record: [])

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        PartiallyFailingClient(), [failed_location, successful_location]
    )

    assert len(valid) == 1
    assert len(rejected) == 1

    assert valid[0]["data"]["value"] == 35.5

    assert "Location processing failed" in (rejected[0]["errors"][0])


def test_source_batch_reference_is_stable_across_airflow_task_retries(
    monkeypatch, location, sensor
):
    client = FakeOpenAQClient(
        sensors={100: [sensor]},
        measurements={100: [{"sensorsId": 200, "value": 35.5}]},
    )
    monkeypatch.setattr(
        openaq_pipeline,
        "normalize_openaq_measurement",
        lambda measurement, location, sensor, governorate=None: {
            "source": "openaq",
            "metadata": {},
            "data": {"value": measurement["value"]},
        },
    )
    monkeypatch.setattr(openaq_pipeline, "get_validation_errors", lambda record: [])

    first, _ = openaq_pipeline.fetch_normalized_latest_records(
        client, [location], "eaqi_local_ingestion:scheduled__2026-12-08T10:00:00+00:00"
    )
    retry, _ = openaq_pipeline.fetch_normalized_latest_records(
        client, [location], "eaqi_local_ingestion:scheduled__2026-12-08T10:00:00+00:00"
    )
    next_run, _ = openaq_pipeline.fetch_normalized_latest_records(
        client, [location], "eaqi_local_ingestion:scheduled__2026-12-08T11:00:00+00:00"
    )

    first_metadata = first[0]["metadata"]
    retry_metadata = retry[0]["metadata"]
    next_metadata = next_run[0]["metadata"]
    assert first_metadata["source_batch_ref"] == retry_metadata["source_batch_ref"]
    assert first_metadata["source_batch_ref"] != next_metadata["source_batch_ref"]
    assert first_metadata["source_envelope_version"] == "1.0"
    assert len(first_metadata["response_content_sha256"]) == 64


def test_source_envelope_covers_sensor_catalogue_and_pagination_scope(
    monkeypatch, location, sensor
):
    client = FakeOpenAQClient(
        sensors={100: [sensor]},
        measurements={100: [{"sensorsId": 200, "value": 35.5}]},
    )
    client.limit = 500
    monkeypatch.setattr(
        openaq_pipeline,
        "normalize_openaq_measurement",
        lambda measurement, location, sensor, governorate=None: {
            "source": "openaq",
            "metadata": {},
            "data": {"value": measurement["value"]},
        },
    )
    monkeypatch.setattr(openaq_pipeline, "get_validation_errors", lambda record: [])

    run_ref = "eaqi_local_ingestion:scheduled__2026-12-08T10:00:00+00:00"
    first, _ = openaq_pipeline.fetch_normalized_latest_records(
        client, [location], run_ref
    )
    first_metadata = first[0]["metadata"]
    first_envelope = json.loads(first_metadata["source_envelope_json"])

    assert first_envelope["request_parameters"]["page_size"] == 500
    assert first_envelope["request_parameters"]["pagination"] == "all_pages"
    assert first_envelope["request_parameters"]["sensor_metadata_endpoint"] == (
        "/locations/100/sensors"
    )
    assert first_metadata["response_content_sha256"] == response_sha256(
        {
            "location": location,
            "sensors": [sensor],
            "measurements": [{"sensorsId": 200, "value": 35.5}],
        }
    )

    # A sensor definition correction changes the provenance digest while
    # remaining within the same retry-stable extraction batch reference.
    client.sensors[100][0]["parameter"]["units"] = "mg/m³"
    changed, _ = openaq_pipeline.fetch_normalized_latest_records(
        client, [location], run_ref
    )
    changed_metadata = changed[0]["metadata"]

    assert changed_metadata["source_batch_ref"] == first_metadata["source_batch_ref"]
    assert (
        changed_metadata["response_content_sha256"]
        != (first_metadata["response_content_sha256"])
    )


def test_pipeline_persists_exact_measurement_and_sensor_response_lineage(
    monkeypatch, location, sensor
):
    client = FakeOpenAQClient(
        sensors={100: [sensor]},
        measurements={100: [{"sensorsId": 200, "value": 35.5}]},
    )
    client.response_batches = {
        "/locations/100/sensors": [
            {
                "binding_status": "bound_to_exact_http_response",
                "response_received_at_utc": "2026-12-10T10:00:00Z",
                "response_body_sha256": "a" * 64,
                "response_body_bytes": 120,
                "endpoint": "/locations/100/sensors",
                "record_start": 0,
                "record_end": 1,
            }
        ],
        "/locations/100/latest": [
            {
                "binding_status": "bound_to_exact_http_response",
                "response_received_at_utc": "2026-12-10T10:01:00Z",
                "response_body_sha256": "b" * 64,
                "response_body_bytes": 240,
                "endpoint": "/locations/100/latest",
                "record_start": 0,
                "record_end": 1,
            }
        ],
    }
    monkeypatch.setattr(
        openaq_pipeline,
        "normalize_openaq_measurement",
        lambda measurement, location, sensor, governorate=None: {
            "source": "openaq",
            "metadata": {},
            "data": {"value": measurement["value"]},
        },
    )
    monkeypatch.setattr(openaq_pipeline, "get_validation_errors", lambda record: [])

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        client, [location], extraction_run_ref="test-openaq-run"
    )

    assert not rejected
    metadata = valid[0]["metadata"]
    assert metadata["http_response_body_sha256"] == "b" * 64
    assert metadata["http_response_received_at_utc"] == "2026-12-10T10:01:00Z"
    assert metadata["provider_availability_verified"] == "False"
    lineage = json.loads(metadata["source_response_lineage_json"])
    assert lineage["measurement_response"]["response_body_sha256"] == "b" * 64
    assert lineage["sensor_metadata_responses"][0]["response_body_sha256"] == "a" * 64
    assert lineage["availability_status"] == (
        "retrieval_observed_provider_availability_unverified"
    )


def test_pipeline_rejects_measurements_without_exact_http_response_metadata(
    monkeypatch, location, sensor
):
    client = FakeOpenAQClient(
        sensors={100: [sensor]},
        measurements={100: [{"sensorsId": 200, "value": 35.5}]},
    )
    client.response_batches = {
        "/locations/100/sensors": [
            {
                "binding_status": "bound_to_exact_http_response",
                "response_received_at_utc": "2026-12-10T10:00:00Z",
                "response_body_sha256": "a" * 64,
                "record_start": 0,
                "record_end": 1,
            }
        ],
        "/locations/100/latest": [],
    }
    monkeypatch.setattr(
        openaq_pipeline,
        "normalize_openaq_measurement",
        lambda **kwargs: pytest.fail(
            "normalization must not run without response lineage"
        ),
    )

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        client, [location], extraction_run_ref="missing-response-test"
    )

    assert valid == []
    assert len(rejected) == 1
    assert "exact HTTP response lineage" in rejected[0]["errors"][0]


def test_response_batch_coverage_rejects_overlaps_and_timezone_naive_timestamps():
    valid = {
        "binding_status": "bound_to_exact_http_response",
        "response_received_at_utc": "2026-12-10T10:00:00Z",
        "response_body_sha256": "a" * 64,
        "record_start": 0,
        "record_end": 2,
    }
    assert openaq_pipeline._response_batches_cover_records([valid], 2)
    overlap = [valid, {**valid, "record_start": 1, "record_end": 2}]
    assert not openaq_pipeline._response_batches_cover_records(overlap, 2)
    naive = {**valid, "response_received_at_utc": "2026-12-10T10:00:00"}
    assert not openaq_pipeline._response_batches_cover_records([naive], 2)


def test_pipeline_adds_non_mutating_coordinate_axis_anomaly_metadata(
    monkeypatch,
    sensor,
):
    location = {
        "id": 352828,
        "name": "Cairo",
        "coordinates": {
            "latitude": 31.23378,
            "longitude": 30.04102,
        },
    }
    client = FakeOpenAQClient(
        sensors={352828: [sensor]},
        measurements={352828: [{"sensorsId": sensor["id"], "value": 24.5}]},
    )

    def fake_normalizer(measurement, location, sensor, governorate=None):
        return {
            "source": "openaq",
            "latitude": location["coordinates"]["latitude"],
            "longitude": location["coordinates"]["longitude"],
            "governorate": governorate,
            "metadata": {},
            "data": {"pollutant": "pm25", "value": measurement["value"]},
        }

    monkeypatch.setattr(
        openaq_pipeline, "normalize_openaq_measurement", fake_normalizer
    )
    monkeypatch.setattr(openaq_pipeline, "get_validation_errors", lambda record: [])

    valid, rejected = openaq_pipeline.fetch_normalized_latest_records(
        client, [location], extraction_run_ref="coordinate-qa-test"
    )

    assert rejected == []
    assert len(valid) == 1
    record = valid[0]
    assert record["governorate"] == "Cairo"
    assert record["latitude"] == 31.23378
    assert record["longitude"] == 30.04102
    metadata = record["metadata"]
    assert metadata["location_coordinate_qa_status"] == (
        "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
    )
    assert metadata["location_coordinate_axis_swap_suspected"] == "True"
    assert float(metadata["location_coordinate_label_distance_km"]) > 80
    assert float(metadata["location_coordinate_reversed_label_distance_km"]) < 2
    assert metadata["provider_availability_verified"] == "False"
