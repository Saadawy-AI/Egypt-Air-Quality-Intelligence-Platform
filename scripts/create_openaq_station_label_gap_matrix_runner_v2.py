from pathlib import Path

source_path = Path("scripts/build_openaq_station_label_gap_matrix_v1.py")
target_path = Path("scripts/build_openaq_station_label_gap_matrix_v2.py")
source = source_path.read_text(encoding="utf-8")
source = source.replace(
    'openaq_station_label_gap_matrix_v1"',
    'openaq_station_label_gap_matrix_v2"',
)
source = source.replace(
    "OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_V1_2026-12-10.md",
    "OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_V2_2026-12-10.md",
)
source = source.replace(
    "# OpenAQ Station Label Evidence Gap Matrix v1 — 2026-12-10",
    "# OpenAQ Station Label Evidence Gap Matrix v2 — 2026-12-10",
)
source = source.replace(
    '            "provider": row.get("provider"),\n'
    '            "owner": row.get("owner"),\n'
    '            "provider_monitor_flag": bool(row.get("is_monitor")),',
    '            "provider": row.get("provider_sensor", row.get("provider_gate")),\n'
    '            "owner": row.get("owner_sensor", row.get("owner_gate")),\n'
    '            "provider_monitor_flag": bool(row.get("is_monitor_sensor", row.get("is_monitor_gate", False))),',
)
source = source.replace(
    '        blockers_raw = row.get("blocking_requirements_json")',
    '        blockers_raw = row.get("blocking_requirements_json_gate")',
)
source = source.replace(
    '            "catalogue_latest_event_age": age_text(row.get("inventory_latest_event_age_hours")),',
    '            "catalogue_latest_event_age": age_text(row.get("inventory_latest_event_age_hours")),',
)
target_path.write_text(source, encoding="utf-8")
print(f"Created {target_path}")
