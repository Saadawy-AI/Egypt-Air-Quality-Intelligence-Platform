"""Prepare v9 Bronze panel builder with an explicit non-correcting OpenAQ coordinate QA layer."""

from __future__ import annotations

from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = root / "scripts/build_multisource_bronze_panels_v8.py"
target = root / "scripts/build_multisource_bronze_panels_v9.py"
text = source.read_text(encoding="utf-8")

replacements = [
    (
        "from ingestion.utils.openaq_response_vintage import (  # noqa: E402\n"
        "    extract_openaq_response_vintage,\n"
        ")\n",
        "from ingestion.utils.openaq_response_vintage import (  # noqa: E402\n"
        "    extract_openaq_response_vintage,\n"
        ")\n"
        "from ingestion.utils.openaq_coordinate_quality import (  # noqa: E402\n"
        "    assess_openaq_location_coordinates,\n"
        ")\n",
    ),
    (
        'OUT = ROOT / "data/processed/ml_multisource_v8"',
        'OUT = ROOT / "data/processed/ml_multisource_v9"',
    ),
    (
        '        ("lineage_complete", pa.bool_()),\n',
        '        ("lineage_complete", pa.bool_()),\n'
        '        ("location_coordinate_qa_status", pa.string()),\n'
        '        ("location_coordinate_qa_json", pa.string()),\n'
        '        ("location_coordinate_qa_source", pa.string()),\n'
        '        ("location_coordinate_axis_swap_suspected", pa.bool_()),\n'
        '        ("location_coordinate_label_distance_km", pa.float64()),\n'
        '        ("location_coordinate_reversed_label_distance_km", pa.float64()),\n',
    ),
]
for old, new in replacements:
    if old not in text:
        raise RuntimeError(
            f"Required v8 Bronze builder fragment not found: {old[:100]!r}"
        )
    text = text.replace(old, new, 1)

old_point = (
    "                            location = (\n"
    '                                payload.get("location")\n'
    '                                if isinstance(payload.get("location"), dict) else {}\n'
    "                            )\n"
)
new_point = (
    old_point
    + "                            coordinate_quality = None\n"
    + "                            coordinate_quality_source = None\n"
    + '                            if expected_source == "openaq":\n'
    + "                                coordinate_quality = assess_openaq_location_coordinates(\n"
    + "                                    {\n"
    + '                                        "coordinates": {\n'
    + '                                            "latitude": payload.get("latitude"),\n'
    + '                                            "longitude": payload.get("longitude"),\n'
    + "                                        }\n"
    + "                                    },\n"
    + '                                    payload.get("governorate"),\n'
    + "                                )\n"
    + "                                coordinate_quality_source = (\n"
    + '                                    "panel_build_centroid_sanity_screen_not_polygon_assignment"\n'
    + "                                )\n"
)
if old_point not in text:
    raise RuntimeError("Could not find location object extraction block.")
text = text.replace(old_point, new_point, 1)

old_record = '                                    "lineage_complete": bool(vintage.get("lineage_complete", False)),\n'
new_record = (
    old_record
    + '                                    "location_coordinate_qa_status": (\n'
    + '                                        coordinate_quality.get("status")\n'
    + "                                        if coordinate_quality else None\n"
    + "                                    ),\n"
    + '                                    "location_coordinate_qa_json": (\n'
    + "                                        json.dumps(coordinate_quality, ensure_ascii=False, sort_keys=True)\n"
    + "                                        if coordinate_quality else None\n"
    + "                                    ),\n"
    + '                                    "location_coordinate_qa_source": coordinate_quality_source,\n'
    + '                                    "location_coordinate_axis_swap_suspected": (\n'
    + '                                        coordinate_quality.get("status") == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"\n'
    + "                                        if coordinate_quality else None\n"
    + "                                    ),\n"
    + '                                    "location_coordinate_label_distance_km": (\n'
    + '                                        coordinate_quality.get("declared_governorate_centroid_distance_km")\n'
    + "                                        if coordinate_quality else None\n"
    + "                                    ),\n"
    + '                                    "location_coordinate_reversed_label_distance_km": (\n'
    + '                                        coordinate_quality.get("reversed_axis_declared_centroid_distance_km")\n'
    + "                                        if coordinate_quality else None\n"
    + "                                    ),\n"
)
if old_record not in text:
    raise RuntimeError("Could not find the Bronze output record lineage fields.")
text = text.replace(old_record, new_record, 1)

target.write_text(text, encoding="utf-8")
print({"status": "V9_COORDINATE_QA_BUILDER_PREPARED", "path": str(target)})
