"""Append a regression test for non-mutating OpenAQ location coordinate QA."""

from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / "testing/unit/ingestion/test_openaq_pipeline.py"
text = target.read_text(encoding="utf-8")
marker = "def test_pipeline_adds_non_mutating_coordinate_axis_anomaly_metadata():"
if marker in text:
    raise RuntimeError("Coordinate QA regression test already exists.")

addition = """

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
        measurements={
            352828: [{"sensorsId": sensor["id"], "value": 24.5}]
        },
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
"""
target.write_text(text.rstrip() + addition + "\\n", encoding="utf-8")
print({"status": "OPENAQ_COORDINATE_QA_PIPELINE_TEST_ADDED", "path": str(target)})
