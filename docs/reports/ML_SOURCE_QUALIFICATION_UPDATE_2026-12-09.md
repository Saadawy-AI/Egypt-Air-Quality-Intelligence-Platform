# EAQI ML Source Qualification — Update

**Date:** 2026-12-09
**Status:** Read-only qualification update. No ADS download, model training, inference, or Gold publication.

## 1. Newly reconciled existing CAMS evidence

A previously generated local CAMS EAC4 analytical snapshot was found and reconciled with the ML source-readiness findings:

- Dataset: CAMS Global Reanalysis EAC4, PM2.5.
- Period currently staged: 2024-01-01 through 2024-01-31 (Africa/Cairo reporting).
- Native temporal cadence: 3 hours.
- Spatial support: 27 CAPMAS governorates, area-weighted aggregation using the validated 2017 boundaries.
- Hourly-grain rows: 6,696 (= 31 days × 8 native samples/day × 27 governorates).
- Source-level validation: 6,696/6,696 expected governorate/time keys; zero duplicate keys, PM2.5 nulls, or negative values in the audited sample.
- Classification: modeled atmospheric reanalysis, **not ground-monitor observations and not an operational forecast**.

This means an EAC4 PM2.5 slice is already present locally and spatially mapped for all governorates. It does not remove the historical-depth blocker: the verified analytical snapshot contains one month only.

## 2. Three-period aggregation pilot

Reusable read-only audit:
`ml/evaluation/audit_eac4_3period_aggregation.py`

Pilot output:
- `docs/reports/ML_EAC4_3PERIOD_AGGREGATION_PILOT_2026-12-09.md`
- `docs/reports/ML_EAC4_3PERIOD_AGGREGATION_PILOT_2026-12-09.json`

Rules tested against the native 3-hourly cadence:

| Product period | Local interval | Expected native samples |
|---|---|---:|
| Morning | 06:00–12:00 | 2 |
| Midday | 12:00–18:00 | 2 |
| Evening/Night | 18:00–06:00 next day | 4 |

Night samples between 00:00 and 06:00 are attributed to the prior local date, i.e. the date when the night period starts.

Results:
- 2,538 governorate-period groups were present in the source window.
- 2,484 groups were strictly complete (97.872%).
- 54 incomplete groups are entirely explained by the left and right data-window edges: 27 night groups attributed to 2023-12-31 and 27 night groups attributed to 2024-01-31.
- The 31 in-window morning periods and 31 in-window midday periods are complete for all 27 governorates.
- The 30 fully represented January night periods are complete for all 27 governorates.
- No interpolation or forward fill is used.

**Candidate training-label rule:** require 100% of expected native samples for the period, no duplicate timestamps, and a non-null PM2.5 mean. This is a conservative completeness rule for this source cadence; it is not yet a final cross-source policy.

## 3. PM10 status

The verified EAC4 PM2.5 export contains no PM10 target. PM10 therefore remains an unresolved historical-target blocker. Do not infer PM10 from PM2.5 or silently substitute another product. A separate source and source-specific target contract must be qualified.

## 4. Other CAMS evidence

A separate CAMS Global model-output backfill exists for December 2025–November 2026:
- 324 monthly governorate rows (27 governorates × 12 months).
- Monthly grain only in the published analytical fact.
- Provider API hourly values were interpolated from the native 3-hour CAMS Global cadence, so they are not independent hourly analyses.
- This is not the same product or period as the EAC4 January 2024 sample. Do not merge the cohorts or treat them as interchangeable labels.

## 5. ADS credential metadata check

Databricks CLI metadata confirms:
- Azure Key Vault-backed secret scope: `eaqi-ads-kv`.
- Secret key name present: `ADS-API-TOKEN`.

Only scope/key metadata was listed. The secret value was never read, printed, copied, or logged. No ADS authentication request was made, so the actual ADS API access has **not** yet been verified.

## 6. Automated checks

- New focused period-aggregation unit tests: 4 passed.
- Full ML unit test directory: **34 passed**, 1 non-failing joblib CPU-detection warning.
- Forecast YAML contract parses successfully.
- `git diff --check` passed.
- No training, inference, ADS extraction, Gold write, Job mutation, model registration, commit, or push was performed.

## 7. Remaining source qualification gates

1. Verify ADS authentication using the existing Key Vault-backed secret without exposing its value.
2. Obtain explicit approval before downloading an EAC4 multi-year pilot/backfill; the current work has deliberately remained read-only.
3. Extend the EAC4 PM2.5 cohort across multiple years and seasons, retaining original GRIB/NetCDF provenance, units, native timestamps and spatial support.
4. Identify and qualify a historical PM10 target source.
5. Qualify point-in-time archived forecast/weather vintages for the full seven-day horizon; evaluate days 6 and 7 independently.
6. Establish independent observational validation. The current OpenAQ cohort remains Cairo-only and is not a nationwide ground-truth set.
7. Only after these gates, construct governed ML Gold targets/features and authorize model training.

**Current decision:** the three-period time aggregation is now empirically tested on the existing EAC4 sample. PM2.5 has a valid one-month, 27-governorate reanalysis pilot, but there is still insufficient temporal depth for model training; PM10 and operational seven-day forecast evidence remain blockers.


## Post-report update — EAC4 PM10

The earlier PM10 blocker is now resolved at the variable-availability and bounded seasonal-sample level. ADS metadata and a one-day retrieval confirmed particulate_matter_10um / pm10; four representative months were then downloaded and reconstructed for 27 governorates. Training qualification remains pending because coverage is non-contiguous and independent observation validation is still required. Details: ML_CAMS_EAC4_PM10_MULTISEASON_QUALIFICATION_2026-12-09.md.
