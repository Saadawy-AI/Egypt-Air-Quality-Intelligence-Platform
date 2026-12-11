from pathlib import Path

p = Path("scripts/build_openaq_station_label_gap_matrix_v4.py")
s = p.read_text(encoding="utf-8")
s = s.replace(
    "    if value is None or pd.isna(value):\n"
    '        return "No catalogue event timestamp"',
    '    if value is None or pd.isna(value):\n        return "n/a"',
    1,
)
p.write_text(s, encoding="utf-8")

report = Path("docs/reports/OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_V4_2026-12-10.md")
text = report.read_text(encoding="utf-8")
text = text.replace(
    "No catalogue event timestamp (No catalogue event timestamp)",
    "No catalogue event timestamp (n/a)",
    1,
)
report.write_text(text, encoding="utf-8")
print("Normalized missing catalogue event age to n/a in the v4 report.")
