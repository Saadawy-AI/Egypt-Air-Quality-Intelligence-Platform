from pathlib import Path

root = Path(__file__).resolve().parents[1]
report = root / "docs/reports/OPENAQ_V8_HISTORICAL_STATION_SPATIAL_AUDIT_2026-12-10.md"
text = report.read_text(encoding="utf-8")
old = (
    "- This is evidence of a likely coordinate-axis conflict, not authorization to rewrite coordinates. "
    "Confirm against original provider location metadata or trusted station documentation before using these records spatially."
)
new = (
    "- A separate diagnostic-only in-memory make_valid comparison of the invalid Alexandria polygon places the original-order sensor 2003558 point inside Alexandria; the reversed-order point is not inside Alexandria and uniquely matches Cairo across the 27 polygons. This strengthens the coordinate-axis inversion finding, but the repaired geometry is not authoritative and was not saved or used to change assignments.\n"
    "- This is strong evidence of a source coordinate-axis conflict, not authorization to rewrite coordinates. Confirm against original provider location metadata or trusted station documentation before using these records spatially. See docs/reports/OPENAQ_V8_CAPMAS_INVALID_GEOMETRY_DIAGNOSTIC_2026-12-10.md."
)
if old not in text:
    raise RuntimeError("Historical spatial report interpretation line not found.")
report.write_text(text.replace(old, new, 1), encoding="utf-8")
print({"status": "HISTORICAL_SPATIAL_REPORT_ENRICHED", "report": str(report)})
