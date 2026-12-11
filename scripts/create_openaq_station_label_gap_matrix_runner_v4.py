from pathlib import Path

source_path = Path("scripts/build_openaq_station_label_gap_matrix_v3.py")
target_path = Path("scripts/build_openaq_station_label_gap_matrix_v4.py")
source = source_path.read_text(encoding="utf-8")
source = source.replace(
    'openaq_station_label_gap_matrix_v3"', 'openaq_station_label_gap_matrix_v4"', 1
)
source = source.replace(
    "OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_V3_2026-12-10.md",
    "OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_V4_2026-12-10.md",
    1,
)
source = source.replace(
    "# OpenAQ Station Label Evidence Gap Matrix v3 — 2026-12-10",
    "# OpenAQ Station Label Evidence Gap Matrix v4 — 2026-12-10",
    1,
)
source = source.replace(
    '        latest = row["catalogue_latest_event_utc"] or "none"\n'
    '        latest_age = row["catalogue_latest_event_age"] or "n/a"',
    '        latest_value = row["catalogue_latest_event_utc"]\n'
    '        latest = "No catalogue event timestamp" if pd.isna(latest_value) else str(latest_value)\n'
    '        latest_age = row["catalogue_latest_event_age"] or "n/a"\n'
    '        max_gap = row["historical_max_gap_hours"]\n'
    '        max_gap_display = "not available" if pd.isna(max_gap) else f"{float(max_gap):.1f}h"',
    1,
)
source = source.replace(
    "            f\"{row['historical_unique_timestamps']} timestamps; max gap {row['historical_max_gap_hours']}h; \"",
    "            f\"{row['historical_unique_timestamps']} timestamps; max gap {max_gap_display}; \"",
    1,
)
target_path.write_text(source, encoding="utf-8")
print(f"Created {target_path}")
