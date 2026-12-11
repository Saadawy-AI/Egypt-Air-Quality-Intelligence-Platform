# Silver DWH Pre-Schema Package

This folder is the preparation and validation package to review **before changing or freezing the DWH SQL schema**.

## Read first

1. [Pre-schema readiness report](../DWH_PRE_SCHEMA_READINESS_2026-12-06.md) — architecture, Azure, runtime checks, blockers and handoff state.
2. [Source data profile](DWH_SOURCE_PROFILE_2026-12-06.md) — current Parquet inventory, source semantics, OpenAQ API verification, Open-Meteo live API checks and schema-variant findings.

## Draft contracts

- `contracts/silver_dwh_contracts_v0.2.yaml` — sources, dimensions, candidate facts, grains and quality gates.
- `contracts/source_metric_mapping_v0.1.yaml` — source metric aliases, units, conversions, quarantined metrics and live API evidence.
- `contracts/governorate_crosswalk_v0.1.yaml` — stable internal governorate IDs, ingestion aliases and versioned external-code policy.
- `contracts/silver_dwh_batch_manifest_v0.1.schema.json` — manifest contract for idempotent, checksum-verified, manifest-last publication.

## Source reference snapshots

- `reference/openaq_location_sensor_snapshot_2026-12-06.json` — sanitized OpenAQ location, provider, owner, monitor, sensor, unit and license metadata. No API credentials are included.
- `../../../data/reference/geography/capmas_governorates_2017.geojson` — 27-feature CAPMAS-provided Admin Level 1 boundary snapshot (2017 vintage); metadata and SHA-256 are in `reference/capmas_governorates_2017_metadata.json`.

## Validation

Run from the repository root with the `project` Conda environment:

```cmd
conda run -n project python scripts\verify_dwh_pre_schema_contracts.py
conda run -n project python scripts\verify_dwh_geography.py
conda run -n project python scripts\verify_dwh_source_schema_compatibility.py
```

The first validator checks YAML/JSON contracts, active source coverage, metric mappings and CAPMAS code-set alignment. The geography verifier checks all 27 boundary codes and performs offline point-in-polygon tests for the three current OpenAQ locations. The contract validator intentionally reports `SCHEMA_FREEZE_GO=NO` while the 2017 boundary vintage/licensing, source-label conflict policy, model provenance, source schema-normalization and source registry blockers remain open.

## Guardrails

- Active phase: Gold is Analytics only, monthly grain only, for the 12-complete-month governorate PM2.5 ranking. ML publication is parked. See `GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md` and `../GOLD_DOMAIN_CONTRACT_2026-12-08.md`.
- OLTP and OLAP remain separate databases and security boundaries.
- Do not load Open-Meteo model output into ground-observation facts.
- Historical synthetic records from retired sources are excluded from all future observation-fact loads.
- Preserve source metric names, values, units, timestamps, provider/license provenance and source batch lineage.
- Publish only manifest-committed batches.
- Do not apply DWH DDL to the legacy `airquality` database or OLTP.
- No SQL schema, source ingestion code, existing data, or database was modified to create this package.
