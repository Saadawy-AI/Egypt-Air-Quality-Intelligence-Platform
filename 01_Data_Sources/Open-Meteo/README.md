# Open-Meteo — Air Quality and Weather Model Outputs

Open-Meteo supplies two distinct model-output products in EAQI. Neither is a ground-monitor station feed.

## 1. Air Quality API — CAMS Global

- Endpoint: https://air-quality-api.open-meteo.com/v1/air-quality
- EAQI requests domains=cams_global, timezone=UTC, past_days=1, and forecast_days=7.
- The client requests 15 variables: seven pollutant/concentration fields (pm10, pm2_5, carbon_monoxide, nitrogen_dioxide, sulphur_dioxide, ozone, dust), uv_index, and seven U.S. AQI fields (us_aqi plus six pollutant sub-indices).
- us_aqi and us_aqi_* are **U.S. AQI** model-derived indices, not an Egyptian regulatory AQI. Concentration fields and AQI indices are different measures.
- Open-Meteo's published CAMS Global product characteristics are 0.4° (~45 km), 3-hourly native resolution, 5-day forecast length, and a 12-hour update cycle. The API request parameter accepts up to 7 days; this does not guarantee seven complete CAMS Global forecast days. Always measure the response time range and completeness per variable and governorate.
- The API response exposes hourly arrays. Hourly timestamps do not, by themselves, prove native hourly CAMS cadence.
- The client fetches the latest model metadata separately. It labels this metadata latest_model_metadata_not_bound_to_individual_response; the run, availability, and native-cadence fields are not exact per-response vintage proof.

## 2. Weather Forecast API

- Endpoint: https://api.open-meteo.com/v1/forecast
- EAQI requests hourly temperature_2m, relative_humidity_2m, wind_speed_10m, wind_direction_10m, surface_pressure, and precipitation.
- With no explicit models parameter, Open-Meteo's default Best Match model selection applies.
- The current adapter requests up to 7 forecast days, uses UTC, and preserves returned units and exact HTTP response metadata/raw payload.
- precipitation is the API's preceding-hour accumulation, not a point-in-time instantaneous rain rate.
- Forecasts requested at governorate coordinates are provider grid-cell outputs, not station observations or a guarantee of complete area coverage.

## Attribution and use

Use clear attribution to Open-Meteo and CAMS where applicable, follow CC BY 4.0 requirements, and do not use the hosted free API commercially unless the relevant commercial arrangement permits it.

See runtime settings, the Air Quality adapter, the Weather adapter, and the provider provenance contract.
