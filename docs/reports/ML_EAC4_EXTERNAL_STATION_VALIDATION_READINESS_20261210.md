# EAC4 Independent Station-Validation Readiness Audit

- Audit date: 2026-12-10
- Scope: read-only review of existing OpenAQ v2, spatial enrichment v2, and temporal cross-source v2 artifacts.
- Decision: **INDEPENDENT NATIONAL STATION VALIDATION BLOCKED — DO NOT CLAIM GROUND-TRUTH VALIDATION.**

## Evidence reviewed

### OpenAQ observations v2

- 163 source files discovered; 161 read; 2 read errors.
- 21,816 raw records read; 21,749 valid source records.
- 20,429 unique event identities; 20,440 retained observation variants.
- 11 conflicting event identities retained.
- 3 locations and 7 sensors in the full inventory.
- PM2.5 accounts for 20,116 records; the remaining records include PM1 and weather/particle-number channels.
- Source manifest explicitly records no training approval and no production-use approval.

### Spatial enrichment v2 full

- 20,440 input variants.
- 14,073 rows had validated governorate assignments.
- 2,199 new candidate assignments.
- 6,367 rows quarantined for spatial conflict or ambiguity; 6,367 remain unresolved.
- 13,749 PM2.5 rows are spatially qualified.
- 9,767 exploratory CAMS matches.
- Only one sensor is represented in the qualified exploratory CAMS matches.
- The artifact explicitly warns that point measurements and governorate-area-weighted CAMS period means have different spatial supports.

### Temporal cross-source v2

- 20,116 PM2.5 observation variants across 3 sensors and 3 locations.
- 13,749 spatially qualified PM2.5 variants; 9,767 CAMS period matches.
- The three sensor profiles are all labeled Cairo:
  - Sensor 17538372: 1,894 variants, 1,883 timestamps, 2026-09-07 to 2026-11-27; hourly coverage 97.363%.
  - Sensor 2003558: 6,367 variants/timestamps, 2022-06-20 to 2023-09-25; hourly coverage 57.438%, max gap 2,898 hours; its location has an unresolved coordinate-axis conflict and was spatially excluded.
  - Sensor 7041505: 11,855 variants/timestamps, 2023-09-25 to 2025-03-04; hourly coverage 93.901%, max gap 299 hours.
- Cross-source calibration remains exploratory only. Historical weather provider/model vintage and availability are also not proven.

## Why external validation was not run

1. No multi-governorate spatial coverage: all three PM2.5 sensor profiles are Cairo-labeled.
2. One location has a coordinate-axis conflict and is spatially excluded.
3. There are long temporal gaps, particularly for sensor 2003558.
4. Point-sensor measurements cannot be treated as equivalent to governorate-area-weighted EAC4 aggregates without an explicit spatial-support methodology.
5. PM10 station validation is not established by these PM2.5 sensor profiles.
6. No independent station-observation training or validation approval exists in these manifests.

Running national external-validation metrics on this cohort would produce a misleading result. The appropriate status is blocked, not failed model accuracy.

## Requirements to reopen the gate

- Acquire a larger set of identity-resolved PM2.5 and PM10 sensors with verified coordinates and units.
- Resolve coordinate conflicts using source metadata and independent geographic evidence; retain excluded records and lineage.
- Require adequate temporal continuity and minimum coverage per sensor and evaluation period.
- Keep station observations separate from EAC4 targets; compare only after documenting spatial aggregation/support and timestamp alignment.
- Predefine station-level and governorate-level holdouts to avoid leakage and pseudo-replication.
- Obtain explicit data-owner/training approval for the station cohort.
- Preserve a fully independent station evaluation set that is not used for feature selection, model tuning, or calibration.

## Governance boundary

No station observations were merged into the approved EAC4 research training cohort. No station-based performance metrics were generated. No model, dataset manifest, model registry, ML Gold, production inference, Databricks workspace, or cloud resource was modified.
