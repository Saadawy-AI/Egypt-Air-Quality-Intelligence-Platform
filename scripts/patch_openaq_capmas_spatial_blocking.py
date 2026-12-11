from pathlib import Path

target = (
    Path(__file__).resolve().parents[1]
    / "scripts/audit_openaq_v8_capmas_point_in_polygon.py"
)
text = target.read_text(encoding="utf-8")
text = text.replace(
    '"capmas_geometry_invalid_count": len(result["invalid_reference_geometries"]),',
    '"capmas_reference_invalid_geometry_count": result["invalid_reference_geometry_count"],\n'
    '            "capmas_invalid_geometry_bbox_overlap_count": result["invalid_reference_geometry_bbox_overlap_count"],',
    1,
)
text = text.replace(
    '"invalid_reference_geometry_rows": int(frame["capmas_match_status"].eq("BLOCKED_INVALID_REFERENCE_GEOMETRY").sum()),',
    '"invalid_reference_geometries_in_capmas_reference": int(frame["capmas_reference_invalid_geometry_count"].max()),\n'
    '        "invalid_reference_geometry_bbox_overlap_events": int(frame["capmas_invalid_geometry_bbox_overlap_count"].gt(0).sum()),\n'
    '"blocked_invalid_reference_geometry_overlap_events": int(frame["capmas_match_status"].eq("BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP").sum()),',
    1,
)
old = '"- No nearest-centroid fallback, fuzzy name mapping, polygon repair or arbitrary resolution of multiple matches.",'
new = (
    '"- No nearest-centroid fallback, fuzzy name mapping, polygon repair or arbitrary resolution of multiple matches.",\n'
    '"- Two CAPMAS reference polygons are invalid due to self-intersections. They are not repaired; a point is blocked only if its coordinate falls inside an invalid polygon bounding box, as exact membership there cannot be certified.",'
)
if old not in text:
    raise RuntimeError("Expected audit method statement was not found.")
text = text.replace(old, new, 1)
target.write_text(text, encoding="utf-8")
print("Updated invalid-reference-geometry handling and audit counters.")
