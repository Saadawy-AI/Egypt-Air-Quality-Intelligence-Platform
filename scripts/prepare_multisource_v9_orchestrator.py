"""Prepare an isolated v9 copy-forward multi-source panel orchestrator."""

from __future__ import annotations

from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = root / "scripts/build_multisource_ml_panels_v8.py"
target = root / "scripts/build_multisource_ml_panels_v9.py"
text = source.read_text(encoding="utf-8")

# Convert the previous refresh into a v9 build, then retain v8 as the baseline.
text = text.replace("v8", "v9").replace("V8", "V9")
text = text.replace(
    'SOURCE = ROOT / "data/processed/ml_multisource_v9"',
    'SOURCE = ROOT / "data/processed/ml_multisource_v8"',
    1,
)
text = text.replace("Validated v7 source panels", "Validated v8 source panels")
text = text.replace("- Baseline: v7;", "- Baseline: v8;")
text = text.replace("copied from v7", "copied from v8")
text = text.replace("byte-for-byte from v7", "byte-for-byte from v8")

# Count the new derived coordinate-QA fields without treating them as source availability.
text = text.replace(
    '        "location_catalogue_response_hashes_present": 0,\n    }',
    '        "location_catalogue_response_hashes_present": 0,\n'
    '        "coordinate_qa_rows": 0,\n'
    '        "potential_axis_swap_rows": 0,\n'
    '        "coordinate_qa_centroid_compatible_rows": 0,\n'
    "    }",
    1,
)
text = text.replace(
    '        "sensor_metadata_response_sha256_json", "location_metadata_response_sha256_json",\n    ]',
    '        "sensor_metadata_response_sha256_json", "location_metadata_response_sha256_json",\n'
    '        "location_coordinate_qa_status",\n    ]',
    1,
)
needle = (
    '        if "location_metadata_response_sha256_json" in data:\n'
    '            counts["location_catalogue_response_hashes_present"] += sum(v not in (None, "", "[]") for v in data["location_metadata_response_sha256_json"])\n'
)
addition = (
    '        if "location_coordinate_qa_status" in data:\n'
    '            counts["coordinate_qa_rows"] += sum(v not in (None, "") for v in data["location_coordinate_qa_status"])\n'
    '            counts["potential_axis_swap_rows"] += sum(v == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP" for v in data["location_coordinate_qa_status"])\n'
    '            counts["coordinate_qa_centroid_compatible_rows"] += sum(v == "DECLARED_GOVERNORATE_CENTROID_COMPATIBLE" for v in data["location_coordinate_qa_status"])\n'
)
if needle not in text:
    raise RuntimeError("Cannot find the previous response-lineage counter block.")
text = text.replace(needle, needle + addition, 1)

text = text.replace(
    '"- OpenAQ records include exact measurement, sensor-catalogue, and location-catalogue HTTP response descriptors.",',
    '"- OpenAQ records include exact measurement, sensor-catalogue, and location-catalogue HTTP response descriptors.",\n'
    '"- OpenAQ Bronze panels carry a derived, non-correcting governorate-centroid coordinate anomaly screen; this is not a point-in-polygon assignment or label-quality approval.",',
    1,
)
text = text.replace(
    '"- OpenAQ station rows remain reference-only pending sensor QA, units, averaging-period, temporal and spatial support checks.",',
    '"- Potential latitude/longitude axis conflicts are explicitly flagged; no source coordinates are swapped or repaired.",\n'
    '"- OpenAQ station rows remain reference-only pending sensor QA, units, averaging-period, temporal and spatial support checks.",',
    1,
)

if target.exists():
    raise RuntimeError(f"Refusing to overwrite an existing v9 orchestrator: {target}")
target.write_text(text, encoding="utf-8")
print({"status": "V9_PANEL_ORCHESTRATOR_PREPARED", "path": str(target)})
