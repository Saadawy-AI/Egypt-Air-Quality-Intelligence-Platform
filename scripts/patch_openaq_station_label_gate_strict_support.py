from pathlib import Path

path = Path("07_Machine_Learning/Evaluation/openaq_station_label_gate.py")
source = path.read_text(encoding="utf-8")
source = source.replace(
    "import hashlib\nimport math", "import hashlib\nimport json\nimport math", 1
)
source = source.replace(
    '    comparison_support = evidence.get("comparison_target_support")\n'
    "    station_to_area_approved = (\n"
    '        _truth(evidence.get("station_to_area_representativeness_approved"))\n'
    '        and bool(evidence.get("station_to_area_approval_reference"))\n'
    "    )\n"
    '    checks["spatial_support_compatible"] = (\n'
    '        comparison_support == "station_point"\n'
    "        or (\n"
    '            comparison_support == "governorate_aggregate"\n'
    "            and station_to_area_approved\n"
    "        )\n"
    "    )",
    '    comparison_support = evidence.get("comparison_target_support")\n'
    "    # This gate is intentionally station-point only. Governorate-wide\n"
    "    # support needs a separate multi-station representativeness contract.\n"
    '    checks["spatial_support_compatible"] = comparison_support == "station_point"',
    1,
)
source = source.replace(
    '        "governorate_area_label_eligible": bool(\n'
    '            eligible and comparison_support == "governorate_aggregate" and station_to_area_approved\n'
    "        ),\n"
    '        "evidence_sha256": hashlib.sha256(\n'
    '            repr(sorted(evidence.items())).encode("utf-8")\n'
    "        ).hexdigest(),",
    '        "governorate_area_label_eligible": False,\n'
    '        "evidence_sha256": hashlib.sha256(\n'
    '            json.dumps(evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")\n'
    "        ).hexdigest(),",
    1,
)
path.write_text(source, encoding="utf-8")
print(
    "Station-label gate is restricted to station-point research validation; area promotion is always false."
)
