from pathlib import Path

module = Path("07_Machine_Learning/Evaluation/openaq_reference_view.py")
source = module.read_text(encoding="utf-8")
old = """        "event_groups_with_verified_original_axis_capmas_match": int(
            view["capmas_spatial_evidence_available"].sum()
            if not view.empty else 0
        ),
        "event_groups_with_original_axis_capmas_spatial_block": int(
            (view["capmas_original_axis_match_status"] != "UNIQUE_POINT_IN_POLYGON_MATCH").sum()
            if not view.empty else 0
        ),"""
new = """        "event_groups_with_spatial_evidence": int(
            view["capmas_spatial_evidence_available"].sum()
            if not view.empty else 0
        ),
        "event_groups_with_verified_original_axis_capmas_match": int(
            (
                view["capmas_original_axis_match_status"].eq("UNIQUE_POINT_IN_POLYGON_MATCH")
                & view["capmas_original_axis_name_agreement"]
                & ~view["coordinate_axis_swap_suspected"]
            ).sum() if not view.empty else 0
        ),
        "event_groups_with_original_axis_capmas_spatial_block": int(
            (
                view["capmas_original_axis_match_status"].ne("UNIQUE_POINT_IN_POLYGON_MATCH")
                | ~view["capmas_original_axis_name_agreement"]
                | view["coordinate_axis_swap_suspected"]
            ).sum() if not view.empty else 0
        ),"""
if old not in source:
    raise RuntimeError("CAPMAS readiness summary block not found.")
source = source.replace(old, new, 1)
source = source.replace(
    '        "reference_event_groups": int(len(view)),',
    '        "reference_event_groups": int(len(view)),\n'
    '        "distinct_station_ids": int(view["station_id"].nunique()) if not view.empty else 0,\n'
    '        "distinct_location_ids": int(view["location_id"].nunique()) if not view.empty else 0,',
    1,
)
module.write_text(source, encoding="utf-8")

runner = Path("scripts/build_openaq_station_reference_view_v1.py")
source = runner.read_text(encoding="utf-8")
source = source.replace(
    'OUTPUT = V9 / "openaq_station_reference_v2"\n'
    'REPORT = ROOT / "docs/reports/OPENAQ_STATION_REFERENCE_VIEW_V2_2026-12-10.md"',
    'OUTPUT = V9 / "openaq_station_reference_v3"\n'
    'REPORT = ROOT / "docs/reports/OPENAQ_STATION_REFERENCE_VIEW_V3_2026-12-10.md"',
    1,
)
source = source.replace(
    "# OpenAQ PM2.5/PM10 Lossless Station Reference View v2 — 2026-12-10",
    "# OpenAQ PM2.5/PM10 Lossless Station Reference View v3 — 2026-12-10",
    1,
)
source = source.replace(
    '"status": "OPENAQ_STATION_REFERENCE_VIEW_V1_COMPLETE",',
    '"status": "OPENAQ_STATION_REFERENCE_VIEW_V3_COMPLETE",',
    1,
)
runner.write_text(source, encoding="utf-8")
print("Corrected CAPMAS match counters and advanced reference artifact to v3.")
