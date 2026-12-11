# NOAA GFS → CAMS EAC4 Research Cohort — Snapshot Freeze

**Freeze status:** FROZEN_PENDING_EXPLICIT_TRAINING_APPROVAL
**Date:** 10 December 2026

## Integrity result

The cohort passed the strict integrity validator with **zero blockers and zero warnings**.

| Check | Frozen result |
|---|---:|
| Target rows | **117,936** |
| PM2.5 rows | 58,968 |
| PM10 rows | 58,968 |
| Governorates | **27** |
| Governorate-period slots | **2,184** |
| Forecast issue cycles | 104 |
| NCSS subsets | 4,368 |
| Unique NCSS response SHA-256 values | 4,368 |
| Feature rows | 58,968 |
| Model features | 38 |
| Duplicate target rows | 0 |
| Missing feature/target combinations | 0 |
| Non-finite feature values | 0 |

The 2,184 periods cover every date from 1 January 2024 through 28 December 2025, with morning, midday and evening/night periods for each date. Each period contains all 27 governorates. Each weekly issue cycle contains 21 period anchors and 567 governorate-period feature rows.

The 104 issue cycles use 00Z for 103 weeks and 18Z for the week beginning 16 September 2024. That replacement was selected after the original 00Z archive cycle returned two missing forecast-lead files; the complete 18Z replacement has both temperature and wind subsets for all 21 slots.

## CAMS EAC4 boundary correction

The previous target-label build omitted the final two 3-hourly samples for the 31 December 2024 evening/night period because the period crosses the calendar-year boundary. The correction was derived from four exact native timestamps across the 2024 and 2025 source files:

- 2024-12-31 18:00 UTC
- 2024-12-31 21:00 UTC
- 2025-01-01 00:00 UTC
- 2025-01-01 03:00 UTC

All four values were present for all 27 governorates for both pollutants. Native spatial coverage exceeded 99.5%, and PM10 remained greater than or equal to PM2.5 for all governorates. The 27 paired period rows (54 pollutant values) were reconstructed using the arithmetic mean of those four native samples. No imputation or interpolation was used. The earlier v1 target dataset and its source annual files were left unchanged; the corrected labels are versioned as supervised v2.

The resulting target labels are still **CAMS EAC4 modeled reanalysis values**, not independent ground-station observations.

## Snapshot identifiers

**Data Snapshot ID**

`76e967534c9224ec1f3f71100f165bf480e601ef0b87e501c55a6ce56030681e`

**Cohort manifest SHA-256**

`87964b1228b06abd5fad1526f7edd51f6869dae15809ac003f8c0b071051d97d`

**Training cohort Parquet SHA-256**

`ad42a4d0e46e79c4827598889c1b0fbee277fe7070000109adee045fb1ef0bab`

**EAC4 target-label candidate SHA-256**

`603b1adfd6cf2ca93b462b1d417cce5cb1129fce78dfce3a49801f21f5738436`

**Integrity audit JSON SHA-256**

`e52f8a0467521a9db3c07dcb4d109ffd4766a8471838ce2af746aba8be206d19`

**Snapshot freeze manifest SHA-256**

`d04595dee9ca91e2cb356be4c078fba9be18814a1ba40819f36271ad145dc02f`

The freeze manifest and its SHA sidecar are:

- `data/staging/research/noaa_gfs_eac4_emulation_v1/snapshot_freeze.json`
- `data/staging/research/noaa_gfs_eac4_emulation_v1/snapshot_freeze.sha256`

## Chronological split

| Split | Rows | Weekly issue cycles |
|---|---:|---:|
| Train | 81,648 | 72 |
| Validation | 18,144 | 16 |
| Test | 18,144 | 16 |

## Release boundary

The snapshot is frozen for owner review, **not approved for training yet**. A separate explicit approval is still required for the exact snapshot and task `noaa_gfs_eac4_emulation_research`.

Historical GFS initialization and lead are verified. Original provider availability time is not verified, so point-in-time eligibility remains false and operational forecast eligibility remains false. No ground-station validation, production deployment, registry publication, ML Gold publication or inference schedule is implied.

The broader CAMS source candidate retains an incomplete 31 December 2025 evening/night boundary; that date is outside this cohort's frozen target window, which ends on 28 December 2025.
