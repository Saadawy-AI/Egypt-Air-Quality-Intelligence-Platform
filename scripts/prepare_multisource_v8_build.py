"""Prepare isolated v8 panel builder preserving OpenAQ catalogue response lineage."""

from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = root / "scripts/build_multisource_bronze_panels_v6.py"
target = root / "scripts/build_multisource_bronze_panels_v8.py"
text = source.read_text(encoding="utf-8")

replacements = [
    (
        'OUT = ROOT / "data/processed/ml_multisource_v6"',
        'OUT = ROOT / "data/processed/ml_multisource_v8"',
    ),
    (
        '("http_response_binding_status", pa.string()), ("http_status", pa.int32()),',
        '("http_response_binding_status", pa.string()), ("http_status", pa.int32()),\n'
        '        ("lineage_complete", pa.bool_()),\n'
        '        ("sensor_metadata_response_count", pa.int32()),\n'
        '        ("sensor_metadata_response_sha256_json", pa.string()),\n'
        '        ("location_metadata_response_count", pa.int32()),\n'
        '        ("location_metadata_response_sha256_json", pa.string()),',
    ),
    (
        '"http_status": vintage.get("http_status"),',
        '"http_status": vintage.get("http_status"),\n'
        '                                    "lineage_complete": bool(vintage.get("lineage_complete", False)),\n'
        '                                    "sensor_metadata_response_count": int(vintage.get("sensor_metadata_response_count", 0)),\n'
        '                                    "sensor_metadata_response_sha256_json": json.dumps(vintage.get("sensor_metadata_response_sha256", []), separators=(",", ":")),\n'
        '                                    "location_metadata_response_count": int(vintage.get("location_metadata_response_count", 0)),\n'
        '                                    "location_metadata_response_sha256_json": json.dumps(vintage.get("location_metadata_response_sha256", []), separators=(",", ":")),',
    ),
]
for old, new in replacements:
    if old not in text:
        raise RuntimeError(f"Expected builder fragment not found: {old!r}")
    text = text.replace(old, new, 1)

if target.exists():
    raise RuntimeError(f"Refusing to overwrite existing script: {target}")
target.write_text(text, encoding="utf-8")
print({"status": "V8_BRONZE_BUILDER_PREPARED", "path": str(target)})
