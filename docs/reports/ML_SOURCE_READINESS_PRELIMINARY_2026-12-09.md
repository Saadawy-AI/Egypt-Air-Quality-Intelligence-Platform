# ML Source Readiness — Preliminary Silver Profile

**Date:** 2026-12-09  
**Status:** Preliminary source audit completed; extended read-only profile is not yet complete.  
**Scope:** Silver only. No ML Gold writes, model training, registration, or inference.

## Executive decision

The current Silver layer is **not yet sufficient to train and validate the approved seven-day governorate AQI forecasting model**. The Open-Meteo air-quality and weather datasets currently inspected provide broad spatial coverage across all 27 governorates, but only a very short recent event-time window in this Silver snapshot. OpenAQ has a much longer historical span but only 22 rows in the inspected snapshot and only one governorate (Cairo), so it cannot currently provide governorate-wide target labels.

This is a readiness finding, not a final rejection of the sources. We need to establish a reliable historical training dataset and point-in-time forecast vintages before training.

## 1. Silver inventory observed

| Silver dataset | Rows | Event-time range (UTC) | Governorate coverage | Initial interpretation |
|---|---:|---|---:|---|
| `air_quality` | 3,722 | 2026-12-08 00:00 to 2026-12-09 23:00 | 27 | Open-Meteo model output; includes US AQI and pollutant fields |
| `weather` | 3,048 | 2026-12-08 00:00 to 2026-12-09 23:00 | 27 | Open-Meteo weather covariates |
| `openaq_measurements` | 22 | 2023-09-25 15:00 to 2026-12-08 23:00 | 1 (Cairo) | Sparse ground-observation measurements; not a 27-governorate target source |

The AQI and weather rows contain a complete set of 27 governorate labels in this snapshot. That confirms spatial presence, but does not establish enough historical depth or valid hourly continuity.

## 2. AQI fields observed

The `air_quality` dataset contains 3,722 records and numeric values for the following fields across 27 governorates:

- `us_aqi`: 34–627
- `pm2_5`: 3.5–196.5
- `pm10`: 5.1–1322.5
- `ozone`
- `nitrogen_dioxide`
- `sulphur_dioxide`
- `carbon_monoxide`
- `dust`
- AQI pollutant sub-indices, including `us_aqi_pm2_5` and `us_aqi_pm10`

All metric fields reported by the audit were numeric for the 3,722 AQI records. This is encouraging for schema/value availability, but not sufficient to prove that the values are historical observations suitable as labels.

## 3. Weather fields observed

The `weather` dataset contains 3,048 records across all 27 governorates. Numeric fields include:

- `temperature_2m`
- `relative_humidity_2m`
- `wind_speed_10m`
- `wind_direction_10m`
- `surface_pressure`
- `precipitation`

The fields are potentially useful predictors. However, the model may only use weather values that would have been available at the forecast issue time. Realized future weather must not be used in historical backtests.

## 4. OpenAQ limitations

The current Silver OpenAQ snapshot contains 22 records, all mapped to Cairo. It includes pollutant, unit, sensor, station/location and measurement metadata. Its historical timestamp range is longer, but the row count and spatial coverage are far too limited to construct reliable 27-governorate, three-period AQI labels.

OpenAQ should therefore be treated as a separately identified observational validation/cohort source for now, not blended into the Open-Meteo model-output target series.

## 5. Critical gaps and decisions

### Blocker A — Historical AQI depth
The inspected `air_quality` snapshot covers only about two days of event time. Seven-day forecasting requires a materially longer history across seasons and multiple rolling-origin folds. The present snapshot is suitable for schema and ingestion checks, not model training.

### Blocker B — Forecast-vintage reconstruction
Silver carries retrieval and provider metadata fields such as `retrieval_mode`, provider model, model initialization/availability time, data end time, interpolation semantics and requested forecast horizon. These fields must be profiled and validated. We need to prove that archived forecast values can be reconstructed as they were known at each historical issue time. Without that, future forecast covariates could leak into training.

### Blocker C — AQI target semantics
The AQI values are model outputs from Open-Meteo, not regulatory station AQI observations. The first model can be framed as forecasting the provider's US AQI estimate, provided that this is clearly disclosed and that the historical vintage/target semantics are consistent. It must not be described as predicting official measured AQI.

### Blocker D — OpenAQ spatial sparsity
OpenAQ currently cannot provide labels across the 27-governorate domain. Keep its provenance separate and do not infer governorate membership for unlabeled records.

### Blocker E — Hourly continuity and period coverage
We still need a per-governorate, per-Cairo-local-hour profile, then compute valid-hour coverage for each 8-hour period. The proposed minimum of 6/8 valid hourly slots remains provisional until the profile is complete.

## 6. What can be used now

| Source | Current role |
|---|---|
| Open-Meteo AQI | Candidate primary target source and provider benchmark, subject to historical-vintage qualification |
| Open-Meteo weather | Candidate future covariates, subject to vintage/availability qualification |
| OpenAQ | Sparse observational cross-check for Cairo only; keep separate |
| CAMS monthly Gold | Long-term monthly PM2.5 analytics only; not a substitute for hourly AQI labels |

## 7. Next technical work

1. Finish detailed profiling of retrieval modes, provider model vintages, event-time continuity, duplicates and 8-hour coverage.
2. Inspect ingestion/backfill configuration and determine why the current Silver AQI/weather history is shallow despite forecast metadata.
3. Design a controlled historical backfill strategy that preserves retrieval issue time and provider vintage; do not overwrite or mislabel realized historical data as archived forecasts.
4. Re-profile after backfill and define a minimum training-history gate by horizon, governorate and period.
5. Only then build the prepared target dataset and proceed through the nine approved notebooks.

## 8. Release gate

**Current status: BLOCKED — source history and forecast-vintage evidence are insufficient.**

No model training, ML Gold publication, model registration, production prediction, or scheduled retraining is authorized by this profile. The approved business target remains unchanged; only the data-readiness gate is open for investigation.
## 2A. Extended profile findings — duplicate grain and forecast vintages

The read-only PySpark profile completed its notebook computation and returned these additional findings:

- `air_quality`: 3,722 physical rows but only 1,296 distinct `record_id` values; 2,426 excess rows beyond distinct IDs.
- All 1,296 governorate × event-time groups have more than one row. This is not safe to treat as a simple one-row-per-hour fact.
- The AQI rows are all `retrieval_mode=forecast`, `source_type=model_output`, source `open_meteo_air_quality`.
- Provider metadata identifies the model as `cams_global` and shows two distinct CAMS forecast initializations:
  - 2026-12-08 00:00 UTC, available 2026-12-08 09:58:37 UTC.
  - 2026-12-08 12:00 UTC, available 2026-12-08 21:47:04 UTC.
- Both AQI vintages carry `requested_forecast_days=2`. The provider metadata reports a data-end time several days beyond the event-time maximum in the rows actually stored, so this discrepancy needs investigation before changing ingestion.
- `weather`: 3,048 physical rows but 1,296 distinct `record_id` values; 1,752 excess rows. The four profiled weather covariates (temperature, humidity, wind speed, precipitation) have zero nulls in the current snapshot. All rows are marked forecast/model_output.
- OpenAQ has 22 distinct records, all `retrieval_mode=latest` and `source_type=ground_observation`, mapped only to Cairo. Parameters include PM2.5, PM1, temperature, relative humidity and an additional provider parameter code.

**Interpretation:** repeated governorate-hour records may represent repeated ingestion and/or different forecast vintages. We must not drop duplicates on `governorate + event_time` until we determine whether the provider initialization/issue-time fields differ. The canonical key for forecast rows must preserve the forecast vintage (at minimum provider model initialization, availability/issue time, valid time, geography and variable). Exact duplicates within the same vintage can then be removed deterministically.

The present AQI data has only two distinct forecast vintages and a two-day request setting. It does not prove seven-day historical forecast coverage or provide enough historical target labels for supervised training.
# ML Source Readiness — Forecast Horizon and Provenance Investigation

**Date:** 2026-12-09  
**Scope:** Read-only source-contract review plus a controlled ingestion request-window configuration change.  
**Training / ML Gold publication:** Still blocked.

## 1. Important code-level finding

The production Open-Meteo clients explicitly requested only two forecast days in both Air Quality and Weather. This was a direct code configuration issue, not a Silver transformation issue.

Implemented change:
- Added `OPEN_METEO_FORECAST_DAYS` to `ingestion/config/settings.py`, defaulting to 7 and validated to the supported Air Quality API range 1–7.
- Updated both Open-Meteo Air Quality and Weather clients to use this shared setting.
- Added unit assertions that both clients request seven days.
- Focused tests: `testing/unit/ingestion/test_open_meteo_clients.py` → **11 passed**.

This changes the request window for future ingestion runs. It does not backfill historical data, prove that the provider supplies seven full days, or alter already-ingested Silver records.

## 2. API capability versus actual CAMS forecast horizon

The Open-Meteo Air Quality API accepts `forecast_days` from 0 to 7. The Weather Forecast API supports up to 16 days. However, the provider's Air Quality documentation identifies CAMS Global forecasts as having a **five-day forecast length** and a native temporal resolution of **three hours**. Therefore:

- A request parameter of 7 is syntactically supported.
- It must not be interpreted as proof that seven complete days of CAMS Global AQI values are available.
- The last two days may be absent/null or otherwise not supplied as usable CAMS Global forecast values; actual returned coverage must be measured.
- The Air Quality endpoint exposes hourly-shaped output, but CAMS Global native data are three-hourly. We must not treat interpolated hourly values as 24 independent native observations per day.

The seven-day business requirement remains approved. The implementation must distinguish:
1. Provider CAMS Global forecast horizon (up to five days per documented source specification).
2. Our ML forecast horizon (seven days), which may need to extend beyond the provider baseline using independently validated ML predictions.

## 3. Critical metadata provenance issue

The current Air Quality client fetches the provider's static CAMS Global metadata once per client and attaches that same metadata object to each governorate response. Its own field explicitly states:

`metadata_binding_status = latest_model_metadata_not_bound_to_individual_response`

This metadata reports the latest provider run at observation time; it does **not** prove which model initialization generated each individual hourly API response. Consequently, two initialization timestamps observed in Silver must not be treated as authoritative per-record forecast-vintage identifiers without additional evidence.

The existing source envelope does preserve extraction run, retrieval timestamp, request parameters and response hash. This is valuable provenance, but it is not equivalent to a provider run ID.

Required next design:
- Preserve `extraction_run_ref`, `retrieved_at_utc`, `source_batch_ref`, request parameters and response hash.
- Store provider metadata as a separately observed metadata snapshot, not falsely as a response-bound run ID.
- Mark provider initialization binding as unknown unless the API response or a documented endpoint proves the relationship.
- For a valid-time/issue-time training table, use only verified issue-time semantics. Never backfill an assumed run ID into historical records.

## 4. Historical target-source strategy

The current Open-Meteo Silver snapshot is recent forecast output, not a multi-season observed AQI history. CAMS monthly Gold is monthly PM2.5 and cannot be expanded into hourly AQI labels.

Candidate routes must be investigated separately:
- CAMS Global forecast history / archived model runs, if accessible with documented issue-time semantics and adequate coverage.
- A documented historical air-quality reanalysis source for target labels, if it has suitable temporal resolution and geographic coverage. Reanalysis labels must be named as modeled/reanalysis targets, not ground observations.
- OpenAQ as a separate ground-observation validation source where station coverage exists; currently only 22 records and Cairo mapping in the inspected Silver snapshot, so not adequate as a 27-governorate target.
- Keep weather historical forecast vintages separate from realized/reanalysis weather. Only weather forecasts available at each historical issue time may be used for operational backtesting.

## 5. Three-period aggregation implications

Cairo local periods remain 00:00–08:00, 08:00–16:00 and 16:00–24:00, derived from UTC instants using the IANA `Africa/Cairo` timezone.

But period aggregates must document the source sampling:
- If the provider's native CAMS Global interval is three hours, a period will contain only about 2–3 native values, not eight independent hourly observations.
- Any hourly interpolated values must be flagged as interpolated/model-derived and not counted as independent native samples.
- Define coverage thresholds in terms of expected native timestamps, separately from API-shaped hourly rows.
- For AQI period risk, preserve both period maximum and mean. The user-facing warning can use the maximum only if the period coverage gate passes.

## 6. Updated release decision

**Status: BLOCKED — historical label depth, exact forecast-vintage binding, and full seven-day provider coverage are not proven.**

The shared ingestion forecast request is now configured for seven days and its unit tests pass. This is a configuration improvement, not proof of seven-day AQI availability.

No ML training, model registration, ML Gold publication, or production ML inference is authorized yet. Next action is a controlled live response coverage audit for all 27 governorates, measuring non-null AQI/PM2.5 values by Cairo-local date and three-hour native slots, followed by historical endpoint/run archive feasibility research.


## 7. Live seven-day API coverage audit — all 27 governorates

A controlled read-only live request was executed for all 27 configured governorate coordinates in one multi-location request per source, using `forecast_days=7`, UTC event times, and CAMS Global for Air Quality. Audit retrieval time: `2026-12-09T00:11:24Z`.

### Air Quality (US AQI and PM2.5)

All 27 governorates returned the same non-null coverage pattern:

| Cairo-local date | US AQI valid hourly slots per governorate | PM2.5 valid hourly slots per governorate |
|---|---:|---:|
| 2026-12-09 | 22/22 | 22/22 |
| 2026-12-10 | 24/24 | 24/24 |
| 2026-12-11 | 24/24 | 24/24 |
| 2026-12-12 | 24/24 | 24/24 |
| 2026-12-13 | 16/24 | 15/24 |
| 2026-12-14 | 0/24 | 0/24 |
| 2026-12-15 | 0/24 | 0/24 |

The API response contained 168 hourly timestamp slots, but the last two requested forecast dates had no AQI/PM2.5 values. The fifth Cairo-local date was only partially populated. This confirms that setting the request parameter to 7 does **not** provide seven complete days of usable AQI/PM2.5 forecasts for this CAMS Global response.

### Weather

All 27 governorates returned complete values for the profiled weather variables on:
- 2026-12-09: 22 hourly slots (the remaining local-day hours were before the current UTC request start).
- 2026-12-10 through 2026-12-15: 24 slots per day.
- 2026-12-16: 2 slots in the returned response window.

Weather therefore covers a longer horizon than CAMS AQI in this request, but it is only a covariate source; weather availability cannot replace missing AQI target labels.

### Decision

- The 7-day AQI business target remains unchanged.
- CAMS Global direct forecast is currently a shorter-horizon benchmark, not a complete 7-day solution.
- Do not publish direct provider values as a full seven-day forecast when values are null.
- Days beyond the available CAMS AQI horizon must be supplied by a separately validated ML model using qualified historical target labels and future-known covariates, or shown as unavailable.
- The audit's 168 hourly API slots are not evidence of 168 valid AQI values; always validate non-null values per variable, governorate, local date and period.

Audit artifacts:
- `scripts/audit_live_open_meteo_seven_day_coverage.py`
- `data/staging/ml_live_forecast_coverage_audit_20261209.json`

The audit was read-only and did not write to Bronze, Silver or Gold.
