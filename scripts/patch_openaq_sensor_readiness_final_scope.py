from pathlib import Path

module = Path("07_Machine_Learning/Evaluation/openaq_sensor_readiness.py")
source = module.read_text(encoding="utf-8")
source = source.replace(
    '        has_observations = bool(hist_profile["unique_event_timestamps"] or live_pm)',
    '        has_observations = bool(hist_profile["unique_event_timestamps"] or bronze_records)',
    1,
)
source = source.replace(
    '            "reference_event_groups": int(len(reference)),',
    '            "live_measurement_records_all_parameters": int(len(bronze_records)),\n'
    '            "reference_event_groups": int(len(reference)),',
    1,
)
module.write_text(source, encoding="utf-8")

runner = Path("scripts/audit_openaq_sensor_readiness_v1.py")
source = runner.read_text(encoding="utf-8")
source = source.replace(
    '    bronze_meta = json.loads((REFERENCE / "reference_view_summary.json").read_text(encoding="utf-8"))',
    '    reference_summary_path = REFERENCE / "reference_view_summary.json"\n'
    '    reference_summary_meta = reference_manifest["artifacts"]["reference_view_summary.json"]\n'
    '    if sha256(reference_summary_path) != reference_summary_meta["sha256"]:\n'
    '        raise RuntimeError("Reference view v3 summary hash mismatch.")\n'
    '    reference_summary = json.loads(reference_summary_path.read_text(encoding="utf-8"))\n'
    '    if reference_summary.get("operational_pit_eligible_groups") != 0 or reference_summary.get("candidate_labels_promoted") != 0:\n'
    '        raise RuntimeError("Reference view v3 must remain fully blocked for PIT and labels.")',
    1,
)
source = source.replace(
    "        coordinate_audit=coordinate_audit,\n    )",
    "        coordinate_audit=coordinate_audit,\n"
    "        inventory_observed_at_utc=inventory_observed_at,\n"
    "    )",
    1,
)
runner.write_text(source, encoding="utf-8")
print(
    "Updated live observation evidence, reference-v3 fail-closed checks, and inventory observation-time binding."
)
