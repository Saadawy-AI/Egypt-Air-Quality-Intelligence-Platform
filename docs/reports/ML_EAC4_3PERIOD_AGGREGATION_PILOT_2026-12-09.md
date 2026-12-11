# EAQI CAMS EAC4 — Three-Period Aggregation Pilot

**Status:** Read-only source qualification. No training or Gold publication.

- Source: `data\analytics\cams_eac4_analysis\prepared_hourly.csv`
- Classification: **REANALYSIS_NOT_GROUND_TRUTH**
- Native cadence: 3 hours
- Local dates: 2024-01-01 through 2024-01-31
- Governorates: 27/27
- Source rows: 6,696
- Profiled governorate-period slots: 2,538
- Strictly complete slots: 2,484 (97.872%)
- Incomplete slots: 54

## Period rules

| Period | Local interval | Expected 3-hour samples |
|---|---|---:|
| Morning | 06:00–12:00 | 2 |
| Midday | 12:00–18:00 | 2 |
| Evening/Night | 18:00–06:00 next day | 4 |

Night samples from 00:00–06:00 are attributed to the previous local date,
the date on which the night period began.

## Strict completeness

A period is complete only when every expected native sample is present,
there are no duplicate timestamps, and PM2.5 is non-null. No interpolation
or forward filling is used.

- Incomplete slots by period: `{"EVENING_NIGHT": 54}`
- Incomplete slots by period-start date: `{"2023-12-31": 27, "2024-01-31": 27}`
- Minimum spatial coverage: 100.000%
- Minimum effective grid cells: 1.064
- PM2.5 null rows: 0
- Duplicate source keys: 0
- PM10: not present in this pilot export; remains a separate source blocker.

## Interpretation and limits

This verifies only that the existing January 2024 EAC4 sample can be mapped
to the approved three-period product windows. It does not establish multi-season
training depth, operational forecast skill, station-level accuracy, PM10
availability, or seven-day forecast capability. EAC4 remains modeled reanalysis,
not ground-monitor truth and not an operational forecast.

**Decision:** use these period rules as a candidate aggregation contract for
the EAC4 source cohort, subject to extension across multiple years and a
separate independent observational validation study.
