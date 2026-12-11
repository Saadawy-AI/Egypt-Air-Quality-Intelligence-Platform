"""Write a human-readable report from the diagnostic-only CAPMAS geometry review."""

from __future__ import annotations

import json
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
INPUT = (
    ROOT
    / "data/processed/ml_multisource_v8/openaq_spatial_qa/capmas_invalid_geometry_diagnostic.json"
)
REPORT = (
    ROOT / "docs/reports/OPENAQ_V8_CAPMAS_INVALID_GEOMETRY_DIAGNOSTIC_2026-12-10.md"
)


def main() -> None:
    data = json.loads(INPUT.read_text(encoding="utf-8"))
    invalid = data["invalid_capmas_geometries"]
    points = data["station_coordinate_comparison"]

    lines = [
        "# Diagnostic-only CAPMAS Invalid Geometry Review — 2026-12-10",
        "",
        "## Scope and safeguards",
        "",
        "- Used Shapely make_valid in memory only to inspect two self-intersecting CAPMAS 2017 polygons.",
        "- No repaired geometry was written back to the CAPMAS panel, v8 registry, or any source artifact.",
        "- No station coordinate or governorate assignment was changed; no point-to-area join or label promotion was performed.",
        "- A point-in-repaired-polygon result is a diagnostic clue, not an authoritative geometry correction.",
        "",
        "## Invalid reference polygons",
        "",
        "| Governorate | Original issue | Repaired geometry (diagnostic only) | Original point covered | Reversed point covered |",
        "|---|---|---|---|---|",
    ]
    for item in invalid:
        lines.append(
            f"| {item['governorate_name']} | {item['original_validity']} "
            f"| {item['diagnostic_repaired_geometry_type']} / "
            f"{item['diagnostic_repaired_polygon_parts']} polygon part(s) / "
            f"valid={item['diagnostic_repaired_valid']} "
            f"| {item['original_coordinate_point_covered']} "
            f"| {item['axis_reversed_point_covered']} |"
        )

    lines += [
        "",
        "## Station coordinate comparison",
        "",
        "| Location | Sensor | Rows | Source coordinate (lat, lon) | Original-order polygon matches | Reversed-order polygon matches |",
        "|---|---|---:|---|---|---|",
    ]
    for item in points:
        lines.append(
            f"| {item['location_id']} | {item['sensor_id']} | {item['source_rows']:,} "
            f"| {item['reported_latitude']}, {item['reported_longitude']} "
            f"| {'; '.join(item['diagnostic_only_original_order_matches']) or 'none'} "
            f"| {'; '.join(item['diagnostic_only_reversed_order_matches']) or 'none'} |"
        )

    lines += [
        "",
        "## Interpretation",
        "",
        "- For location 352828 / sensor 2003558, the reported coordinate in original order falls inside the diagnostic repaired Alexandria polygon, while the reversed order falls inside Cairo. This is strong evidence that the source location coordinate axes are reversed relative to the pipeline metadata for this sensor group.",
        "- The affected historical panel contains 6,367 PM2.5 rows, including 6,366 with Cairo governorate text and one with that text missing. The independent CAPMAS point-in-polygon audit identified the same suspect coordinate pattern in the bounded live retrieval.",
        "- Sensor 7041505 / location 1621200 falls in Cairo in original order; its reversed order falls in Alexandria. Sensor 17538372 / location 6528506 falls in Cairo in original order and has no match after reversal.",
        "- The repair operation was only a diagnostic to inspect otherwise invalid reference polygons. It does not authorize changing source coordinates or treating the repaired geometry as an authoritative boundary.",
        "",
        "## Decision",
        "",
        "**Quarantine all 6,367 sensor 2003558 rows from spatial ML use until the provider coordinate order is confirmed. Do not automatically swap axes or modify CAPMAS geometry.**",
        "",
        f"Machine-readable output: {INPUT.relative_to(ROOT).as_posix()}.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        {
            "status": "CAPMAS_INVALID_GEOMETRY_DIAGNOSTIC_REPORT_WRITTEN",
            "report": str(REPORT),
        }
    )


if __name__ == "__main__":
    main()
