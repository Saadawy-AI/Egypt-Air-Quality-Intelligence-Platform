# OpenAQ Egypt Station Availability Refresh — 2026-12-10

## Result

Read-only OpenAQ API v3 inventory refreshed on 2026-12-10. The request returned 4 locations, 12 sensors, and 0 API errors. No measurements were downloaded and no Bronze/Silver/Gold tables were modified.

## Sensor inventory

- PM2.5: 4 sensor records; three have observed history and one newly listed sensor has no first/last timestamp or latest value yet.
- PM1: 2 sensors.
- Relative humidity: 2 sensors.
- Temperature: 2 sensors.
- PM0.3 particle count: 2 sensors.
- PM10: no sensor records.

The active PM2.5 record at Walkthru Earth Main (sensor 17538372) spans 2026-09-07 17:00 UTC through 2026-12-10 09:00 UTC. Historical Cairo PM2.5 sensors ended in 2023 and 2025. The second Walkthru Earth location has PM2.5 sensor metadata but no observations yet.

## Validation decision

Independent national station validation remains BLOCKED. The available PM2.5 inventory is concentrated in the Cairo area, there is no PM10 sensor, and the new second location has not yet produced observations. A small number of urban sensors cannot validate a 27-governorate area-weighted CAMS product. No station-validation metrics were generated and no OpenAQ records were merged into model training.

## Artifacts

- `data/staging/research/openaq_availability_inventory_20261210/manifest.json`
- `locations.jsonl`, `sensors.jsonl`, `errors.jsonl`

All inventory files are checksummed in the manifest.
