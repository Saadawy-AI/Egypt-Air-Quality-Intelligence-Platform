from pathlib import Path

target = (
    Path(__file__).resolve().parents[1]
    / "scripts/build_multisource_canonical_adapters.py"
)
text = target.read_text(encoding="utf-8")
text = text.replace(
    '            "sensor_catalogue_response_hash_rows": int(\n'
    '                frame["sensor_metadata_response_sha256_json"].notna()\n'
    '                & ~frame["sensor_metadata_response_sha256_json"].astype(str).isin(["", "[]"])\n'
    '            ).sum() if frame is not None and "sensor_metadata_response_sha256_json" in frame else 0,',
    '            "sensor_catalogue_response_hash_rows": int((\n'
    '                frame["sensor_metadata_response_sha256_json"].notna()\n'
    '                & ~frame["sensor_metadata_response_sha256_json"].astype(str).isin(["", "[]"])\n'
    '            ).sum()) if frame is not None and "sensor_metadata_response_sha256_json" in frame else 0,',
    1,
)
text = text.replace(
    '            "location_catalogue_response_hash_rows": int(\n'
    '                frame["location_metadata_response_sha256_json"].notna()\n'
    '                & ~frame["location_metadata_response_sha256_json"].astype(str).isin(["", "[]"])\n'
    '            ).sum() if frame is not None and "location_metadata_response_sha256_json" in frame else 0,',
    '            "location_catalogue_response_hash_rows": int((\n'
    '                frame["location_metadata_response_sha256_json"].notna()\n'
    '                & ~frame["location_metadata_response_sha256_json"].astype(str).isin(["", "[]"])\n'
    '            ).sum()) if frame is not None and "location_metadata_response_sha256_json" in frame else 0,',
    1,
)
target.write_text(text, encoding="utf-8")
print("Fixed OpenAQ catalogue hash row counters.")
