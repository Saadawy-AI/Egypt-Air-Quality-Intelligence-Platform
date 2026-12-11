"""Append a regression test that historical backfill does not silently swap coordinates."""

from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / "testing/unit/ingestion/test_backfill_openaq_lineage.py"
text = target.read_text(encoding="utf-8")
marker = "def test_historical_backfill_flags_potential_coordinate_axis_swap_without_rewriting_values():"
if marker in text:
    raise RuntimeError("Backfill coordinate QA test already exists.")

addition = """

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
    assert float(record["metadata"]["location_coordinate_reversed_label_distance_km"]) < 2
"""
target.write_text(text.rstrip() + addition + "\n", encoding="utf-8")
print({"status": "OPENAQ_BACKFILL_COORDINATE_QA_TEST_ADDED", "path": str(target)})
