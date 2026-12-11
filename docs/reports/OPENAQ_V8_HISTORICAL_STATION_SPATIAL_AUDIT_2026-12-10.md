# Historical OpenAQ Station Spatial Audit — 2026-12-10

## Scope and method

- Offline audit of all 20,116 rows in the v8 historical OpenAQ PM2.5 station panel.
- Coordinates are checked in original longitude/latitude order and reversed order against 27 CAPMAS 2017 polygons.
- Records are grouped by location/sensor/coordinate, not by governorate text, so missing metadata is counted without splitting a physical station into duplicate groups.
- Reversed-axis results are diagnostic only; source values are not corrected or rewritten.
- Invalid CAPMAS polygons are never repaired. If the original coordinate overlaps their bounding box, the original-axis assignment is blocked.
- CAPMAS and OpenAQ Parquet SHA-256 values are checked against the v8 panel registry.

## Results

- status: OPENAQ_HISTORICAL_STATION_SPATIAL_AUDIT_COMPLETE
- generated_at_utc: 2026-12-10T14:47:28.357032+00:00
- panel_rows: 20,116
- location_station_coordinate_groups: 3
- location_count: 3
- sensor_count: 3
- governorate_metadata_values: ['Cairo']
- source_rows_original_axis_unique_polygon_match: 13,749
- source_rows_original_axis_name_agreement: 11,858
- source_rows_potential_axis_swap: 6,367
- source_rows_with_missing_governorate_text_but_original_axis_spatial_match: 1,891
- source_rows_with_missing_governorate_text_but_reversed_axis_spatial_match: 1
- source_rows_with_missing_governorate_text: 1,892
- source_rows_reversed_axis_unique_polygon_match: 6,367
- source_rows_original_order_blocked_by_invalid_reference_geometry: 6,367
- source_rows_without_confirmed_original_axis_match: 6,367
- potential_axis_swap_sensors: ['2003558']
- invalid_capmas_reference_geometries: 2
- source_panel_sha256: a532244698f4cb93819eddbc731589d7dd72565c6781fa8a70c34bcd01957fb7
- capmas_panel_sha256: 770edd060b2b90abd0245768976c7ca1f909cf1436bd227646a64f4be0ae05ac
- labels_promoted: 0
- point_to_governorate_area_joins: 0

## Location/sensor-level results

| Location | Sensor | Rows | Coordinates (lon, lat) | Metadata governorates | Missing governorate rows | Original-axis result | Reversed-axis result | Axis diagnostic | First event | Last event |
|---|---|---:|---|---|---:|---|---|---|---|---|
| 1621200 | 7041505 | 11,855 | 31.23289, 30.04147 | Cairo | 1 | Cairo | BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP | ORIGINAL_AXIS_ORDER_MATCHES_METADATA_WITH_METADATA_GAPS | 2023-09-25T12:00:00+00:00 | 2025-03-04T12:00:00+00:00 |
| 352828 | 2003558 | 6,367 | 30.04102, 31.23378 | Cairo | 1 | BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP | Cairo | POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP_WITH_METADATA_GAPS | 2022-06-20T19:00:00+00:00 | 2023-09-25T15:00:00+00:00 |
| 6528506 | 17538372 | 1,894 | 31.63850168272893, 30.099407670574287 | Cairo | 1,890 | Cairo | NO_POLYGON_MATCH | ORIGINAL_AXIS_ORDER_MATCHES_METADATA_WITH_METADATA_GAPS | 2026-09-07T17:00:00+00:00 | 2026-11-27T06:00:00+00:00 |

## Interpretation

- The potential axis inversion is concentrated in sensor 2003558 / location 352828. All 6,367 panel rows in this sensor/location group have the same suspect coordinate. Reversing axes yields a Cairo polygon match consistent with governorate metadata for 6,366 rows; one event in the group has a missing governorate text field. Original-order points are blocked by overlap with the invalid Alexandria reference polygon's bounding box.
- A separate diagnostic-only in-memory make_valid comparison of the invalid Alexandria polygon places the original-order sensor 2003558 point inside Alexandria; the reversed-order point is not inside Alexandria and uniquely matches Cairo across the 27 polygons. This strengthens the coordinate-axis inversion finding, but the repaired geometry is not authoritative and was not saved or used to change assignments.
- This is strong evidence of a source coordinate-axis conflict, not authorization to rewrite coordinates. Confirm against original provider location metadata or trusted station documentation before using these records spatially. See docs/reports/OPENAQ_V8_CAPMAS_INVALID_GEOMETRY_DIAGNOSTIC_2026-12-10.md.
- Sensor 7041505 / location 1621200 and sensor 17538372 / location 6528506 have original-axis Cairo polygon matches. Some records in those groups have a blank governorate text field even though the coordinates match Cairo.
- Sensor 17538372 is low-cost/non-monitor reference data; a spatial match does not establish calibration, regulatory status or independent ground-truth quality.
- Station-point measurements remain reference candidates only; no point-to-governorate-area joins or label promotion were performed.

## Decision

**Quarantine the suspect sensor 2003558 spatial assignment until the original coordinate order is independently confirmed. Retain all panel coordinates unchanged.**

Detailed CSV: data/processed/ml_multisource_v8/openaq_spatial_qa/historical_station_panel_spatial_audit.csv.
