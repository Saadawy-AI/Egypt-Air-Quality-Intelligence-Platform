# EAQI ML Training Release Gate

All training CLIs fail closed until a named data/model owner approves an immutable dataset snapshot.

## Local preflight

```powershell
python scripts/check_ml_training_readiness.py --task operational_forecast --manifest data/staging/research/cams_eac4_reanalysis_supervised_v1/manifest.json
python scripts/check_ml_training_readiness.py --task research_reanalysis --manifest data/staging/research/cams_eac4_reanalysis_supervised_v1/manifest.json
```

These commands are read-only and never train.

## Release file

The required file is `07_Machine_Learning/Training/training_release_approval.json`. Start from `training_release_approval.template.json` only after the review owners have approved the exact source cohort, manifest SHA-256, immutable snapshot ID, feature-set version, ordered feature columns, task scope, and quality evidence. The template is intentionally `pending` and cannot unlock training.

An approval is invalidated automatically if the approved manifest bytes change. Operational-forecast tasks additionally require explicit per-row point-in-time availability verification and a qualified historical forecast-vintage archive. CAMS EAC4 reanalysis cannot satisfy this operational-forecast condition.

## Current baseline

- EAC4 PM2.5/PM10: 59,157 complete paired governorate-period rows across 2024–2025; 54 incomplete year-end night groups are excluded. It is a modeled reanalysis target cohort, not ground truth or an operational forecast.
- OpenAQ V2: 20,116 retained variants, 20,105 semantic event identities, three sensors at three locations; temporal gaps and a source/geography conflict remain. It is not national coverage.
- Forecast vintages: the reviewed staging sources do not prove an issue-time-bound archive for the seven-day product.
- The seven-day/21-slot product, forecast-lead validation, and target/feature point-in-time contract are not approved for training.
- Existing PM2.5 candidate artifacts declare 18 features while the current hourly feature contract declares 17; the weather/reanalysis candidate declares 36. The inference contract must continue rejecting incompatible artifacts.

No training, model registration, ML Gold publication, or inference scheduling is authorized by this gate. A code-level PASS is not a substitute for source-owner approval.

## Prepared EAC4 research candidate

A retrospective feature candidate now exists at `data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/manifest.json` (117,990 rows; 47 features; 27 governorates; 2024–2025; chronological 70/15/15 split). It uses only lagged EAC4 meteorological covariates plus calendar, period and governorate indicators. It is still research-only and not point-in-time eligible for operational forecasting.

Guarded runner: `python -m ml.training.train_eac4_reanalysis_research`. It must not be run successfully until a named owner approves task `eac4_reanalysis_research` against the exact immutable manifest/hash. It selects candidates on validation, evaluates the final refit on the locked test set against a governorate-period climatology baseline, and writes research-only artifacts under the data snapshot ID. No production alias, ML Gold publication, model registry update or inference schedule is performed.

The research runner uses the exact dataset-manifest path returned by the approval record. An approval for one snapshot cannot authorize a different local default. The release gate verifies the manifest hash and every manifest-declared output artifact hash before the runner reads the data.

## NOAA GFS to CAMS EAC4 research emulation

This is a separate owner-scoped research task. It is not covered by the existing EAC4 retrospective approval.

- Target: CAMS EAC4 modeled-reanalysis PM2.5 and PM10 period means, kept separate.
- Predictors: archived NOAA GFS 0.25-degree 2m temperature and 10m u/v wind.
- Forecast design: one 00 UTC GFS initialization on the day before each non-overlapping seven-local-day target window; 21 Cairo-time period anchors per issue cycle; maximum allowed lead 186 hours (within the GFS 3-hourly archive output range).
- Spatial aggregation: spherical equal-area polygon-cell weights from validated CAPMAS boundaries, covering 27 governorates.
- Forecast run, lead and valid time are retained per record. Historical provider publication/availability time is not established; point-in-time and operational eligibility therefore remain false.
- Training task: `noaa_gfs_eac4_emulation_research`.
- Pending template: `07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.template.json`.
- Owner-review draft: `07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.review.json` (created only after full cohort integrity validation; never a live approval).
- Separate live approval path expected by the runner: `07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.json`. This file must only be created after explicit owner approval of the exact manifest SHA and snapshot.
- Guarded runner: `python -m ml.training.train_noaa_gfs_eac4_emulation_research`.

The runner verifies the exact cohort manifest hash, snapshot ID, source cohorts, feature-set version, ordered features and all manifest-declared artifact hashes before reading training data. It trains research emulators for CAMS EAC4 model output only. Never describe these artifacts as ground-observed pollution forecasts, PIT-qualified forecasts, public-health alerts or production models.


## EAQI Five-Day research emulator (2026-12-10)

A separate research-only run now trains CatBoost estimators for PM2.5 and PM10 on the five-day, 26-governorate cohort:

- Training runner: `python -m ml.training.train_eaqi_five_day_research`
- Scoped approval: `07_Machine_Learning/Training/training_release_approval_eaqi_five_day_research.json`
- Separate approval manifest: `data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1/manifest.research_training_approved.json`
- Model directory: `07_Machine_Learning/Models/research/eaqi_five_day_emulation/<snapshot_id>/`
- Inference adapter: `python -m ml.inference.predict_eaqi_five_day_research`

The training approval covers local fitting/evaluation of a CAMS EAC4 research emulator only. It does not relax the operational gate. Original GFS publication availability is unverified, EAC4 targets are not station observations, and every row remains PIT- and operationally ineligible. Do not use these weights for operational forecasting or public-health claims.
