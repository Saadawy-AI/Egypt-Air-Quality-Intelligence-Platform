# EAQI PM2.5 Research Feature Snapshot v1 — 2026-12-09

## Result

Built a reproducible, immutable **research-only** Parquet feature snapshot from the isolated historical OpenAQ hourly research input. This is not a Gold publication and is not approved for production training or inference.

## Timestamp / target alignment decision

The raw OpenAQ records use `timestamp` as the beginning of the one-hour observation interval; sampled `datetime_to` values are one hour later. The existing DWH prototype derives `event_hour_utc` by truncating the parsed source event timestamp to the UTC hour. Therefore, for this dataset, `target_hour_utc` is aligned to the source timestamp/hour (interval start), not `datetime_to`. The prediction origin is exactly one hour earlier. Do not shift the label to `datetime_to`.

The DWH prototype maps OpenAQ `pm25` with source unit `µg/m³` to canonical metric `PM25` and canonical unit `µg/m³`. Raw-source profiling found this unit and one-hour interval on all 18,220 Cairo PM2.5 records.

## Snapshot

- Snapshot ID: `pm25_cairo_hourly_v1_20261209`
- Local path: `data/staging/research/pm25_ml_feature_snapshot_v1_20261209/`
- Feature file: `features.parquet`
- Manifest: `manifest.json`
- Source rows: 18,217
- Feature rows: 14,912
- Features: 17
- Scope: Cairo only
- Null model-feature/target cells: 0
- Duplicate governorate-target rows: 0
- Parquet size: 958,298 bytes
- Parquet SHA-256: `f12eec8b9c2357bc2924e4a715894e23ed9576c7b003b14417ce13da843375da`

## Chronological partitions

| Split | Rows | Start UTC | End UTC |
|---|---:|---|---|
| Train | 10,438 | 2022-06-29 01:00 | 2024-07-08 10:00 |
| Validation | 2,237 | 2024-07-08 11:00 | 2024-11-24 09:00 |
| Test | 2,237 | 2024-11-24 10:00 | 2025-03-04 11:00 |

The split uses unique target timestamps and is chronological; no random split, interpolation, or forward-filled labels were used. Feature lags and rolling statistics use observations strictly before the target hour.

## Remaining gates

1. Rebuild the same dataset from a current, validated Gold ML input with full source snapshot IDs and lineage.
2. Expand geographic coverage and evaluate per-governorate eligibility before making Egypt-wide claims.
3. Add repeatable automated contract tests and dataset-quality checks to the ML pipeline.
4. Only then train candidates and compare against persistence baseline; keep this research snapshot separate from production artifacts.

## Safety

No production Gold/Silver/Bronze paths, Databricks Jobs, checkpoints, PostgreSQL schemas, existing model artifacts, or deployments were changed.
