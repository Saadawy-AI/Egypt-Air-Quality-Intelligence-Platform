from pathlib import Path

module = Path("07_Machine_Learning/Evaluation/openaq_station_label_gate.py")
source = module.read_text(encoding="utf-8")
source = source.replace(
    '    checks["response_retrieval_timestamp_present"] = (\n'
    '        _utc_datetime(evidence.get("response_received_at_utc")) is not None\n'
    "    )",
    '    retrieval_time = _utc_datetime(evidence.get("response_received_at_utc"))\n'
    '    checks["response_retrieval_timestamp_present"] = retrieval_time is not None\n'
    '    checks["retrieval_not_before_event"] = (\n'
    "        retrieval_time is not None\n"
    "        and event_time is not None\n"
    "        and retrieval_time >= event_time\n"
    "    )\n"
    "    def _catalogue_response_set_is_bound(key: str) -> bool:\n"
    "        descriptors = evidence.get(key)\n"
    "        if not isinstance(descriptors, list) or not descriptors:\n"
    "            return False\n"
    "        for descriptor in descriptors:\n"
    "            if not isinstance(descriptor, dict):\n"
    "                return False\n"
    '            if descriptor.get("binding_status") != "bound_to_exact_http_response":\n'
    "                return False\n"
    '            if not _is_sha256(descriptor.get("response_body_sha256")):\n'
    "                return False\n"
    '            if not 200 <= int(descriptor.get("http_status") or 0) < 300:\n'
    "                return False\n"
    '            if _utc_datetime(descriptor.get("response_received_at_utc")) is None:\n'
    "                return False\n"
    "        return True\n"
    '    checks["sensor_catalogue_exact_response_lineage"] = _catalogue_response_set_is_bound(\n'
    '        "sensor_catalogue_response_descriptors"\n'
    "    )\n"
    '    checks["location_catalogue_exact_response_lineage"] = _catalogue_response_set_is_bound(\n'
    '        "location_catalogue_response_descriptors"\n'
    "    )",
)
module.write_text(source, encoding="utf-8")
print(
    "Added response-bound sensor/location catalogue lineage and event-vs-retrieval timestamp consistency to station label gate."
)
