from pathlib import Path

source_path = Path("scripts/audit_openaq_station_label_gate_current_evidence_v1.py")
target_path = Path("scripts/audit_openaq_station_label_gate_current_evidence_v2.py")
source = source_path.read_text(encoding="utf-8")

replacements = [
    ('openaq_station_label_gate_v1"', 'openaq_station_label_gate_v2"'),
    (
        "OPENAQ_STATION_LABEL_GATE_V1_2026-12-10.md",
        "OPENAQ_STATION_LABEL_GATE_V2_2026-12-10.md",
    ),
    (
        "# OpenAQ Station Label Gate — Current Evidence Evaluation v1",
        "# OpenAQ Station Label Gate — Current Evidence Evaluation v2",
    ),
]
for old, new in replacements:
    if old not in source:
        raise RuntimeError(f"Runner v2 expected fragment missing: {old}")
    source = source.replace(old, new, 1)

old = """        lineage = {}
        measurement_response = {}
        if live_record and isinstance(record_metadata.get("source_response_lineage_json"), str):
            lineage = json.loads(record_metadata["source_response_lineage_json"])
            measurement_response = lineage.get("measurement_response") or {}
"""
new = """        lineage = {}
        measurement_response = {}
        sensor_catalogue_descriptors = []
        location_catalogue_descriptors = []
        if live_record and isinstance(record_metadata.get("source_response_lineage_json"), str):
            lineage = json.loads(record_metadata["source_response_lineage_json"])
            measurement_response = lineage.get("measurement_response") or {}
            sensor_catalogue_descriptors = lineage.get("sensor_metadata_responses") or []
            location_catalogue_descriptors = lineage.get("location_metadata_responses") or []
            # Fail closed: the gate must not rely on a single measurement response
            # while losing the sensor/location catalogue responses for this event.
            if not sensor_catalogue_descriptors or not location_catalogue_descriptors:
                raise RuntimeError(
                    f"Sensor/location catalogue lineage missing for sensor {sensor_id}"
                )
"""
if old not in source:
    raise RuntimeError("Live lineage extraction block not found.")
source = source.replace(old, new, 1)

old = """            "response_received_at_utc": measurement_response.get("response_received_at_utc"),
            "averaging_period_seconds": None,"""
new = """            "response_received_at_utc": measurement_response.get("response_received_at_utc"),
            "sensor_catalogue_response_descriptors": sensor_catalogue_descriptors,
            "location_catalogue_response_descriptors": location_catalogue_descriptors,
            "averaging_period_seconds": None,"""
if old not in source:
    raise RuntimeError("Evidence payload response metadata insertion point not found.")
source = source.replace(old, new, 1)

old = """        "source_hashes": {
            "sensor_readiness_ledger": sha256(SENSOR_LEDGER),
            "reference_view_v3": sha256(REFERENCE_VIEW),"""
new = """        "source_hashes": {
            "sensor_readiness_ledger": sha256(SENSOR_LEDGER),
            "reference_view_v3": sha256(REFERENCE_VIEW),"""
# retain mapping, then extend with the catalogue hashes used by each measurement
if old not in source:
    raise RuntimeError("Source hash section missing.")
source = source.replace(old, new, 1)

# Add response-lineage counts from the evaluated records.
old = """        "decision_counts": {
            str(key): int(value) for key, value in ledger["decision"].value_counts().items()
        },
        "blocking_requirement_counts": {"""
new = """        "decision_counts": {
            str(key): int(value) for key, value in ledger["decision"].value_counts().items()
        },
        "live_rows_with_exact_measurement_response": int(
            sum(
                bool(row["raw_response_body_sha256"])
                and bool(row["retrieved_at_utc"])
                for row in decisions
            )
        ),
        "live_rows_with_sensor_catalogue_response_lineage": int(
            sum(bool(row["sensor_catalogue_lineage_complete"]) for row in decisions)
        ),
        "live_rows_with_location_catalogue_response_lineage": int(
            sum(bool(row["location_catalogue_lineage_complete"]) for row in decisions)
        ),
        "blocking_requirement_counts": {"""
if old not in source:
    raise RuntimeError("Summary insertion point missing.")
# We need store completeness flags in decisions first.
source = source.replace(
    '            "source_record_id": source_record_id,\n'
    '            "distinct_value_unit_variants": variants,',
    '            "source_record_id": source_record_id,\n'
    '            "sensor_catalogue_lineage_complete": bool(sensor_catalogue_descriptors),\n'
    '            "location_catalogue_lineage_complete": bool(location_catalogue_descriptors),\n'
    '            "distinct_value_unit_variants": variants,',
    1,
)
source = source.replace(old, new, 1)

# Verify the reference view and sensor ledger against their own artifact manifests before using them.
old = """    sensor_ledger = pd.read_csv(SENSOR_LEDGER)
    reference = pd.read_csv(REFERENCE_VIEW)
    spatial = pd.read_csv(SPATIAL_AUDIT)"""
new = """    sensor_ledger = pd.read_csv(SENSOR_LEDGER)
    reference = pd.read_csv(REFERENCE_VIEW)
    spatial = pd.read_csv(SPATIAL_AUDIT)
    sensor_manifest_path = V9 / "openaq_sensor_readiness_v2/artifact_manifest.json"
    reference_manifest_path = V9 / "openaq_station_reference_v3/artifact_manifest.json"
    if not sensor_manifest_path.is_file() or not reference_manifest_path.is_file():
        raise RuntimeError("Sensor/reference artifact manifest is missing.")
    sensor_manifest = json.loads(sensor_manifest_path.read_text(encoding="utf-8"))
    reference_manifest = json.loads(reference_manifest_path.read_text(encoding="utf-8"))
    sensor_entry = sensor_manifest["artifacts"]["sensor_readiness_ledger.csv"]
    reference_entry = reference_manifest["artifacts"]["openaq_pm25_pm10_reference_event_groups.csv"]
    if sha256(SENSOR_LEDGER) != sensor_entry["sha256"]:
        raise RuntimeError("Sensor readiness ledger checksum mismatch.")
    if sha256(REFERENCE_VIEW) != reference_entry["sha256"]:
        raise RuntimeError("Reference view v3 checksum mismatch.")"""
if old not in source:
    raise RuntimeError("Sensor/reference input loading block missing.")
source = source.replace(old, new, 1)

# Extend artifact manifest with the new input manifest hashes.
source = source.replace(
    '            "sensor_readiness_ledger": sha256(SENSOR_LEDGER),\n'
    '            "reference_view_v3": sha256(REFERENCE_VIEW),',
    '            "sensor_readiness_ledger": sha256(SENSOR_LEDGER),\n'
    '            "sensor_readiness_manifest_v2": sha256(sensor_manifest_path),\n'
    '            "reference_view_v3": sha256(REFERENCE_VIEW),\n'
    '            "reference_view_manifest_v3": sha256(reference_manifest_path),',
    1,
)

# Verify generated output file hashes before exiting, including the artifact manifest.
old = """    (OUTPUT / "artifact_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    lines = ["""
new = """    output_manifest_path = OUTPUT / "artifact_manifest.json"
    output_manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    output_hash_checks = {
        name: sha256(OUTPUT / name) == item["sha256"]
        and (OUTPUT / name).stat().st_size == item["bytes"]
        for name, item in artifacts.items()
    }
    if not all(output_hash_checks.values()):
        raise RuntimeError("Station label gate v2 output artifact integrity check failed.")
    manifest_readback = json.loads(output_manifest_path.read_text(encoding="utf-8"))
    if manifest_readback.get("source_policy", {}).get("governorate_area_label_promotion") is not False:
        raise RuntimeError("Station label gate v2 manifest unexpectedly allows area promotion.")
    if manifest_readback.get("source_policy", {}).get("operational_pit_predictor_promotion") is not False:
        raise RuntimeError("Station label gate v2 manifest unexpectedly allows PIT promotion.")
    lines = ["""
if old not in source:
    raise RuntimeError("Output manifest insertion point missing.")
source = source.replace(old, new, 1)

source = source.replace(
    '        "- No approval evidence was assumed from isMonitor metadata, a polygon match, a recent event, or a retrieval timestamp.",',
    '        "- No approval evidence was assumed from isMonitor metadata, a polygon match, a recent event, or a retrieval timestamp.",\n'
    '        "- Measurement responses and their sensor/location catalogue responses are each checked for exact HTTP-response binding, SHA-256, HTTP success and response-received timestamp.",',
    1,
)
source = source.replace(
    '        f"Decision ledger: {csv_path.relative_to(ROOT).as_posix()}.",',
    '        "- Output Parquet/CSV and JSON summary hashes were verified against the generated artifact manifest.",\n'
    '        f"Decision ledger: {csv_path.relative_to(ROOT).as_posix()}.",',
    1,
)
source = source.replace(
    '        "output": str(OUTPUT),\n        "report": str(REPORT),',
    '        "output": str(OUTPUT),\n'
    '        "artifact_hashes_verified": output_hash_checks,\n'
    '        "report": str(REPORT),',
    1,
)

target_path.write_text(source, encoding="utf-8")
print(f"Created {target_path}")
