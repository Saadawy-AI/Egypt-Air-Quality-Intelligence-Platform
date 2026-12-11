from pathlib import Path

source_path = Path("scripts/build_openaq_station_label_gap_matrix_v2.py")
target_path = Path("scripts/build_openaq_station_label_gap_matrix_v3.py")
source = source_path.read_text(encoding="utf-8")
source = source.replace(
    'openaq_station_label_gap_matrix_v2"', 'openaq_station_label_gap_matrix_v3"', 1
)
source = source.replace(
    "OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_V2_2026-12-10.md",
    "OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_V3_2026-12-10.md",
    1,
)
source = source.replace(
    "# OpenAQ Station Label Evidence Gap Matrix v2 — 2026-12-10",
    "# OpenAQ Station Label Evidence Gap Matrix v3 — 2026-12-10",
    1,
)
source = source.replace(
    '"pollutant": row.get("parameter_name"),',
    '"pollutant": row.get("parameter_name_sensor", row.get("parameter_name_gate")),',
    1,
)
source = source.replace(
    '"historical_max_gap_hours": row.get("historical_max_observed_gap_hours"),',
    '"historical_max_gap_hours": (\n'
    '                None if pd.isna(row.get("historical_max_observed_gap_hours"))\n'
    '                else float(row.get("historical_max_observed_gap_hours"))\n'
    "            ),",
    1,
)
target_path.write_text(source, encoding="utf-8")
print(f"Created {target_path}")
