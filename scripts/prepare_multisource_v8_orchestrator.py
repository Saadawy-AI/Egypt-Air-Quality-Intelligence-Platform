"""Create an isolated copy-forward build script for multi-source panels v8."""

from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = root / "scripts/build_multisource_ml_panels_v7.py"
target = root / "scripts/build_multisource_ml_panels_v8.py"
text = source.read_text(encoding="utf-8")

replacements = [
    ("data/processed/ml_multisource_v6", "data/processed/ml_multisource_v7"),
    ('data/processed/ml_multisource_v7"', 'data/processed/ml_multisource_v8"'),
    (
        "ML_MULTI_SOURCE_PANEL_BUILD_V7_2026-12-10.md",
        "ML_MULTI_SOURCE_PANEL_BUILD_V8_2026-12-10.md",
    ),
    (
        "scripts/build_multisource_bronze_panels_v6.py",
        "scripts/build_multisource_bronze_panels_v8.py",
    ),
    ("v7_live_openaq_response_lineage_refresh", "v8_openaq_catalogue_response_lineage"),
    (
        "v7 Live OpenAQ Response Lineage Refresh",
        "v8 OpenAQ Catalogue Response Lineage Refresh",
    ),
]
# Apply the path substitutions in deliberate order: both output/source defaults
# are unique in the v7 orchestrator. The second replacement targets output only.
text = text.replace(
    'SOURCE = ROOT / "data/processed/ml_multisource_v6"',
    'SOURCE = ROOT / "data/processed/ml_multisource_v7"',
    1,
)
text = text.replace(
    'OUTPUT = ROOT / "data/processed/ml_multisource_v7"',
    'OUTPUT = ROOT / "data/processed/ml_multisource_v8"',
    1,
)
text = text.replace(
    "ML_MULTI_SOURCE_PANEL_BUILD_V7_2026-12-10.md",
    "ML_MULTI_SOURCE_PANEL_BUILD_V8_2026-12-10.md",
)
text = text.replace(
    "scripts/build_multisource_bronze_panels_v6.py",
    "scripts/build_multisource_bronze_panels_v8.py",
)
text = text.replace(
    "v7_live_openaq_response_lineage_refresh", "v8_openaq_catalogue_response_lineage"
)
text = text.replace(
    "v7 Live OpenAQ Response Lineage Refresh",
    "v8 OpenAQ Catalogue Response Lineage Refresh",
)
text = text.replace("the v7 copy", "the v8 copy").replace("in v7:", "in v8:")
# Expand the evidence counter to expose retained catalogue response identity.
text = text.replace(
    '"provider_run_bound": 0,\n    }',
    '"provider_run_bound": 0,\n'
    '        "lineage_complete": 0,\n'
    '        "sensor_catalogue_response_hashes_present": 0,\n'
    '        "location_catalogue_response_hashes_present": 0,\n'
    "    }",
    1,
)
text = text.replace(
    '"provider_metadata_binding_status",\n    ]',
    '"provider_metadata_binding_status", "lineage_complete",\n'
    '        "sensor_metadata_response_sha256_json", "location_metadata_response_sha256_json",\n'
    "    ]",
    1,
)
text = text.replace(
    '        if "provider_metadata_binding_status" in data:\n'
    '            counts["provider_run_bound"] += sum(\n'
    '                v == "bound_to_response" for v in data["provider_metadata_binding_status"]\n'
    "            )",
    '        if "provider_metadata_binding_status" in data:\n'
    '            counts["provider_run_bound"] += sum(\n'
    '                v == "bound_to_response" for v in data["provider_metadata_binding_status"]\n'
    "            )\n"
    '        if "lineage_complete" in data:\n'
    '            counts["lineage_complete"] += sum(v is True for v in data["lineage_complete"])\n'
    '        if "sensor_metadata_response_sha256_json" in data:\n'
    '            counts["sensor_catalogue_response_hashes_present"] += sum(v not in (None, "", "[]") for v in data["sensor_metadata_response_sha256_json"])\n'
    '        if "location_metadata_response_sha256_json" in data:\n'
    '            counts["location_catalogue_response_hashes_present"] += sum(v not in (None, "", "[]") for v in data["location_metadata_response_sha256_json"])',
    1,
)
if target.exists():
    raise RuntimeError(f"Refusing to overwrite existing script: {target}")
target.write_text(text, encoding="utf-8")
print({"status": "V8_PANEL_ORCHESTRATOR_PREPARED", "path": str(target)})
