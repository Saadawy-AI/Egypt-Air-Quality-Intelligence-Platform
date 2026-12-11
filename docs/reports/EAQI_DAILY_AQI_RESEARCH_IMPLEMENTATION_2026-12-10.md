# EAQI Daily AQI Research Derivation

**Date:** 10 December 2026
**Status:** Implemented and unit-tested; research-only, not an official Egyptian AQI release.

## Product
Adds one daily AQI row per governorate and Cairo-local forecast date (26 × 5 = 130 rows) from the existing PM2.5 and PM10 period predictions.

## 24-hour aggregation
The three mutually exclusive local periods cover a full 24 hours:
- Morning: 06:00–12:00 (6 h)
- Midday: 12:00–18:00 (6 h)
- Evening/Night: 18:00–06:00 next day (12 h)

Daily mean = (6 × morning + 6 × midday + 12 × evening/night) / 24.
The implementation rejects a day/pollutant if any of the three periods is absent, duplicated, non-finite, or negative. No filling or interpolation is performed.

## AQI calculation
Calculates separate PM2.5 and PM10 sub-indices using the US EPA 2024 24-hour PM breakpoints and linear interpolation; overall AQI is the maximum sub-index. The dominant pollutant is retained. This is explicitly labeled US_EPA_AQI_2024_PM_BREAKPOINTS, not an Egyptian national standard. It is also a modeled-reanalysis emulation because source PM predictions emulate CAMS EAC4, not ground measurements.

References:
- US EPA / Federal Register 2024 Appendix G: https://www.epa.gov/system/files/documents/2024-04/2024-pm-naaqs-fr-published.pdf (PM breakpoints and index equation).
- US EPA AQS AQI breakpoints reference: https://aqs.epa.gov/aqsweb/documents/codetables/aqi_breakpoints.html

## Files
- Implementation: ml/inference/daily_aqi.py
- Tests: testing/unit/test_daily_aqi.py

## Limitations
This implementation derives AQI from complete 24-hour period means. It does not create a separate AQI ML model. It does not claim official Egypt AQI, station-based validation, or health-alert eligibility. Once future ingestion provides valid daily/period PM forecasts and an Egyptian authority-approved index standard, the product can be recalibrated/reconfigured under a separately versioned standard.
