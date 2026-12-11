# OpenAQ v8 Coordinate Centroid Sanity Audit — 2026-12-10

## Method and limitations

- Offline centroid-distance anomaly screen over the frozen historical PM2.5 panel and the seven-record live OpenAQ run.
- Compares source latitude/longitude fields with the declared governorate centroid, then computes a reversed-axis diagnostic.
- The threshold is an 80 km centroid-distance anomaly threshold inherited from the existing bounded governorate-fallback logic; it is not a regulatory spatial acceptance criterion.
- This is not a point-in-polygon assignment and does not replace the CAPMAS geometry audit.
- No coordinates, labels or source artifacts were changed.

## Results

- status: OPENAQ_CENTROID_COORDINATE_SANITY_AUDIT_COMPLETE
- historical_panel_rows: 20116
- historical_location_sensor_coordinate_groups: 3
- historical_status_weighted_rows: {'DECLARED_GOVERNORATE_CENTROID_COMPATIBLE': 13749, 'POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP': 6367}
- historical_suspect_sensors: ['2003558']
- historical_suspect_rows: 6367
- live_event_rows: 7
- live_status_event_counts: {'DECLARED_GOVERNORATE_CENTROID_COMPATIBLE': 6, 'POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP': 1}
- live_suspect_sensor_ids: ['2003558']
- live_suspect_event_count: 1
- source_coordinates_modified: False
- coordinate_axis_swaps_applied: 0
- governorate_assignments_modified: False
- point_to_area_joins: 0
- labels_promoted: 0

## Historical suspect group

- Location 352828 / sensor 2003558: 6,367 rows; raw coordinates latitude=31.23378, longitude=30.04102; distance to Cairo centroid in original order 174.796 km; reversed-axis distance 0.419 km.

## Decision

**Keep sensor 2003558 / location 352828 quarantined for spatial use.** The potential axis inversion is a high-priority anomaly signal, not authority to modify coordinates. The ingestion pipeline now attaches this diagnostic status to future normalized latest-measurement events.

Detailed CSV: data/processed/ml_multisource_v8/openaq_spatial_qa/centroid_coordinate_sanity.csv.
