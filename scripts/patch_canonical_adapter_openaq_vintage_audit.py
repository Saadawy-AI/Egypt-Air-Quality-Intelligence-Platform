"""Add OpenAQ v8 lineage detail to the canonical adapter audit."""

from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / "scripts/build_multisource_canonical_adapters.py"
text = path.read_text(encoding="utf-8")

replacements = [
    (
        '"openaq_measurements_bronze": "station observations lack retrieval lineage and sensor/coordinate QA approval",',
        '"openaq_measurements_bronze": "only a small subset has exact measurement, sensor-catalogue and location-catalogue response lineage; historical rows lack retrieval evidence, provider availability is unverified, and sensor/coordinate QA and national spatial support remain unapproved",',
    ),
    (
        '"http_response_binding_status", "provider_run_initialisation_utc_observed",',
        '"http_response_binding_status", "lineage_complete", "sensor_metadata_response_sha256_json", "\n'
        '                "location_metadata_response_sha256_json", "provider_run_initialisation_utc_observed",',
    ),
]
for old, new in replacements:
    if old not in text:
        raise RuntimeError(f"Expected adapter fragment not found: {old!r}")
    text = text.replace(old, new, 1)

needle = '            "provider_run_bound_rows": int(\n'
addition = (
    '            "lineage_complete_rows": int(frame["lineage_complete"].fillna(False).astype(bool).sum())\n'
    '                if frame is not None and "lineage_complete" in frame else 0,\n'
    '            "sensor_catalogue_response_hash_rows": int(\n'
    '                frame["sensor_metadata_response_sha256_json"].notna()\n'
    '                & ~frame["sensor_metadata_response_sha256_json"].astype(str).isin(["", "[]"])\n'
    '            ).sum() if frame is not None and "sensor_metadata_response_sha256_json" in frame else 0,\n'
    '            "location_catalogue_response_hash_rows": int(\n'
    '                frame["location_metadata_response_sha256_json"].notna()\n'
    '                & ~frame["location_metadata_response_sha256_json"].astype(str).isin(["", "[]"])\n'
    '            ).sum() if frame is not None and "location_metadata_response_sha256_json" in frame else 0,\n'
)
if needle not in text:
    raise RuntimeError("Could not locate metadata-only evidence summary.")
text = text.replace(needle, addition + needle, 1)

needle = '    lines += [\n        "## Interpretation", "",\n'
addition = (
    "    openaq_bronze_audit = next(\n"
    '        item for item in metadata_summaries if item["panel"] == "openaq_measurements_bronze"\n'
    "    )\n"
    "    lines += [\n"
    '        "", "## OpenAQ v8 exact-response lineage detail", "",\n'
    "        f\"- OpenAQ Bronze rows with retrieval timestamps: {openaq_bronze_audit['retrieved_at_present']:,} / {openaq_bronze_audit['rows']:,}.\",\n"
    "        f\"- Rows with exact measurement response hashes: {openaq_bronze_audit['raw_sha256_present']:,}.\",\n"
    "        f\"- Rows with exact HTTP response binding: {openaq_bronze_audit['http_response_bound_rows']:,}.\",\n"
    "        f\"- Rows with complete measurement + sensor + location catalogue response lineage: {openaq_bronze_audit['lineage_complete_rows']:,}.\",\n"
    "        f\"- Rows retaining sensor-catalogue response hashes: {openaq_bronze_audit['sensor_catalogue_response_hash_rows']:,}.\",\n"
    "        f\"- Rows retaining location-catalogue response hashes: {openaq_bronze_audit['location_catalogue_response_hash_rows']:,}.\",\n"
    '        "- These seven rows are newly ingested; the remaining historical rows still have no response-bound retrieval evidence.",\n'
    '        "- Provider availability remains unverified, and no station measurement is promoted to an ML label.",\n'
    "    ]\n"
)
if needle not in text:
    raise RuntimeError("Could not locate canonical adapter interpretation section.")
text = text.replace(needle, addition + needle, 1)

old_interp = '"OpenAQ remains station-point evidence pending sensor QA. EAC4 remains retrospective reanalysis. "'
new_interp = '"OpenAQ v8 Bronze has exact-response retrieval/catalogue lineage for seven new rows, but 1,015 historical rows lack it; provider availability remains unverified and station QA/spatial representativeness remain unresolved. EAC4 remains retrospective reanalysis. "'
if old_interp not in text:
    raise RuntimeError("Could not locate adapter interpretation sentence.")
text = text.replace(old_interp, new_interp, 1)

path.write_text(text, encoding="utf-8")
print({"status": "CANONICAL_ADAPTER_OPENAQ_AUDIT_HARDENED", "path": str(path)})
