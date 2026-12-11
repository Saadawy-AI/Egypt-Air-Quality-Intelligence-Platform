"""Restore the OpenAQ response-lineage pipeline extensions and add coordinate QA metadata."""

from __future__ import annotations

from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
TARGET = ROOT / "02_Data_Ingestion/Collectors/ingestion/openaq/pipeline.py"
text = TARGET.read_text(encoding="utf-8")

# Imports and helper: validate that every returned record is covered by exactly
# one successful, timezone-aware, SHA-256-bound HTTP response descriptor.
text = text.replace(
    "import json\nfrom math import asin, cos, radians, sin, sqrt\n",
    "import json\nimport re\nfrom datetime import datetime\nfrom math import asin, cos, radians, sin, sqrt\n",
    1,
)
text = text.replace(
    "from ingestion.utils.logger import get_logger\n",
    "from ingestion.utils.logger import get_logger\n"
    "from ingestion.utils.openaq_coordinate_quality import (\n"
    "    assess_openaq_location_coordinates,\n"
    ")\n",
    1,
)
anchor = 'logger = get_logger("OpenAQPipeline")\n\n\n'
helper = '''logger = get_logger("OpenAQPipeline")


def _response_batches_cover_records(response_batches, record_count):
    """Fail closed unless each API record is covered by one valid response page."""
    if not isinstance(response_batches, list) or not response_batches:
        return False
    coverage = [0] * record_count
    for item in response_batches:
        if not isinstance(item, dict):
            return False
        if item.get("binding_status") != "bound_to_exact_http_response":
            return False
        received_at = item.get("response_received_at_utc")
        digest = item.get("response_body_sha256")
        if not isinstance(received_at, str):
            return False
        try:
            parsed_received_at = datetime.fromisoformat(
                received_at.strip().replace("Z", "+00:00")
            )
        except ValueError:
            return False
        if parsed_received_at.tzinfo is None or parsed_received_at.utcoffset() is None:
            return False
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            return False
        status = item.get("http_status")
        if status is not None and (
            isinstance(status, bool) or not isinstance(status, int)
            or not 200 <= status < 300
        ):
            return False
        start = item.get("record_start")
        end = item.get("record_end")
        if (
            isinstance(start, bool) or not isinstance(start, int)
            or isinstance(end, bool) or not isinstance(end, int)
            or start < 0 or end < start or end > record_count
        ):
            return False
        for index in range(start, end):
            coverage[index] += 1
    return all(count == 1 for count in coverage)


'''
if anchor not in text:
    raise RuntimeError("Could not find logger anchor in OpenAQ pipeline.")
text = text.replace(anchor, helper, 1)

# The source response descriptors are indexed by record offsets in each paginated endpoint.
text = text.replace(
    "    for location in locations:\n",
    "    for location_index, location in enumerate(locations):\n",
    1,
)
text = text.replace(
    "            governorate = _governorate_for_location(location)\n",
    "            governorate = _governorate_for_location(location)\n"
    "            coordinate_quality = assess_openaq_location_coordinates(\n"
    "                location, governorate\n"
    "            )\n",
    1,
)
text = text.replace(
    "            sensor_map = {\n"
    '                sensor.get("id"): sensor\n'
    "                for sensor in sensors\n"
    '                if sensor.get("id") is not None\n'
    "            }\n",
    "            sensor_map = {\n"
    '                sensor.get("id"): sensor\n'
    "                for sensor in sensors\n"
    '                if sensor.get("id") is not None\n'
    "            }\n"
    "            sensor_index_by_id = {\n"
    '                sensor.get("id"): index\n'
    "                for index, sensor in enumerate(sensors)\n"
    '                if sensor.get("id") is not None\n'
    "            }\n",
    1,
)

old_endpoint = (
    '            endpoint = f"/locations/{location_id}/latest"\n'
    "            # The normalized measurement depends on both the latest-measurement\n"
)
new_endpoint = (
    '            endpoint = f"/locations/{location_id}/latest"\n'
    '            response_batch_reader = getattr(client, "get_response_batches", None)\n'
    "            sensor_response_batches = (\n"
    '                response_batch_reader(f"/locations/{location_id}/sensors")\n'
    "                if callable(response_batch_reader) else []\n"
    "            )\n"
    "            measurement_response_batches = (\n"
    "                response_batch_reader(endpoint)\n"
    "                if callable(response_batch_reader) else []\n"
    "            )\n"
    "            if not _response_batches_cover_records(\n"
    "                sensor_response_batches, len(sensors)\n"
    "            ) or not _response_batches_cover_records(\n"
    "                measurement_response_batches, len(measurements)\n"
    "            ):\n"
    "                rejected_records.append({\n"
    '                    "location": location,\n'
    '                    "errors": [\n'
    '                        "Missing, incomplete, or invalid exact HTTP response lineage "\n'
    '                        "for OpenAQ sensor/measurement pages"\n'
    "                    ],\n"
    "                })\n"
    "                continue\n"
    "            all_location_response_batches = (\n"
    '                response_batch_reader("/locations")\n'
    "                if callable(response_batch_reader) else []\n"
    "            )\n"
    "            if not _response_batches_cover_records(\n"
    "                all_location_response_batches, len(locations)\n"
    "            ):\n"
    "                rejected_records.append({\n"
    '                    "location": location,\n'
    '                    "errors": [\n'
    '                        "Missing, incomplete, or invalid exact HTTP response lineage "\n'
    '                        "for OpenAQ location metadata pages"\n'
    "                    ],\n"
    "                })\n"
    "                continue\n"
    "            location_response = next(\n"
    "                (\n"
    "                    item for item in all_location_response_batches\n"
    '                    if item.get("record_start", 0) <= location_index\n'
    '                    < item.get("record_end", 0)\n'
    "                ),\n"
    "                None,\n"
    "            )\n"
    "            measurement_retrieval_times = [\n"
    '                item.get("response_received_at_utc")\n'
    "                for item in measurement_response_batches\n"
    '                if item.get("response_received_at_utc")\n'
    "            ]\n"
    "            retrieved_at = (\n"
    "                datetime.fromisoformat(\n"
    '                    max(measurement_retrieval_times).replace("Z", "+00:00")\n'
    "                )\n"
    "                if measurement_retrieval_times else None\n"
    "            )\n"
    "            # The normalized measurement depends on both the latest-measurement\n"
)
if old_endpoint not in text:
    raise RuntimeError("Could not find endpoint/source-batch insertion anchor.")
text = text.replace(old_endpoint, new_endpoint, 1)

old_batch = "                response_payload=measurements,\n            )"
new_batch = (
    "                response_payload=measurements,\n"
    "                retrieved_at_utc=retrieved_at,\n"
    "            )"
)
if old_batch not in text:
    raise RuntimeError("Could not find source-batch metadata call.")
text = text.replace(old_batch, new_batch, 1)

text = text.replace(
    "            for measurement in measurements:\n",
    "            for measurement_index, measurement in enumerate(measurements):\n",
    1,
)

old_record = (
    "                    record = normalize_openaq_measurement(\n"
    "                        measurement=measurement,\n"
    "                        location=location,\n"
    "                        sensor=sensor,\n"
    "                        governorate=governorate,\n"
    "                    )\n"
    '                    record.setdefault("metadata", {}).update({\n'
    "                        key: json.dumps(value, ensure_ascii=False, sort_keys=True)\n"
    "                        if isinstance(value, (dict, list))\n"
    "                        else str(value)\n"
    "                        for key, value in {**batch_metadata, **envelope_metadata}.items()\n"
    "                        if value is not None\n"
    "                    })"
)
new_record = (
    "                    record = normalize_openaq_measurement(\n"
    "                        measurement=measurement,\n"
    "                        location=location,\n"
    "                        sensor=sensor,\n"
    "                        governorate=governorate,\n"
    "                    )\n"
    "                    measurement_response = next(\n"
    "                        (\n"
    "                            item for item in measurement_response_batches\n"
    '                            if item.get("record_start", 0) <= measurement_index\n'
    '                            < item.get("record_end", 0)\n'
    "                        ),\n"
    "                        None,\n"
    "                    )\n"
    "                    sensor_index = sensor_index_by_id.get(sensor_id)\n"
    "                    sensor_response = next(\n"
    "                        (\n"
    "                            item for item in sensor_response_batches\n"
    "                            if sensor_index is not None\n"
    '                            and item.get("record_start", 0) <= sensor_index\n'
    '                            < item.get("record_end", 0)\n'
    "                        ),\n"
    "                        None,\n"
    "                    )\n"
    "                    response_lineage = {\n"
    '                        "schema_version": "1.0",\n'
    '                        "measurement_response": measurement_response,\n'
    '                        "sensor_metadata_responses": [sensor_response] if sensor_response else [],\n'
    '                        "location_metadata_responses": [location_response] if location_response else [],\n'
    '                        "provider_availability_verified": False,\n'
    '                        "availability_status": (\n'
    '                            "retrieval_observed_provider_availability_unverified"\n'
    '                            if measurement_response else "exact_measurement_response_evidence_missing"\n'
    "                        ),\n"
    "                    }\n"
    "                    if measurement_response:\n"
    '                        response_lineage["retrieved_at_utc"] = (\n'
    '                            measurement_response.get("response_received_at_utc")\n'
    "                        )\n"
    '                        response_lineage["raw_response_body_sha256"] = (\n'
    '                            measurement_response.get("response_body_sha256")\n'
    "                        )\n"
    '                    record.setdefault("metadata", {}).update({\n'
    "                        key: json.dumps(value, ensure_ascii=False, sort_keys=True)\n"
    "                        if isinstance(value, (dict, list))\n"
    "                        else str(value)\n"
    "                        for key, value in {\n"
    "                            **batch_metadata,\n"
    "                            **envelope_metadata,\n"
    '                            "source_response_lineage_json": response_lineage,\n'
    '                            "provider_availability_verified": False,\n'
    '                            "http_response_body_sha256": (\n'
    '                                measurement_response.get("response_body_sha256")\n'
    "                                if measurement_response else None\n"
    "                            ),\n"
    '                            "http_response_received_at_utc": (\n'
    '                                measurement_response.get("response_received_at_utc")\n'
    "                                if measurement_response else None\n"
    "                            ),\n"
    '                            "location_coordinate_qa_json": coordinate_quality,\n'
    '                            "location_coordinate_qa_status": coordinate_quality["status"],\n'
    '                            "location_coordinate_axis_swap_suspected": (\n'
    '                                coordinate_quality["status"] == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"\n'
    "                            ),\n"
    '                            "location_coordinate_label_distance_km": (\n'
    '                                coordinate_quality["declared_governorate_centroid_distance_km"]\n'
    "                            ),\n"
    '                            "location_coordinate_reversed_label_distance_km": (\n'
    '                                coordinate_quality["reversed_axis_declared_centroid_distance_km"]\n'
    "                            ),\n"
    "                        }.items()\n"
    "                        if value is not None\n"
    "                    })"
)
if old_record not in text:
    raise RuntimeError("Could not find the measurement normalization/metadata block.")
text = text.replace(old_record, new_record, 1)

TARGET.write_text(text, encoding="utf-8")
print(
    {
        "status": "OPENAQ_PIPELINE_LINEAGE_AND_COORDINATE_QA_RESTORED",
        "path": str(TARGET),
    }
)
