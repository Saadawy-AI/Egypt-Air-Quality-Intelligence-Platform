# EAQI Five-Day Source Qualification — 10 December 2026

- Generated (UTC): 2026-12-10T20:32:26.221147+00:00
- Scope: 26 governorates; Damietta excluded under the user's explicit approval and the CAMS spatial-support audit.
- Requested product: PM2.5 + PM10, three Cairo-local periods, five complete future dates.

## Executive decision

**CAMS Global is structurally qualified as a 26-governorate forecast-output source, but the current PM forecasts do not supply five complete future Cairo dates.** The live Open-Meteo CAMS Global response supports three complete future dates in this snapshot. Weather variables cover all five dates but cannot substitute for missing particulate forecasts.

No independent national PM2.5/PM10 station-label dataset is currently qualified. Supervised production training and operational release therefore remain blocked.

## 1. CAMS Global — direct ADS archive

- Dataset: cams-global-atmospheric-composition-forecasts
- Coverage: 26/27 CAPMAS governorates; Damietta excluded because the 0.4-degree grid has no cell centre inside its polygon.
- Grid resolution: 0.4 degrees; forecast surface fields are hourly; the tested lead range is 0–120 hours.
- Both pollutants were present for 121 hourly leads in each tested 00/12 UTC run, with no missing or negative PM values in the downloaded region.
- Native PM unit: kg m^-3; converted statistical display: µg/m³ using factor 10^9.

| Cycle | Initialization UTC | Lead count | PM2.5 finite values | PM10 finite values | Complete future Cairo dates |
|---|---|---:|---:|---:|---:|
| 00:00 | 2026-12-01T00:00:00 | 121 | 107,811 | 107,811 | 3 |
| 12:00 | 2026-12-01T12:00:00 | 121 | 107,811 | 107,811 | 4 |

Both downloaded NetCDF files and their ZIP archives passed SHA-256 verification. This was an archived historical run dated 1 December 2026; its later retrieval time does not prove when that run was originally published.

ECMWF documents 5-day global forecasts issued at 00 and 12 UTC, hourly surface forecast fields, and nominal availability guarantees of 10:00 UTC and 22:00 UTC respectively. ADS is a non-time-critical service, so the documented schedule is not treated as exact response-bound publication evidence. citeturn768811view0

## 2. Open-Meteo Air Quality — current CAMS Global response

- HTTP status: 200; retrieved at 2026-12-10T20:23:45.710534Z.
- Coverage: 26/26; PM2.5 and PM10 each have 121 valid hourly values for each governorate (leads 0–120).
- The API returned a 168-hour time axis, but the last 47 particulate hourly slots were null.
- Complete future Cairo dates under the three-period contract: 2026-12-11, 2026-12-12, 2026-12-13 (3/5).
- Raw response SHA-256: 22807c05720ef5e660ac0308c2f6dd0a445a0f42dd7942338538d1e812e3a7af (verified).

| Cairo date | PM2.5 morning | midday | evening/night | PM10 morning | midday | evening/night |
|---|---:|---:|---:|---:|---:|---:|
| 2026-12-11 | 26/26 | 26/26 | 26/26 | 26/26 | 26/26 | 26/26 |
| 2026-12-12 | 26/26 | 26/26 | 26/26 | 26/26 | 26/26 | 26/26 |
| 2026-12-13 | 26/26 | 26/26 | 26/26 | 26/26 | 26/26 | 26/26 |
| 2026-12-14 | 26/26 | 26/26 | 0/26 | 26/26 | 26/26 | 0/26 |
| 2026-12-15 | 0/26 | 0/26 | 0/26 | 0/26 | 0/26 | 0/26 |

The separate CAMS latest-model metadata endpoint reported an initialization at 00:00 UTC and availability at 09:41:24 UTC, but that metadata response is not bound to the exact air-quality payload. It cannot certify the run identity of that exact response. Open-Meteo documents a five-day CAMS Global source; a seven-day API time axis must not be mistaken for seven days of valid PM forecasts. citeturn784026search0

## 3. Open-Meteo Weather — optional predictors

- HTTP status: 200; retrieved at 2026-12-10T20:27:03.996071Z.
- Coverage: 26/26; all 168 hours are complete for all six requested weather variables in every governorate.
- All five future Cairo dates, 11–15 December 2026, have complete morning, midday and evening/night weather features.
- Raw response SHA-256: 8a93099bf570b1f3f317df8c33cc7a34c6b7dbc6c19003fb781e4fc597bfad15 (verified).
- Weather is a predictor candidate only. Complete weather data do not extend the PM2.5/PM10 target horizon.

## 4. Independent measured station sources

- OpenAQ inventory: 4 locations, 12 sensors, 4 PM2.5 sensors, 0 PM10 sensors. Three PM2.5 sensors had observations, but zero sensors passed sensor-quality, calibration, independent owner-approval and provider-availability gates. These are station-point observations concentrated around Cairo, not national governorate-area labels.
- CHMESR/EEAA: CHMESR written permission is recorded as user-confirmed; a separate EEAA permission is not treated as required under that basis. However, no official station dataset or provider data dictionary has been received in the project. The intake contract and empty templates are ready, but no official PM2.5/PM10 training labels are currently eligible.
- Existing multi-source PIT audit: 19 panels audited and 0 PIT-ready rows. CAMS Global historical panels, Open-Meteo historical Bronze, OpenAQ station observations and EAC4 remain blocked for historical as-of training under current evidence.

## 5. Other candidate source

- NASA GEOS-CF documents near-surface PM2.5 and PM10 and a five-day forecast. NASA describes it as a research product and says forecasts are usually available around eight hours after the daily 09 UTC cycle. It does not extend the horizon beyond CAMS Global and has not yet been downloaded or tested for Egypt. citeturn627226view0
- CAMS EAC4 remains retrospective reanalysis, not a forward forecast or station truth.

## 6. Final decisions and next gate

| Source | Qualification | Allowed role now |
|---|---|---|
| CAMS Global direct ADS | Structurally qualified, 26 governorates, 0–120 h | Forecast-output research/input candidate |
| Open-Meteo AQ (cams_global) | Live response qualified for 3 complete future dates | Current CAMS forecast mirror; not an independent model or station truth |
| Open-Meteo Weather | 5 complete Cairo dates verified | Optional forecast predictors only |
| OpenAQ station PM2.5 | Not approved | Reference/diagnostics only after QA |
| CHMESR/EEAA | Permission user-confirmed; data not received | Intended independent labels after actual release and QA |
| CAMS EAC4 | Research reanalysis only | Historical analysis only |
| NASA GEOS-CF | Candidate not tested in Egypt | Possible independent model comparator; same 5-day horizon |

**Step 1 is complete with a material horizon gap.** The 26-governorate scope is accepted and Damietta is excluded without spatial substitution. The live PM forecast response supplies only three complete future Cairo dates with the required overnight period. A five-day weather forecast cannot fill the missing PM forecast horizon.

To preserve five complete future dates, the project needs a particulate forecast source with a longer usable horizon than the currently tested five-day models, or a formally changed product requirement. Separately, supervised training against measured air quality remains blocked until the real CHMESR/EEAA station delivery, data dictionary and QA/calibration evidence are qualified.

No values were imputed, no outside-polygon cells were substituted, no model was trained, and no cloud job, deployment, registry write, Git commit or push was performed.

## Evidence folders

- CAMS Global: data\staging\research\cams_global_forecast_source_qualification_20261201_v1
- Open-Meteo Air Quality: data\staging\research\open_meteo_air_quality_source_qualification_20261210
- Open-Meteo Weather: data\staging\research\open_meteo_weather_source_qualification_20261210
- Machine-readable decision: docs\reports\EAQI_FIVE_DAY_SOURCE_QUALIFICATION_2026-12-10.json
