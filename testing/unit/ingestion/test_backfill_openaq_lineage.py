from ingestion import backfill_openaq


class FakeHistoricalOpenAQClient:
    limit = 1000

    def __init__(self):
        self.measurement_value = 18.5
        self.location = {
            "id": 100,
            "name": "Cairo",
            "coordinates": {"latitude": 30.04, "longitude": 31.23},
        }
        self.sensor = {
            "id": 123,
            "name": "Cairo PM2.5",
            "parameter": {"id": 2, "name": "pm25", "units": "µg/m³"},
            "datetimeFirst": {"utc": "2026-11-20T10:00:00Z"},
            "datetimeLast": {"utc": "2026-11-20T10:00:00Z"},
        }

    def get_all_egypt_locations(self):
        return [self.location]

    def get_sensors(self, location_id):
        assert location_id == 100
        return [self.sensor]

    def get_hourly_measurements(self, sensor_id, date_from, date_to):
        assert sensor_id == 123
        return [
            {
                "value": self.measurement_value,
                "period": {"datetimeFrom": {"utc": date_from}},
            }
        ]


def test_historical_backfill_attaches_retry_stable_source_envelope(monkeypatch):
    client = FakeHistoricalOpenAQClient()

    monkeypatch.setattr(
        backfill_openaq,
        "normalize_openaq_measurement",
        lambda measurement, location, sensor, governorate=None: {
            "source": "openaq",
            "timestamp": "2026-11-20T10:00:00Z",
            "metadata": {},
            "data": {"value": measurement["value"]},
        },
    )
    monkeypatch.setattr(backfill_openaq, "get_validation_errors", lambda record: [])

    run_ref = "historical-backfill:run-001"
    first, _, _ = backfill_openaq.collect_historical_pm25(
        client, extraction_run_ref=run_ref
    )
    first_metadata = first[0]["metadata"]

    assert first_metadata["retrieval_mode"] == "historical"
    assert first_metadata["source_envelope_version"] == "1.0"
    assert first_metadata["source_batch_ref"]
    assert first_metadata["extraction_run_ref"] == run_ref
    assert len(first_metadata["response_content_sha256"]) == 64
    assert '"page_size":1000' in first_metadata["source_envelope_json"]
    assert '"pagination":"all_pages"' in first_metadata["source_envelope_json"]

    # A retry in the same extraction scope reuses the batch ref, while a
    # changed provider response is visible through the response digest.
    client.measurement_value = 19.0
    retry, _, _ = backfill_openaq.collect_historical_pm25(
        client, extraction_run_ref=run_ref
    )
    retry_metadata = retry[0]["metadata"]

    assert retry_metadata["source_batch_ref"] == first_metadata["source_batch_ref"]
    assert (
        retry_metadata["response_content_sha256"]
        != (first_metadata["response_content_sha256"])
    )


def test_historical_backfill_flags_potential_coordinate_axis_swap_without_rewriting_values(
    monkeypatch,
):
    client = FakeHistoricalOpenAQClient()
    client.location["coordinates"] = {
        "latitude": 31.23378,
        "longitude": 30.04102,
    }

    def fake_normalizer(measurement, location, sensor, governorate=None):
        return {
            "source": "openaq",
            "timestamp": "2026-11-20T10:00:00Z",
            "latitude": location["coordinates"]["latitude"],
            "longitude": location["coordinates"]["longitude"],
            "governorate": governorate,
            "metadata": {},
            "data": {"value": measurement["value"]},
        }

    monkeypatch.setattr(
        backfill_openaq, "normalize_openaq_measurement", fake_normalizer
    )
    monkeypatch.setattr(backfill_openaq, "get_validation_errors", lambda record: [])

    records, _, _ = backfill_openaq.collect_historical_pm25(
        client, extraction_run_ref="historical-backfill:coordinate-qa"
    )

    assert len(records) == 1
    record = records[0]
    assert record["latitude"] == 31.23378
    assert record["longitude"] == 30.04102
    assert record["metadata"]["location_coordinate_qa_status"] == (
        "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
    )
    assert record["metadata"]["location_coordinate_axis_swap_suspected"] == "True"
    assert float(record["metadata"]["location_coordinate_label_distance_km"]) > 80
    assert (
        float(record["metadata"]["location_coordinate_reversed_label_distance_km"]) < 2
    )
