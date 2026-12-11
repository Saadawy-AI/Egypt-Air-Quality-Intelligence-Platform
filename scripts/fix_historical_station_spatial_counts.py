"""Correct row-weighted spatial QA metrics for missing governorate metadata."""

from pathlib import Path

target = (
    Path(__file__).resolve().parents[1]
    / "scripts/audit_openaq_v8_historical_station_spatial_quality.py"
)
text = target.read_text(encoding="utf-8")

text = text.replace(
    '            "governorate_metadata_missing_rows": missing_governorate_rows,',
    '            "governorate_metadata_missing_rows": missing_governorate_rows,\n'
    '            "governorate_metadata_present_rows": int(group["governorate"].notna().sum()),',
    1,
)

start = text.index("    def weighted_rows(statuses: set[str]) -> int:")
end = text.index("    SUMMARY_PATH.write_text(", start)
replacement = """    axis_swap_statuses = {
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
        (
            result["governorate_metadata_present_rows"]
            - result["governorate_metadata_missing_rows"]
        ).where(
            result["original_axis_name_agreement"], 0
        ).sum()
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
        "governorate_metadata_values": sorted({
            value
            for text_value in result["pipeline_governorate_values"].tolist()
            for value in text_value.split(";")
            if value
        }),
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
                result["original_axis_match_status"].eq("BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP"),
                "source_rows",
            ].sum()
        ),
        "source_rows_without_confirmed_original_axis_match": total_rows - original_spatial_match_rows,
        "potential_axis_swap_sensors": result.loc[
            result["axis_order_diagnostic"].isin(axis_swap_statuses),
            "station_id",
        ].tolist(),
        "invalid_capmas_reference_geometries": int(result["invalid_reference_geometry_count"].max()),
        "source_panel_sha256": panel_meta["sha256"],
        "capmas_panel_sha256": capmas_meta["sha256"],
        "labels_promoted": 0,
        "point_to_governorate_area_joins": 0,
    }
"""
text = text[:start] + replacement + text[end:]

text = text.replace(
    '"- The potential axis inversion is concentrated in sensor 2003558 / location 352828. Reversing axes yields a Cairo polygon match consistent with metadata for 6,366 rows; the original-order points are blocked by overlap with the invalid Alexandria reference polygon\'s bounding box.",',
    '"- The potential axis inversion is concentrated in sensor 2003558 / location 352828. All 6,367 panel rows in this sensor/location group have the same suspect coordinate. Reversing axes yields a Cairo polygon match consistent with governorate metadata for 6,366 rows; one event in the group has a missing governorate text field. Original-order points are blocked by overlap with the invalid Alexandria reference polygon\'s bounding box.",',
    1,
)

target.write_text(text, encoding="utf-8")
print("Corrected historical spatial audit row-weighted counters and interpretation.")
