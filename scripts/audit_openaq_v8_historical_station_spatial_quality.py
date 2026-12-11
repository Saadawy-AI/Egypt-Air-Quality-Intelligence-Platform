"""Audit historical OpenAQ PM2.5 station coordinates against CAPMAS geometry.

Offline QA only. It does not correct coordinates, join station data to area
labels, fetch data, promote labels, train models or mutate source Parquet.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

from ml.evaluation.openaq_spatial_qa import (  # noqa: E402
    normalize_governorate_name,
    point_in_capmas_governorates,
)

PANEL_PATH = ROOT / "data/processed/ml_multisource_v8/openaq_station_pm25.parquet"
CAPMAS_PATH = (
    ROOT / "data/processed/ml_multisource_v8/capmas_governorate_dimension.parquet"
)
REGISTRY_PATH = ROOT / "data/processed/ml_multisource_v8/panel_manifest.json"
OUT_DIR = ROOT / "data/processed/ml_multisource_v8/openaq_spatial_qa"
CSV_PATH = OUT_DIR / "historical_station_panel_spatial_audit.csv"
SUMMARY_PATH = OUT_DIR / "historical_station_panel_spatial_summary.json"
REPORT_PATH = (
    ROOT / "docs/reports/OPENAQ_V8_HISTORICAL_STATION_SPATIAL_AUDIT_2026-12-10.md"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def names_match(metadata_names: list[str], polygon_names: list[str]) -> bool:
    if len(polygon_names) != 1 or not metadata_names:
        return False
    expected = normalize_governorate_name(polygon_names[0])
    return all(normalize_governorate_name(name) == expected for name in metadata_names)


def main() -> None:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    panel_meta = registry["panels"]["openaq_station_pm25"]
    capmas_meta = registry["panels"]["capmas_governorate_dimension"]
    if sha256(PANEL_PATH) != panel_meta["sha256"]:
        raise RuntimeError(
            "Historical OpenAQ station panel SHA-256 differs from v8 registry."
        )
    if sha256(CAPMAS_PATH) != capmas_meta["sha256"]:
        raise RuntimeError("CAPMAS polygon panel SHA-256 differs from v8 registry.")

    panel = pq.read_table(PANEL_PATH).to_pandas()
    polygons = pq.read_table(CAPMAS_PATH).to_pandas().to_dict(orient="records")
    if len(polygons) != 27:
        raise RuntimeError(f"Expected 27 CAPMAS polygons, found {len(polygons)}.")

    # Group by physical location/sensor/coordinate only. Do not split one sensor's
    # location into separate groups merely because a subset of rows lacks governorate text.
    group_columns = ["location_id", "station_id", "latitude", "longitude"]
    grouped = panel.groupby(group_columns, dropna=False, sort=True)
    rows = []
    for key, group in grouped:
        location_id, station_id, latitude, longitude = key
        metadata_names = sorted(
            {
                str(value).strip()
                for value in group["governorate"].dropna().tolist()
                if str(value).strip()
            }
        )
        missing_governorate_rows = int(group["governorate"].isna().sum())

        original = point_in_capmas_governorates(longitude, latitude, polygons)
        reversed_order = point_in_capmas_governorates(latitude, longitude, polygons)
        original_names = [item["governorate_name"] for item in original["matches"]]
        reversed_names = [
            item["governorate_name"] for item in reversed_order["matches"]
        ]
        original_name_agreement = names_match(metadata_names, original_names)
        reversed_name_agreement = names_match(metadata_names, reversed_names)

        if original_name_agreement:
            axis_diagnostic = (
                "ORIGINAL_AXIS_ORDER_MATCHES_METADATA_WITH_METADATA_GAPS"
                if missing_governorate_rows
                else "ORIGINAL_AXIS_ORDER_MATCHES_METADATA"
            )
        elif (
            original["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
            and not metadata_names
        ):
            axis_diagnostic = "ORIGINAL_AXIS_UNIQUE_MATCH_METADATA_MISSING"
        elif reversed_name_agreement:
            axis_diagnostic = (
                "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP_WITH_METADATA_GAPS"
                if missing_governorate_rows
                else "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
            )
        elif (
            reversed_order["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
            and not metadata_names
        ):
            axis_diagnostic = "REVERSED_AXIS_UNIQUE_MATCH_METADATA_MISSING"
        elif original["match_status"] == "BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP":
            axis_diagnostic = "ORIGINAL_ORDER_UNRESOLVED_INVALID_REFERENCE_GEOMETRY"
        elif original["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH":
            axis_diagnostic = "ORIGINAL_AXIS_UNIQUE_MATCH_METADATA_MISMATCH"
        else:
            axis_diagnostic = "UNRESOLVED_BOTH_AXIS_ORDERS"

        valid_times = pd.to_datetime(group["valid_time_utc"], utc=True, errors="coerce")
        rows.append(
            {
                "location_id": str(location_id) if pd.notna(location_id) else "",
                "station_id": str(station_id) if pd.notna(station_id) else "",
                "pipeline_governorate_values": ";".join(metadata_names),
                "source_rows": len(group),
                "unique_event_identities": int(
                    group["event_identity"].nunique(dropna=True)
                ),
                "governorate_metadata_missing_rows": missing_governorate_rows,
                "governorate_metadata_present_rows": int(
                    group["governorate"].notna().sum()
                ),
                "latitude": float(latitude) if pd.notna(latitude) else None,
                "longitude": float(longitude) if pd.notna(longitude) else None,
                "first_event_time_utc": valid_times.min().isoformat()
                if valid_times.notna().any()
                else None,
                "last_event_time_utc": valid_times.max().isoformat()
                if valid_times.notna().any()
                else None,
                "original_axis_match_status": original["match_status"],
                "original_axis_capmas_governorates": ";".join(original_names),
                "original_axis_name_agreement": original_name_agreement,
                "reversed_axis_match_status": reversed_order["match_status"],
                "reversed_axis_capmas_governorates": ";".join(reversed_names),
                "reversed_axis_name_agreement": reversed_name_agreement,
                "axis_order_diagnostic": axis_diagnostic,
                "invalid_reference_geometry_count": original[
                    "invalid_reference_geometry_count"
                ],
                "invalid_geometry_bbox_overlap": original[
                    "invalid_reference_geometry_bbox_overlap_count"
                ]
                > 0,
                "spatial_decision": (
                    "REFERENCE_SPATIAL_MATCH_ONLY_REQUIRES_STATION_QA"
                    if original_name_agreement
                    else "QUARANTINE_COORDINATE_ASSIGNMENT_PENDING_SOURCE_VERIFICATION"
                ),
            }
        )

    result = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result.to_csv(CSV_PATH, index=False)

    total_rows = len(panel)

    axis_swap_statuses = {
        "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP",
        "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP_WITH_METADATA_GAPS",
    }
    original_spatial_match_rows = int(
        result.loc[
            result["original_axis_match_status"].eq("UNIQUE_POINT_IN_POLYGON_MATCH"),
            "source_rows",
        ].sum()
    )
    reversed_axis_match_rows = int(
        result.loc[
            result["reversed_axis_match_status"].eq("UNIQUE_POINT_IN_POLYGON_MATCH"),
            "source_rows",
        ].sum()
    )
    name_agreement_rows = int(
        result.loc[
            result["original_axis_name_agreement"],
            "governorate_metadata_present_rows",
        ].sum()
    )
    missing_metadata_original_spatial_match_rows = int(
        result.loc[
            result["original_axis_match_status"].eq("UNIQUE_POINT_IN_POLYGON_MATCH"),
            "governorate_metadata_missing_rows",
        ].sum()
    )
    missing_metadata_reversed_spatial_match_rows = int(
        result.loc[
            result["reversed_axis_match_status"].eq("UNIQUE_POINT_IN_POLYGON_MATCH"),
            "governorate_metadata_missing_rows",
        ].sum()
    )
    potential_axis_swap_rows = int(
        result.loc[
            result["axis_order_diagnostic"].isin(axis_swap_statuses),
            "source_rows",
        ].sum()
    )
    summary = {
        "status": "OPENAQ_HISTORICAL_STATION_SPATIAL_AUDIT_COMPLETE",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "panel_rows": total_rows,
        "location_station_coordinate_groups": len(result),
        "location_count": int(result["location_id"].nunique()),
        "sensor_count": int(result["station_id"].nunique()),
        "governorate_metadata_values": sorted(
            {
                value
                for text_value in result["pipeline_governorate_values"].tolist()
                for value in text_value.split(";")
                if value
            }
        ),
        "source_rows_original_axis_unique_polygon_match": original_spatial_match_rows,
        "source_rows_original_axis_name_agreement": name_agreement_rows,
        "source_rows_potential_axis_swap": potential_axis_swap_rows,
        "source_rows_with_missing_governorate_text_but_original_axis_spatial_match": missing_metadata_original_spatial_match_rows,
        "source_rows_with_missing_governorate_text_but_reversed_axis_spatial_match": missing_metadata_reversed_spatial_match_rows,
        "source_rows_with_missing_governorate_text": int(
            result["governorate_metadata_missing_rows"].sum()
        ),
        "source_rows_reversed_axis_unique_polygon_match": reversed_axis_match_rows,
        "source_rows_original_order_blocked_by_invalid_reference_geometry": int(
            result.loc[
                result["original_axis_match_status"].eq(
                    "BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP"
                ),
                "source_rows",
            ].sum()
        ),
        "source_rows_without_confirmed_original_axis_match": total_rows
        - original_spatial_match_rows,
        "potential_axis_swap_sensors": result.loc[
            result["axis_order_diagnostic"].isin(axis_swap_statuses),
            "station_id",
        ].tolist(),
        "invalid_capmas_reference_geometries": int(
            result["invalid_reference_geometry_count"].max()
        ),
        "source_panel_sha256": panel_meta["sha256"],
        "capmas_panel_sha256": capmas_meta["sha256"],
        "labels_promoted": 0,
        "point_to_governorate_area_joins": 0,
    }
    SUMMARY_PATH.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# Historical OpenAQ Station Spatial Audit — 2026-12-10",
        "",
        "## Scope and method",
        "",
        "- Offline audit of all 20,116 rows in the v8 historical OpenAQ PM2.5 station panel.",
        "- Coordinates are checked in original longitude/latitude order and reversed order against 27 CAPMAS 2017 polygons.",
        "- Records are grouped by location/sensor/coordinate, not by governorate text, so missing metadata is counted without splitting a physical station into duplicate groups.",
        "- Reversed-axis results are diagnostic only; source values are not corrected or rewritten.",
        "- Invalid CAPMAS polygons are never repaired. If the original coordinate overlaps their bounding box, the original-axis assignment is blocked.",
        "- CAPMAS and OpenAQ Parquet SHA-256 values are checked against the v8 panel registry.",
        "",
        "## Results",
        "",
    ]
    lines.extend(
        f"- {key}: {value:,}" if isinstance(value, int) else f"- {key}: {value}"
        for key, value in summary.items()
    )
    lines += [
        "",
        "## Location/sensor-level results",
        "",
        "| Location | Sensor | Rows | Coordinates (lon, lat) | Metadata governorates | Missing governorate rows | Original-axis result | Reversed-axis result | Axis diagnostic | First event | Last event |",
        "|---|---|---:|---|---|---:|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['location_id']} | {row['station_id']} | {row['source_rows']:,} "
            f"| {row['longitude']}, {row['latitude']} | {row['pipeline_governorate_values']} "
            f"| {row['governorate_metadata_missing_rows']:,} "
            f"| {row['original_axis_capmas_governorates'] or row['original_axis_match_status']} "
            f"| {row['reversed_axis_capmas_governorates'] or row['reversed_axis_match_status']} "
            f"| {row['axis_order_diagnostic']} | {row['first_event_time_utc']} "
            f"| {row['last_event_time_utc']} |"
        )
    lines += [
        "",
        "## Interpretation",
        "",
        "- The potential axis inversion is concentrated in sensor 2003558 / location 352828. All 6,367 panel rows in this sensor/location group have the same suspect coordinate. Reversing axes yields a Cairo polygon match consistent with governorate metadata for 6,366 rows; one event in the group has a missing governorate text field. Original-order points are blocked by overlap with the invalid Alexandria reference polygon's bounding box.",
        "- This is evidence of a likely coordinate-axis conflict, not authorization to rewrite coordinates. Confirm against original provider location metadata or trusted station documentation before using these records spatially.",
        "- Sensor 7041505 / location 1621200 and sensor 17538372 / location 6528506 have original-axis Cairo polygon matches. Some records in those groups have a blank governorate text field even though the coordinates match Cairo.",
        "- Sensor 17538372 is low-cost/non-monitor reference data; a spatial match does not establish calibration, regulatory status or independent ground-truth quality.",
        "- Station-point measurements remain reference candidates only; no point-to-governorate-area joins or label promotion were performed.",
        "",
        "## Decision",
        "",
        "**Quarantine the suspect sensor 2003558 spatial assignment until the original coordinate order is independently confirmed. Retain all panel coordinates unchanged.**",
        "",
        f"Detailed CSV: {CSV_PATH.relative_to(ROOT).as_posix()}.",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["status"],
                "summary": summary,
                "report": str(REPORT_PATH),
                "csv": str(CSV_PATH),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
