# Source Adapters

Provider-specific HTTP/API clients preserve request and response lineage. Source governance and eligibility live separately in 01_Data_Sources/Registry/.

## Implemented adapters

| Adapter | Data semantics | Activation |
|---|---|---|
| OpenAQ | Dynamic per-sensor station measurement records; original /measurements values are not inherently hourly means. | Requires a non-empty OPENAQ_API_KEY; optional source is skipped when not configured. |
| Open-Meteo Air Quality | CAMS Global model output, including pollutant concentration estimates and U.S. AQI indices. | Called by ingestion orchestrator; not ground-observation data. |
| Open-Meteo Weather | Hourly provider-selected gridded weather forecast. | Called by ingestion orchestrator; default Best Match because no explicit model is requested. |

The current Weather adapter does not bind a model/run ID to each response. The Air Quality adapter captures latest CAMS model metadata separately but marks it latest_model_metadata_not_bound_to_individual_response. These fields must not be used as exact response-vintage proof.

See the source catalog and docs/reports/EAQI_SOURCE_CATALOG_CORRECTION_2026-12-25.md.
