"""Apply non-mutating centroid anomaly metadata to OpenAQ historical backfill records."""

from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / "02_Data_Ingestion/Collectors/ingestion/backfill_openaq.py"
text = target.read_text(encoding="utf-8")

old_import = "from ingestion.utils.logger import get_logger\n"
new_import = (
    old_import
    + "from ingestion.utils.openaq_coordinate_quality import (\n"
    + "    assess_openaq_location_coordinates,\n"
    + ")\n"
)
if old_import not in text:
    raise RuntimeError("Backfill logger import not found.")
text = text.replace(old_import, new_import, 1)

old_governorate = "        governorate = _governorate_for_location(location)\n"
new_governorate = (
    old_governorate
    + "        coordinate_quality = assess_openaq_location_coordinates(\n"
    + "            location, governorate\n"
    + "        )\n"
)
if old_governorate not in text:
    raise RuntimeError("Backfill governorate resolution not found.")
text = text.replace(old_governorate, new_governorate, 1)

old_metadata = (
    '                    record["metadata"].update(envelope_metadata)\n'
    "                    records.append(record)"
)
new_metadata = (
    '                    record["metadata"].update(envelope_metadata)\n'
    '                    record["metadata"].update({\n'
    '                        "location_coordinate_qa_json": json.dumps(\n'
    "                            coordinate_quality, ensure_ascii=False, sort_keys=True\n"
    "                        ),\n"
    '                        "location_coordinate_qa_status": coordinate_quality["status"],\n'
    '                        "location_coordinate_axis_swap_suspected": str(\n'
    '                            coordinate_quality["status"] == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"\n'
    "                        ),\n"
    '                        "location_coordinate_label_distance_km": str(\n'
    '                            coordinate_quality["declared_governorate_centroid_distance_km"]\n'
    '                        ) if coordinate_quality["declared_governorate_centroid_distance_km"] is not None else "",\n'
    '                        "location_coordinate_reversed_label_distance_km": str(\n'
    '                            coordinate_quality["reversed_axis_declared_centroid_distance_km"]\n'
    '                        ) if coordinate_quality["reversed_axis_declared_centroid_distance_km"] is not None else "",\n'
    "                    })\n"
    "                    records.append(record)"
)
if old_metadata not in text:
    raise RuntimeError("Backfill metadata attachment block not found.")
text = text.replace(old_metadata, new_metadata, 1)

target.write_text(text, encoding="utf-8")
print({"status": "OPENAQ_BACKFILL_COORDINATE_QA_ADDED", "path": str(target)})
