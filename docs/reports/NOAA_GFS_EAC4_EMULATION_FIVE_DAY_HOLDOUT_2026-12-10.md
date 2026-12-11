# NOAA GFS → CAMS EAC4 — Five-Day Holdout Slice

- Generated (Cairo): 2026-12-10T21:28:52.741604+02:00
- Snapshot: 76e967534c9224ec1f3f71100f165bf480e601ef0b87e501c55a6ce56030681e
- Scope: existing untouched test predictions only; no fit, tuning, or API calls.
- Target semantics: CAMS EAC4 modeled reanalysis, not station observations.
- Lead cutoff: 138 hours, including the day-five evening/night feature anchor.

## Overall metrics

| Pollutant | Rows | Model MAE | Baseline MAE | Model RMSE | Baseline RMSE | MAE gain % | RMSE gain % | Both-metric gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| PM25 | 6480 | 13.652 | 13.498 | 20.752 | 21.271 | -1.14 | 2.44 | False |
| PM10 | 6480 | 20.230 | 20.141 | 30.648 | 30.986 | -0.44 | 1.09 | False |

**Decision:** SEASONAL_BASELINE_REMAINS_PREFERRED_UNDER_BOTH_METRICS_GATE

## Interpretation

The five-day slice is useful research evidence, but it does not clear the predeclared requirement that ML beat the seasonal governorate-period baseline on both MAE and RMSE. The result must not be used to tune these candidates; future candidate comparison needs a new chronological evaluation cohort.

## Limitations

- Targets are CAMS EAC4 modeled-reanalysis values, not station observations.
- GFS provider publication/availability at historical issue time remains unverified.
- The input cohort uses 16 weekly held-out issue cycles, not daily issue cycles.
- The 5-day slice is now evaluated and must not be reused as a tuning set.
- A positive RMSE gain alone is insufficient when MAE does not improve under the predeclared both-metrics gate.

## Machine-readable report

docs/reports/NOAA_GFS_EAC4_EMULATION_FIVE_DAY_HOLDOUT_2026-12-10.json
