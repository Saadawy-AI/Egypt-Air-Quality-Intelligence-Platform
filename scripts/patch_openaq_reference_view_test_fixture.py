from pathlib import Path

p = Path("testing/unit/ml/test_openaq_reference_view.py")
s = p.read_text(encoding="utf-8")
old = "    view, summary = build(rows, [station_row()])"
new = "    view, summary = build(rows, [station_row()], spatial=[capmas_spatial_row()])"
if old not in s:
    raise RuntimeError("Expected reference fixture call not found.")
p.write_text(s.replace(old, new, 1), encoding="utf-8")
print("Added validated CAPMAS spatial evidence to duplicate grouping fixture.")
