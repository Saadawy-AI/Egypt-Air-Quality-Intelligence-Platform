# EAQI Five-Day Research Forecast — Streamlit Integration

**Date:** 11 December 2026
**Status:** Integrated and locally verified
**Dashboard:** `http://localhost:18501/06_AI_Five_Day_Research_Forecast`

## Delivered

- Added `streamlit/pages/06_AI_Five_Day_Research_Forecast.py` as a separate five-day daily research page.
- Added `streamlit/research_daily_forecast.py` with strict manifest SHA-256, release-gate, schema, row-count, governorate, date, pollutant, AQI-range and methodology validation.
- Integrated the page and loader into `infra/docker/streamlit.Dockerfile`.
- Added Compose environment configuration and a read-only mount of the exact forecast run directory at `/opt/eaqi-research-current`.
- Kept the operational page 05 unchanged and separate from this research-only product.
- Added unit tests in `testing/unit/streamlit/test_research_daily_forecast.py`.

## Dashboard capabilities

- Select one of the 26 available governorates and one of five Cairo-local forecast dates.
- Daily 24-hour PM2.5, PM10 and derived AQI values with category and dominant pollutant.
- Five-day pollutant trend and daily AQI charts.
- Daily governorate comparison and top-ten AQI ranking.
- Full selected-governorate table and CSV/Excel downloads.
- Run metadata, GFS cycle, forecast dates, source availability caveat and explicit research-only warnings.

## Data binding

- Batch: `eaqi_20261211_5day_gfs_20261210T0000Z`
- Forecast dates: 11–15 December 2026 (Africa/Cairo)
- Coverage: 26 governorates × 5 dates = 130 daily rows; Damietta remains excluded.
- Daily AQI method: US EPA 2024 PM 24-hour breakpoints; not an Egyptian national AQI.
- PM targets: CAMS EAC4 modeled-reanalysis semantics; not station observations.
- Provider publication availability is unverified; Point-in-Time eligibility and operational release remain blocked.
- The dashboard now reads from a stable daily publication directory. Windows Task Scheduler runs the publisher each day and updates that directory only after a complete, validated batch is available; each timestamped source/model batch remains immutable.

## Verification

- Daily loader against the actual run: 130 rows, 26 governorates, five dates — passed.
- New loader tests: 5 passed.
- Complete Streamlit unit tests: 33 passed.
- Ruff: passed.
- Python compile checks: passed.
- Docker Compose configuration validation: passed.
- Docker image rebuilt and Streamlit service recreated successfully.
- Streamlit AppTest against the container page: zero exceptions, 7 metrics, 2 selectors, 2 download buttons.
- HTTP root route: 200; page route: 200; Streamlit health endpoint: `ok`.
- Docker mount inspection confirms forecast data is mounted read-only.
- `git diff --check`: passed (only pre-existing line-ending normalization warnings).

## Release boundary

This integration is available on the user's local machine through the existing localhost dashboard. It is not a public internet deployment. No Azure/Databricks compute, cloud job, commit or push was performed. The existing operational forecast page and its approval gates were not changed.
