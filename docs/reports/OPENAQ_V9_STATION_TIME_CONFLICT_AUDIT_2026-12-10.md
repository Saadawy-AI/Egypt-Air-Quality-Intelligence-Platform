# OpenAQ v9 PM2.5 Station-Time Conflict Audit — 2026-12-10

## Method

- Groups rows by sensor ID and UTC event time, without including observed value in the grouping key.
- Detects whether multiple distinct numeric values or units exist for the same sensor/time within Bronze and within the historical station panel.
- Compares value sets between Bronze and station panel for common sensor/time grains.
- Read-only; no deduplication, conflict selection, or source mutation is performed.

## Results

- status: OPENAQ_V9_STATION_TIME_CONFLICT_AUDIT_COMPLETE
- bronze_pm25_variable_rows: 518
- bronze_station_time_grains: 221
- bronze_station_time_internal_value_or_unit_conflict_groups: 5
- bronze_rows_in_internal_conflict_groups: 10
- historical_station_pm25_rows: 20,116
- historical_station_time_grains: 20,105
- historical_station_internal_value_or_unit_conflict_groups: 10
- historical_station_rows_in_conflict_groups: 20
- cross_panel_station_time_common_grains: 220
- cross_panel_value_set_match_groups: 215
- cross_panel_value_set_conflict_groups: 5
- source_panel_mutated: 0
- deduplication_applied: 0
- conflict_resolution_applied: 0

## Highest-priority conflict groups

| Sensor | Event time (UTC) | Bronze rows | Bronze values | Historical rows | Historical values | Cross-panel conflict |
|---|---|---:|---|---:|---|---|
| 17538372 | 2026-11-14 22:00:00+00:00 | 1 | [50.3] | 2 | [48.6, 50.3] | True |
| 17538372 | 2026-11-14 23:00:00+00:00 | 1 | [48.6] | 2 | [48.6, 50.8] | True |
| 17538372 | 2026-11-15 22:00:00+00:00 | 1 | [31.2] | 2 | [30.9, 31.2] | True |
| 17538372 | 2026-11-23 03:00:00+00:00 | 2 | [41.1] | 2 | [41.1, 57.5] | True |
| 17538372 | 2026-11-23 04:00:00+00:00 | 1 | [57.5] | 2 | [57.5, 78.1] | True |
| 17538372 | 2026-11-17 20:00:00+00:00 | 2 | [39.5, 40.9] | 2 | [39.5, 40.9] | False |
| 17538372 | 2026-11-17 21:00:00+00:00 | 2 | [36.6, 39.5] | 2 | [36.6, 39.5] | False |
| 17538372 | 2026-11-17 23:00:00+00:00 | 2 | [27.7, 32.2] | 2 | [27.7, 32.2] | False |
| 17538372 | 2026-11-23 01:00:00+00:00 | 2 | [28.2, 32.4] | 2 | [28.2, 32.4] | False |
| 17538372 | 2026-11-23 02:00:00+00:00 | 2 | [32.4, 41.1] | 2 | [32.4, 41.1] | False |

## Interpretation

The five cross-panel value-set mismatches are partial-coverage cases: the single Bronze value is present in the historical station panel, but the historical panel retains an additional competing value for the same sensor and event time. They are not cases where the Bronze value is absent from the historical panel. These variants remain unresolved observations and should be quarantined from supervised evaluation until source-level conflict rules are established. The five Bronze internal-conflict groups are different: both competing values are present in Bronze and the same pair is present in the historical panel.

## Decision

**Do not select one of conflicting station-time values automatically. Preserve original records, quarantine ambiguous grains from supervised evaluation, and resolve against provider/sensor QA evidence before any label use.**

Detailed CSV: data/processed/ml_multisource_v9/openaq_dedup_audit/pm25_station_time_conflicts.csv.
