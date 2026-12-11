from pathlib import Path

module = Path("07_Machine_Learning/Evaluation/openaq_station_label_gate.py")
source = module.read_text(encoding="utf-8")
source = source.replace(
    '    retrieval_time = _utc_datetime(evidence.get("response_received_at_utc"))',
    '    event_time = _utc_datetime(evidence.get("valid_time_utc"))\n'
    '    retrieval_time = _utc_datetime(evidence.get("response_received_at_utc"))',
    1,
)
source = source.replace(
    '            if not 200 <= int(descriptor.get("http_status") or 0) < 300:\n'
    "                return False",
    "            try:\n"
    '                http_status = int(descriptor.get("http_status") or 0)\n'
    "            except (TypeError, ValueError):\n"
    "                return False\n"
    "            if not 200 <= http_status < 300:\n"
    "                return False",
    1,
)
module.write_text(source, encoding="utf-8")

tests = Path("tests/unit/ml/test_openaq_station_label_gate.py")
source = tests.read_text(encoding="utf-8")
source = source.replace(
    '        "response_received_at_utc": "2026-12-10T14:04:00Z",',
    '        "response_received_at_utc": "2026-12-10T14:04:00Z",\n'
    '        "sensor_catalogue_response_descriptors": [{\n'
    '            "binding_status": "bound_to_exact_http_response",\n'
    '            "response_body_sha256": "c" * 64,\n'
    '            "http_status": 200,\n'
    '            "response_received_at_utc": "2026-12-10T14:03:59Z",\n'
    "        }],\n"
    '        "location_catalogue_response_descriptors": [{\n'
    '            "binding_status": "bound_to_exact_http_response",\n'
    '            "response_body_sha256": "d" * 64,\n'
    '            "http_status": 200,\n'
    '            "response_received_at_utc": "2026-12-10T14:03:58Z",\n'
    "        }],",
    1,
)
source += """


def test_sensor_and_location_catalogue_responses_must_be_exactly_bound():
    evidence = approved_evidence()
    evidence["sensor_catalogue_response_descriptors"] = []

    result = evaluate_openaq_station_label_evidence(evidence)

    assert not result["candidate_label_eligible"]
    assert "sensor_catalogue_exact_response_lineage" in result["blocking_requirements"]


def test_retrieval_cannot_precede_event_time():
    evidence = approved_evidence()
    evidence["response_received_at_utc"] = "2026-12-10T12:59:59Z"

    result = evaluate_openaq_station_label_evidence(evidence)

    assert not result["candidate_label_eligible"]
    assert "retrieval_not_before_event" in result["blocking_requirements"]
"""
tests.write_text(source, encoding="utf-8")
print(
    "Fixed event timestamp binding order and expanded gate tests for catalogue lineage."
)
