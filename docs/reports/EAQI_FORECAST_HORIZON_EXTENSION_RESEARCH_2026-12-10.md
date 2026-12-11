# EAQI Forecast-Horizon Extension Research — 10 December 2026

## Purpose

Continue the source qualification after the CAMS Global live-response audit showed only three complete future Cairo dates for PM2.5 and PM10 under the project's three-period contract. This is a documentation and source-feasibility review only. No external provider API was called, no new dataset was downloaded, and no credentials or cloud resources were used.

## Product contract being protected

- 26 governorates (Damietta excluded by explicit project scope; no outside-grid substitution).
- PM2.5 and PM10.
- Cairo-local periods: morning 06:00–12:00, midday 12:00–18:00, evening/night 18:00–06:00 next day.
- Five complete future Cairo dates.
- PM concentration outputs remain distinct from official AQI.
- Every candidate source must preserve issue/run time, forecast lead, valid time, source/model version, true availability time, retrieval time, native units, raw artifact hash and geographic support.
- No filling of unsupported hours with weather data, reanalysis, persistence or another provider without an explicitly separate product and validation contract.

## Executive finding

**A promising longer-range model now exists: ECMWF AIFS-COMPO. However, its machine-readable forecast data are not yet publicly available according to ECMWF's current announcement. It cannot yet be qualified or integrated.**

ECMWF's announcement dated 16 October 2026 says AIFS-COMPO produces global atmospheric-composition forecasts up to 10 days, and its chart products include surface PM2.5 and PM10. The same announcement says the underlying AIFS-COMPO data will be made available in the future as the system matures and undergoes further validation. Therefore, the charts are not a substitute for a reproducible, machine-readable source feed. The public claim also does not yet prove that both PM fields have complete 3-hourly data through the full ten-day range.

The technical preprint makes an important distinction: the explicit 10-day case study is for the Antarctic ozone hole, while the PM2.5/PM10 section evaluates performance against observations in North America, Europe and China without establishing 10-day PM skill. It reports lower RMSE in four of six regional/pollutant cases, comparable results for PM2.5 in Europe and PM10 in North America, and notes that PM10 remains more challenging at longer leads. Therefore, the 10-day horizon must not yet be claimed as a validated ten-day PM2.5/PM10 forecast. The evaluation networks described in the preprint do not establish Egypt-specific accuracy.

AIFS-COMPO is also not an independent-input ensemble relative to CAMS: it is trained on CAMS EAC4 and operational CAMS analysis/forecast data, and starts from operational CAMS analyses. It may provide a distinct AI forecast trajectory, but its upstream lineage must remain explicit and correlated-source assumptions must be retained.

The accompanying ECMWF-authored technical preprint describes an approximately 80-km global grid, three-hourly output, and surface PM1/PM2.5/PM10 variables. It supports the technical plausibility of mapping the 3-hour data to the project's 6-hour/12-hour periods, but the specific ten-day range and live PM field completeness still require confirmation from the released data product.

## Candidate comparison

| Source | PM fields | Stated horizon | Temporal grain | Egypt/global support | Data access now | Decision for this project |
|---|---|---:|---|---|---|---|
| CAMS Global IFS-COMPO / Open-Meteo CAMS Global | PM2.5, PM10 | 5 days / 120 h | Hourly surface forecast | Global; tested 26 governorates | Machine-readable ADS/API | Qualified structurally for 26 governorates, but current full-period PM coverage is only 3 future Cairo dates after issue availability |
| ECMWF AIFS-COMPO | Surface PM2.5, PM10 | Up to 10 days (official public announcement) | Technical paper: 3-hourly | Global; about 80 km in the paper | Charts announced; underlying forecast data not yet publicly released per ECMWF | **Priority candidate; blocked pending machine-readable release and PM-specific 10-day coverage proof** |
| Monash TRACE Global Air Pollution Forecasting | PM2.5, PM10, NO2, O3 | 5 forecast dates per issue (lead days 0–4 in current product) | Daily means, UTC calendar day | Global 0.1° land grid | Authenticated API/GeoTIFF; account and bearer token required | Candidate for a separate daily-mean product only; does not supply three intraday periods |
| NASA GEOS-CF | Near-surface PM2.5, PM10 | 5 days | Hourly average / hourly instantaneous products are documented | Global | Data portal / CFAPI access route | Useful independent model comparator, but does not extend the five-day model horizon; research product |
| Google Air Quality API | PM concentrations included in forecast payload | Up to 96 h | Hourly | 100+ countries; location-level | Authenticated Google Cloud API | Rejected for five-day horizon |
| Tomorrow.io Air Quality | PM2.5 and PM10 fields | Field availability up to +100 h | Hourly | Global API claims; location-level | Premium layer / API key | Rejected for five complete future dates; +100 h is shorter than the project's full 5-date period windows |
| Weatherbit Air Quality | PM2.5, PM10 | 72 h | Hourly | Global | API key | Rejected for horizon |
| Foreca Air Quality | PM2.5, PM10 | Up to 85 h hourly; daily up to 4 days | Hourly/daily | Worldwide | API key | Rejected for horizon |
| Xweather Air Quality | PM2.5, PM10 among pollutant fields | Up to 4 days of hourly/daily forecasts | Hourly/daily | Global | Client ID/secret | Rejected for horizon |
| OpenWeather Air Pollution | PM2.5, PM10 | 4 days | Hourly | Global coordinates | API key | Rejected for horizon |

## AIFS-COMPO: technical qualification gates

AIFS-COMPO is the only located candidate with an officially announced forecast horizon long enough to plausibly cover five complete future dates after normal issue latency.

It must not be promoted based on the news announcement or chart images alone. When ECMWF publishes the underlying data, the project must verify all the following from raw forecast files:

1. Product identifier, model version, run/initialization cycle, issue time and actual availability timestamp.
2. PM2.5 and PM10 are available at the surface, not only as total-column or pressure-level quantities.
3. Both pollutants have continuous valid times extending far enough to cover the project's final overnight period. A five-date contract ending with the 18:00–06:00 period on D+5 needs 136 forecast hours from a 12 UTC issue cycle, or 148 hours from a 00 UTC issue cycle. With the documented 10-hour availability delay, that is 126 or 138 hours after publication respectively. After the nominal 10-hour publication delay, only 110 hours remain in the 120-hour CAMS forecast. The required post-publication lead is 126 or 138 hours, so the current run is short by 16–28 hours, depending on the cycle.
4. The claimed 10-day horizon applies to both PM2.5 and PM10, rather than only to selected variables or showcase cases.
5. Native temporal cadence and field semantics are compatible with the 6h/6h/12h output periods. The paper describes 3-hourly outputs; this must be checked against the actual released product.
6. Native units, missing-value encoding, model grid and geospatial coordinates are captured from the files.
7. Grid-cell support is audited against all 27 CAPMAS polygons by code; Damietta remains excluded and no outside-cell substitution is allowed.
8. Response/file hashes, issue/run lineage and source availability are retained in immutable snapshots.
9. A chronological evaluation is run against eligible measured observations where permission, QA, calibration, temporal averaging and spatial support allow it. CAMS EAC4 or IFS-COMPO agreement alone is not independent station validation.
10. Model upgrades and forecast changes are versioned as distinct source cohorts.

**Important distinction:** the preprint documents independent evaluation against several observation networks, but the project still needs to inspect Egypt-specific station coverage and the actual evaluation data before making any Egypt-level accuracy claim.

## Monash TRACE: useful but different grain

The current Monash site describes:
- a global 0.1° land grid;
- daily GeoTIFF outputs for PM2.5, PM10, NO2 and O3;
- a mean concentration and a standard-deviation band;
- a new daily issue and five forecast dates with lead days 0–4;
- a token-protected API, including an endpoint to list available issue dates and a separate endpoint to retrieve each pollutant/lead-day GeoTIFF.

This is a serious candidate for a **separate daily-average forecast track**. It cannot be directly transformed into the project's morning, midday and evening/night predictions because the published product is a daily mean, not a subdaily series. The latest issue's lead-day-0 forecast also represents the issue date's UTC daily average; depending on publication time, that is not necessarily a wholly future calendar day. The five listed dates therefore must not be assumed to equal five complete future Cairo dates.

No Monash account was created, no token was requested, and no API or GeoTIFF was downloaded.

## Why not stretch the existing five-day CAMS data?

The live audit confirmed that the seven-day Open-Meteo time axis does not mean seven days of particulate forecasts: PM2.5 and PM10 values were populated only for lead hours 0–120. Open-Meteo weather did cover five complete days, but weather is not PM concentration and cannot fill the missing pollutant horizons.

The three-period contract includes a 12-hour overnight window that ends the next morning. For five future dates after the issue becomes available, the last overnight period needs valid pollutant forecasts through approximately lead hour 136 (the exact value depends on the available issue cycle and time-zone conversion). A 120-hour forecast cannot satisfy that complete-date contract. No extrapolation, interpolation, persistence extension, or cross-source substitution is approved.

## Recommended next implementation sequence

1. Keep CAMS Global as the currently qualified 26-governorate source for supported short-range PM periods.
2. Add AIFS-COMPO to the source registry as `RESEARCH_CANDIDATE_DATA_NOT_YET_PUBLIC`, not as a usable predictor or target.
3. Monitor ECMWF's official data-release notice. Do not scrape chart images or infer numeric fields from visual charts.
4. Once files are available, run a bounded raw-data pilot for one 00/12 cycle and Egypt subset; validate PM2.5/PM10, temporal coverage, units, availability and CAPMAS spatial support before expanding.
5. Keep Monash as a separately scoped daily-mean option only if a daily-only output track is acceptable and authenticated data access is obtained.
6. Do not resume the operational multi-source training build until source-level point-in-time evidence and eligible independent station labels exist.

## Source references

- ECMWF announcement, 16 October 2026: https://www.ecmwf.int/en/about/media-centre/news/2026/aifs-compo-ai-atmospheric-composition-forecasting
- AIFS-COMPO preprint, arXiv:2604.03300: https://arxiv.org/abs/2604.03300
- Monash TRACE Global Air Pollution Forecasting: https://www.trace-climatehealth.org/
- NASA GEOS-CF FAQ: https://gmao.gsfc.nasa.gov/gmao-products/geos-cf/faq_geos-cf/
- Google Air Quality forecast endpoint: https://developers.google.com/maps/documentation/air-quality/forecast
- Tomorrow.io Air Quality field availability: https://docs.tomorrow.io/reference/data-layers-air
- Weatherbit Air Quality forecast: https://cdn.weatherbit.io/api/airquality-forecast
- Foreca Air Quality API: https://business.foreca.com/weather-api/air-quality-api
- Xweather Air Quality Forecasts: https://www.xweather.com/docs/weather-api/endpoints/airquality-forecasts
- OpenWeather Air Pollution: https://openweathermap.org/api/air-pollution

## Execution boundary

This research note does not constitute operational qualification, permission to access a restricted service, approval to ingest another provider, or permission to train or deploy a model. All findings remain subject to raw-response verification, data-use terms, and the existing EAQI source-vintage gates.
