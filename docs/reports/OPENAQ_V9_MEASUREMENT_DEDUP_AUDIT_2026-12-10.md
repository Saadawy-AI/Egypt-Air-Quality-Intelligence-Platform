# OpenAQ v9 Measurement Deduplication Audit — 2026-12-10

## Method

- Compared Bronze PM2.5 rows with the historical station PM2.5 panel using sensor ID, UTC event time, standardized value and normalized equivalent unit spelling.
- Unit normalization harmonizes string aliases such as microgram per cubic metre spellings; it does not convert physical units.
- Audit is read-only. No rows were removed or source files changed.

## Results

- Bronze PM2.5 variable rows: 518.
- Unique Bronze PM2.5 event grains: 226.
- 225 event grains / 517 variable rows match the existing 20,116-row historical station panel.
- One new event grain / one variable row is not present in the historical panel.
- 30 Bronze event grains have repeated Kafka copies, totalling 292 extra variable-row copies beyond one per grain.
- Historical station panel itself contains one repeated grain with two rows.

## The one new event grain

| Sensor | Location | Governorate | Event time (UTC) | Value | Unit |
|---|---|---|---|---:|---|
| 17538372 | 6528506 | Cairo | 2026-12-10 13:00:00+00:00 | 39.1 | ug/m3 |

The unmatched grain is sensor 17538372 / location 6528506: PM2.5 = 39.1 µg/m³ at 2026-12-10 13:00 UTC, retrieved at 14:04 UTC. This is a new event-time record relative to the historical panel. The location is flagged as a non-monitor/low-cost site, so it remains a reference candidate only, not an approved label or regulatory-grade ground truth.

## Repeated Bronze copies by sensor

| Sensor | Duplicate event grains | Extra copies | Copies in duplicate groups |
|---|---:|---:|---:|
| 17538372 | 28 | 45 | 73 |
| 2003558 | 1 | 123 | 124 |
| 7041505 | 1 | 124 | 125 |

## Suspect sensor 2003558 / location 352828

| Event time (UTC) | Value | Unit | Bronze copies | Distinct Kafka offsets | Historical panel rows |
|---|---:|---|---:|---:|---:|
| 2023-09-25 15:00:00+00:00 | 35.0 | ug/m3 | 124 | 124 | 1 |

All 124 Bronze copies for sensor 2003558 resolve to one event grain: 2023-09-25 15:00 UTC, PM2.5 = 35.0 µg/m³. The same grain is already in the historical station panel. The 124 distinct Kafka offsets are repeated retrieval/ingestion copies of one old latest measurement, not 124 independent observations. This sensor's coordinate assignment is separately quarantined.

## Decision

**Do not count repeated Kafka copies as additional observations. Preserve the source panels. Any future deduplication must be a versioned downstream view retaining Kafka offsets and response hashes. Keep the one new low-cost PM2.5 event reference-only pending sensor-quality approval.**

Detailed event-grain CSV: data/processed/ml_multisource_v9/openaq_dedup_audit/bronze_pm25_event_grain_reconciliation.csv.
