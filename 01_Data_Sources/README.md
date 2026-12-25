# EAQI Data Sources

EAQI separates provider identity, runtime adapters, research archives, and source eligibility. Registering a provider does not mean it is fetched on every run, has complete Egypt coverage, or is approved as an ML label.

## Platform geography

The platform reporting scope is all **27 Egyptian governorates**. This is not a claim that every source has a station, a native grid-cell centre, or complete data in every governorate. Coverage is qualified separately for each provider and product.

## The three implemented external API adapters

| Source | Data type | Runtime activation | Important limitation |
|---|---|---|---|
| OpenAQ API v3 | Station/sensor-reported measurements | Optional; requires a non-empty OPENAQ_API_KEY. If the key is empty, run_ingestion skips OpenAQ deliberately. | Sparse station points. The last qualified Egypt inventory is dated 10 Dec 2026 and had no stations approved as ground-truth labels. |
| Open-Meteo Air Quality API (domains=cams_global) | CAMS Global atmospheric model output | Requested by the ingestion client; not a ground observation. | us_aqi means U.S. AQI. A 7-day request parameter is not proof of a 7-day complete CAMS Global forecast. |
| Open-Meteo Weather Forecast API | Gridded/model weather forecast | Requested by the ingestion client; default Best Match model selection because no models parameter is sent. | Grid-point forecasts are not weather-station observations; provider run identity is not response-bound in the current adapter. |

The production DAG eaqi_databricks_data_pipeline is scheduled hourly at minute 25 (Africa/Cairo) and publishes to Azure Event Hubs. The local development DAG eaqi_local_ingestion is scheduled hourly at minute 00 and uses the local Kafka broker. Both call the same ingestion orchestrator. OpenAQ is conditional on its API key; registry membership alone does not guarantee a successful fetch.

## Model and research source families

- **CAMS Global Forecast:** a direct model/archive research route. It belongs to the same CAMS Global model family as Open-Meteo Air Quality and is not independent ensemble evidence.
- **CAMS EAC4:** retrospective reanalysis, kept separate from forecast model output and ground observations. It is not a point-in-time operational forecast.
- **NOAA GFS:** weather forecast research covariates; it cannot replace PM2.5/PM10 observation labels.
- **CAMS Global Analysis:** analysis/diagnostic product, not a forecast vintage.
- **CHMESR / EEAA:** official station-data intake is registered but actual station inventories and measurement deliveries are still pending in the project workspace.
- **NASA GEOS-CF / ECMWF AIFS-COMPO:** candidate sources, not implemented runtime clients.
- **CAPMAS:** governorate geography reference, not a pollution predictor or observation source.
- **EAQI cross-source diagnostics:** derived QA products, not independent source observations.

## Important evidence boundaries

- OpenAQ's last qualified Egypt inventory (10 Dec 2026) found 4 locations, 12 sensors, 4 PM2.5 sensors, 0 PM10 sensors, and 0 sensors approved for ground-truth use. These are historical snapshot counts, not a refreshed inventory for 25 Dec.
- The OpenAQ ingestion path uses /sensors/{sensor_id}/measurements, which preserves source measurement records and interval metadata. It does not mean every record is an hourly mean. A separate /hours endpoint is implemented for hourly aggregates.
- Open-Meteo Air Quality currently requests 15 hourly variables. The project preserves response hourly_units; U.S. AQI values must not be presented as an Egyptian regulatory AQI.
- Open-Meteo documents CAMS Global as a 0.4° (~45 km), 3-hourly native product with a 5-day forecast and a 12-hour update cycle. The API accepts a forecast-days request up to 7, but returned timestamps and per-variable completeness must be checked. An hourly response axis is not proof of native hourly model cadence.
- A live 25 December 2026 multi-coordinate check returned all 15 Air Quality variable names for 27/27 governorates, but only 104 common complete future hours across all 15 variables at every point. Open-Meteo Weather returned 163 fully populated future hours for all six configured variables at all 27 points. See the dated live probe JSON; these are observed API response results, not permanent service-level guarantees.
- Open-Meteo's Metadata API documentation explains that data are interpolated to a 1-hour resolution by default even when the underlying model is 3- or 6-hourly. Therefore a 3600-second metadata value and the 3-hourly native CAMS product description are not necessarily contradictory.
- The current Air Quality client fetches the latest CAMS metadata separately; it is marked latest_model_metadata_not_bound_to_individual_response. It must not be used to assert exact model run identity or response-specific native cadence.
- The Weather client uses Open-Meteo's default model selection and does not capture a response-bound model run ID/availability time.
- Open-Meteo attribution and CC BY 4.0 terms must be followed; the hosted free API is non-commercial. OpenAQ provider/owner/license metadata is retained per location; do not assume a single upstream license for every station.

## Canonical governance files

- Governed source catalog: Registry/catalog.json — version 1.1.0.
- Runtime source registry: Registry/registry.py — implemented adapters only.
- Catalog validator: Registry/catalog.py — checks variable lists against runtime settings and prevents unsafe source promotion.
- Source correction audit, 25 Dec 2026: docs/reports/EAQI_SOURCE_CATALOG_CORRECTION_2026-12-25.md.
