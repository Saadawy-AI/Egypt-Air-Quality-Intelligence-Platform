# OpenAQ — Station and Sensor Measurements

**Provider product:** OpenAQ API v3.

OpenAQ is the ground-observation route in EAQI. It exposes station/location metadata, sensors, and measurement records reported by individual monitoring providers. The source adapter uses the X-API-Key header and queries Egyptian locations with iso=EG.

## Measurement semantics

- The normal ingestion path fetches GET /v3/sensors/{sensor_id}/measurements.
- These are source-reported measurement records with their datetime, period.interval, parameter, value, unit, and sensor/location provenance. They are **not automatically hourly averages**.
- A separate client method calls GET /v3/sensors/{sensor_id}/hours for hourly aggregates. Do not describe the normal /measurements route as using this endpoint.
- Parameters and units are dynamic per sensor. The canonical variable is sensor.parameter.name; preserve parameter.units exactly and normalize only through a documented, parameter-specific conversion.
- Location metadata includes provider, owner, monitor/mobile flags, coordinates, and location-level license/attribution data. Preserve those fields and validity dates; do not assume that all stations share one license.

## Runtime activation

OpenAQ requires a non-empty OPENAQ_API_KEY. The API client is implemented, but run_ingestion deliberately skips this optional source if the key is empty and continues with Open-Meteo. With a key configured, the production Event Hubs DAG and local Kafka development DAG call the OpenAQ source as part of run_ingestion.

## Evidence and limitations

The last qualified Egypt inventory snapshot is dated **10 December 2026**: 4 locations, 12 sensors, 4 PM2.5 sensors, 0 PM10 sensors, and 0 sensors passing the complete sensor QA / calibration / coordinate / averaging-period / owner-approval gate. It is a historical snapshot, not a live count as of 25 December 2026. A fresh inventory could not be retrieved during the 25 December review because a non-empty API key was not available to the read-only check.

No OpenAQ station was approved as an ML training label or point-in-time predictor in that audit. Sparse station points must not be treated as national or governorate-area coverage. Provider coverage.percentCoverage values above 100 were observed in the frozen inventory; retain them as raw provider metadata only, not as percentages or QA acceptance criteria.

See OPENAQ_SENSOR_READINESS_LEDGER_V2_2026-12-10.md, the Source Adapter client, and the governed source catalog.
