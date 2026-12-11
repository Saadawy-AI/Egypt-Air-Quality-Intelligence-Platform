"""Add a non-promoting reversed-axis diagnostic to the CAPMAS spatial audit."""

from pathlib import Path

target = (
    Path(__file__).resolve().parents[1]
    / "scripts/audit_openaq_v8_capmas_point_in_polygon.py"
)
text = target.read_text(encoding="utf-8")

old = (
    "        result = point_in_capmas_governorates(\n"
    '            record.get("longitude"), record.get("latitude"), governorates\n'
    "        )\n"
    '        polygon_names = [item["governorate_name"] for item in result["matches"]]\n'
    '        metadata_governorate = str(record.get("governorate") or "")\n'
    "        metadata_match = (\n"
    "            normalize_governorate_name(metadata_governorate)\n"
    "            == normalize_governorate_name(polygon_names[0])\n"
    "            if len(polygon_names) == 1 else False\n"
    "        )"
)
new = (
    "        result = point_in_capmas_governorates(\n"
    '            record.get("longitude"), record.get("latitude"), governorates\n'
    "        )\n"
    "        # Diagnostic only: test the reversed axis order without replacing source coordinates.\n"
    "        swapped_result = point_in_capmas_governorates(\n"
    '            record.get("latitude"), record.get("longitude"), governorates\n'
    "        )\n"
    '        polygon_names = [item["governorate_name"] for item in result["matches"]]\n'
    '        swapped_polygon_names = [item["governorate_name"] for item in swapped_result["matches"]]\n'
    '        metadata_governorate = str(record.get("governorate") or "")\n'
    "        metadata_match = (\n"
    "            normalize_governorate_name(metadata_governorate)\n"
    "            == normalize_governorate_name(polygon_names[0])\n"
    "            if len(polygon_names) == 1 else False\n"
    "        )\n"
    "        swapped_metadata_match = (\n"
    "            normalize_governorate_name(metadata_governorate)\n"
    "            == normalize_governorate_name(swapped_polygon_names[0])\n"
    "            if len(swapped_polygon_names) == 1 else False\n"
    "        )\n"
    '        if result["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH" and metadata_match:\n'
    '            axis_order_diagnostic = "ORIGINAL_AXIS_ORDER_MATCHES_METADATA"\n'
    '        elif swapped_result["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH" and swapped_metadata_match:\n'
    '            axis_order_diagnostic = "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"\n'
    "        else:\n"
    '            axis_order_diagnostic = "UNRESOLVED_ORIGINAL_AND_REVERSED_AXIS_CHECKS"'
)
if old not in text:
    raise RuntimeError("Original spatial-match calculation block not found.")
text = text.replace(old, new, 1)

old = '            "pipeline_governorate_matches_capmas": metadata_match,\n'
new = (
    '            "pipeline_governorate_matches_capmas": metadata_match,\n'
    '            "reversed_axis_capmas_match_status": swapped_result["match_status"],\n'
    '            "reversed_axis_capmas_governorate": (\n'
    "                swapped_polygon_names[0] if len(swapped_polygon_names) == 1 else None\n"
    "            ),\n"
    '            "reversed_axis_governorate_matches_metadata": swapped_metadata_match,\n'
    '            "axis_order_diagnostic": axis_order_diagnostic,\n'
)
if old not in text:
    raise RuntimeError("CSV output point not found.")
text = text.replace(old, new, 1)

old = (
    '        "pipeline_governorate_polygon_mismatches": int(\n'
    '            ((frame["capmas_match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH")\n'
    '             & ~frame["pipeline_governorate_matches_capmas"]).sum()\n'
    "        ),"
)
new = old + (
    "\n"
    '        "potential_latitude_longitude_axis_swap_events": int(\n'
    '            frame["axis_order_diagnostic"].eq("POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP").sum()\n'
    "        ),"
)
if old not in text:
    raise RuntimeError("Summary mismatch count not found.")
text = text.replace(old, new, 1)

old_header = '        "| Location | Sensor | Pollutant | Coordinates (lon, lat) | Pipeline governorate | CAPMAS match | Match count | Name agreement | Decision |",'
new_header = '        "| Location | Sensor | Pollutant | Coordinates (lon, lat) | Pipeline governorate | CAPMAS match | Reversed-axis match | Axis diagnostic | Decision |",'
if old_header not in text:
    raise RuntimeError("Event-level report header not found.")
text = text.replace(old_header, new_header, 1)

old_separator = '        "|---|---|---|---|---|---|---:|---|---|",'
new_separator = '        "|---|---|---|---|---|---|---|---|---|",'
if old_separator not in text:
    raise RuntimeError("Event-level table separator not found.")
text = text.replace(old_separator, new_separator, 1)

old_line = (
    "            f\"| {row['capmas_match_count']} | {row['pipeline_governorate_matches_capmas']} \"\n"
    "            f\"| {row['decision']} |\""
)
new_line = (
    "            f\"| {row['reversed_axis_capmas_governorate'] or row['reversed_axis_capmas_match_status']} \"\n"
    "            f\"| {row['axis_order_diagnostic']} | {row['decision']} |\""
)
if old_line not in text:
    raise RuntimeError("Event-level report row formatter not found.")
text = text.replace(old_line, new_line, 1)

old_interp = '        "- If a point falls outside or inside multiple polygons, it remains unresolved; no nearest-centroid fallback is permitted.",'
new_interp = (
    old_interp + "\n"
    '        "- A reversed-axis check is diagnostic only. If swapped coordinate order yields a unique polygon matching the metadata governorate while original order does not, the source coordinate is flagged as a potential axis swap; it is not silently corrected.",'
)
if old_interp not in text:
    raise RuntimeError("Interpretation note not found.")
text = text.replace(old_interp, new_interp, 1)

target.write_text(text, encoding="utf-8")
print({"status": "CAPMAS_AXIS_ORDER_DIAGNOSTIC_ADDED", "path": str(target)})
