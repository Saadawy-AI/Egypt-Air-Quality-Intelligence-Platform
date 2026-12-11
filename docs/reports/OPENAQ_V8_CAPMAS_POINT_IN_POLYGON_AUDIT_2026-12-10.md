# OpenAQ v8 vs CAPMAS 2017 Point-in-Polygon Audit — 2026-12-10

## Method

- Offline spatial audit of the seven frozen OpenAQ live events; no API or Kafka operation.
- Coordinates interpreted as longitude/latitude and checked against all 27 CAPMAS 2017 GeoJSON polygons.
- Predicate: covers, so points exactly on polygon boundaries count as matches.
- No nearest-centroid fallback, fuzzy name mapping, polygon repair or arbitrary resolution of multiple matches.
- Two CAPMAS reference polygons are invalid due to self-intersections. They are not repaired; a point is blocked only if its coordinate falls inside an invalid polygon bounding box, as exact membership there cannot be certified.
- CAPMAS Parquet SHA-256 verified against the v8 panel manifest.

## Results

- live_events: 7
- capmas_governorate_polygons: 27
- unique_locations: 3
- unique_sensors: 7
- unique_pipeline_governorates: 1
- unique_polygon_matches: 6
- no_polygon_match: 0
- multiple_polygon_matches: 0
- invalid_reference_geometries_in_capmas_reference: 2
- invalid_reference_geometry_bbox_overlap_events: 1
- blocked_invalid_reference_geometry_overlap_events: 1
- pipeline_governorate_matches_polygon: 6
- pipeline_governorate_polygon_mismatches: 0
- potential_latitude_longitude_axis_swap_events: 1
- labels_promoted: 0
- point_measurements_joined_to_governorate_areas: 0

## Event-level assignments

| Location | Sensor | Pollutant | Coordinates (lon, lat) | Pipeline governorate | CAPMAS match | Reversed-axis match | Axis diagnostic | Decision |
|---|---|---|---|---|---|---|---|---|
| 352828 | 2003558 | PM25 | 30.04102, 31.23378 | Cairo | BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP | Cairo | POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP | HOLD_SPATIAL_ASSIGNMENT_REQUIRES_REVIEW |
| 1621200 | 7041505 | PM25 | 31.23289, 30.04147 | Cairo | Cairo | BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP | ORIGINAL_AXIS_ORDER_MATCHES_METADATA | REFERENCE_SPATIAL_MATCH_ONLY_NOT_A_LABEL |
| 6528506 | 17538371 | PM1 | 31.63850168272893, 30.099407670574287 | Cairo | Cairo | NO_POLYGON_MATCH | ORIGINAL_AXIS_ORDER_MATCHES_METADATA | REFERENCE_SPATIAL_MATCH_ONLY_NOT_A_LABEL |
| 6528506 | 17538372 | PM25 | 31.63850168272893, 30.099407670574287 | Cairo | Cairo | NO_POLYGON_MATCH | ORIGINAL_AXIS_ORDER_MATCHES_METADATA | REFERENCE_SPATIAL_MATCH_ONLY_NOT_A_LABEL |
| 6528506 | 17538373 | RELATIVEHUMIDITY | 31.63850168272893, 30.099407670574287 | Cairo | Cairo | NO_POLYGON_MATCH | ORIGINAL_AXIS_ORDER_MATCHES_METADATA | REFERENCE_SPATIAL_MATCH_ONLY_NOT_A_LABEL |
| 6528506 | 17538374 | TEMPERATURE | 31.63850168272893, 30.099407670574287 | Cairo | Cairo | NO_POLYGON_MATCH | ORIGINAL_AXIS_ORDER_MATCHES_METADATA | REFERENCE_SPATIAL_MATCH_ONLY_NOT_A_LABEL |
| 6528506 | 17538375 | UM003 | 31.63850168272893, 30.099407670574287 | Cairo | Cairo | NO_POLYGON_MATCH | ORIGINAL_AXIS_ORDER_MATCHES_METADATA | REFERENCE_SPATIAL_MATCH_ONLY_NOT_A_LABEL |

## Interpretation

- This audit establishes only whether a reported coordinate falls inside one CAPMAS 2017 governorate polygon. It does not verify the physical accuracy of the sensor coordinates, the sensor's regulatory status, measurement calibration, averaging interval or temporal representativeness.
- A unique polygon match and metadata-name agreement are necessary spatial QA checks, not sufficient grounds for label promotion.
- Station-point observations remain point support. They must not be silently treated as governorate-area averages or joined as area-wide labels.
- If a point falls outside or inside multiple polygons, it remains unresolved; no nearest-centroid fallback is permitted.
- A reversed-axis check is diagnostic only. If swapped coordinate order yields a unique polygon matching the metadata governorate while original order does not, the source coordinate is flagged as a potential axis swap; it is not silently corrected.

## Decision

No station observations are promoted to ML labels and no point-to-governorate-area join is performed.

Detailed CSV: data/processed/ml_multisource_v8/openaq_spatial_qa/live_openaq_capmas_point_in_polygon.csv.
