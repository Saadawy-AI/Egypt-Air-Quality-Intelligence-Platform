from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / "scripts/build_multisource_canonical_adapters.py"
text = target.read_text(encoding="utf-8")
old = (
    '                "http_response_binding_status", "lineage_complete", "sensor_metadata_response_sha256_json", "\n'
    '                "location_metadata_response_sha256_json", "provider_run_initialisation_utc_observed",'
)
new = (
    '                "http_response_binding_status", "lineage_complete",\n'
    '                "sensor_metadata_response_sha256_json", "location_metadata_response_sha256_json",\n'
    '                "provider_run_initialisation_utc_observed",'
)
if old not in text:
    raise RuntimeError("Broken OpenAQ metadata column fragment not found.")
target.write_text(text.replace(old, new, 1), encoding="utf-8")
print("Fixed metadata-only inspection column list.")
