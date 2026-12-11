# EAQI — ML Training Preparation and Release Gate
**Date:** 2026-12-10
**Project:** `D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform`
**Decision:** Training is prepared structurally but remains blocked by explicit data-approval and point-in-time requirements.

## 1. What is now prepared

### EAC4 target cohort validation
The annual 2024–2025 CAMS EAC4 PM2.5/PM10 target candidate passed the local data-integrity checks:
- 59,211 paired governorate-period rows across 27 governorates.
- 59,157 complete paired periods and 54 incomplete year-end evening/night periods.
- 118,314 eligible pollutant target rows: 59,157 PM2.5 and 59,157 PM10.
- Both pollutants remain separate targets; no cross-pollutant order violations were found.
- Source CSV checksums, row counts, logical grain uniqueness, completeness, finite values and preserved target semantics passed.

This is a modeled reanalysis target cohort. It is not ground-monitor truth and is not an operational forecast dataset.

### Retrospective research feature candidate
Built a separate feature candidate in Research/Staging:
`data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/`

Results:
- 117,990 rows after prior-period lag and feature completeness checks.
- 58,995 PM2.5 targets and 58,995 PM10 targets.
- 27 governorates, 2024–2025.
- 47 features: 15 prior-period meteorological features (t2m, d2m, u10, v10, msl at lags 1, 2 and 3), 2 day-of-year cyclic features, 3 period indicators and 27 governorate one-hot indicators.
- The current period's meteorological values are not included as predictors.
- 324 candidate target rows were excluded because the required prior-period lag history/feature completeness was unavailable.
- Chronological partition: 82,566 train, 17,712 validation, 17,712 test. Splits are by unique governorate-period timestamp, not random row assignment.
- All selected feature values are finite.
- Snapshot ID: `8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a`.

Artifacts:
- `research_feature_candidates.parquet`: 117,990 rows, SHA-256 `6d948a73f8dc779a08b92de51e4ea2e7b67d15cdcdd7c10994a08d828b978564`.
- `research_feature_candidates.csv`: 117,990 rows, SHA-256 `8070732f95929a7e898bbdd3136e27d939b4b76a45e39afe059e4f73bc42f5f7`.
- `manifest.json`: contains input/output hashes, cohort semantics, feature schema, chronological split counts and release limitations.

**Critical interpretation:** the meteorological features are lagged by valid time, but they come from retrospective EAC4 reanalysis. Their historical availability at a simulated forecast issue time is not proven. Therefore `point_in_time_features_verified=false`, `forecast_vintage_status=not_qualified`, and `operational_forecast_eligible=false`. This feature matrix is a research artifact, not approved operational predictors.

## 2. Fail-closed training authorization

Created:
- `ml/training/training_gate.py`
- `ml/training/training_release_approval.template.json`
- `scripts/check_ml_training_readiness.py`
- `ml/training/README.md`
- `ml/training/train_eac4_reanalysis_research.py` — owner-gated research runner; chooses HistGradientBoosting vs ExtraTrees on validation, refits on train+validation, evaluates locked test against a governorate-period climatology baseline; writes research artifacts only after approval.
- `testing/unit/ml/test_training_gate.py`

Added authorization guards before loading data/model-fitting/writing artifacts in:
- `ml/training/train_pm25.py`
- `ml/training/experiment_pm25.py`
- `ml/training/experiment_pm25_weather.py`
- `ml/training/evaluate_pm25_horizons.py`

A run requires `ml/training/training_release_approval.json`, a named owner, timestamped decision reference, scoped task, exact immutable dataset manifest SHA-256, snapshot ID, source cohorts, feature-set version and ordered feature columns. Editing the dataset manifest invalidates the recorded approval hash.

The current approval file is intentionally absent; only the pending template exists. A direct test of `python -m ml.training.train_pm25` stopped before fitting or writing a model and returned the missing-approval blocker.

Preflight results:
- Operational forecast: **BLOCKED** — research reanalysis cannot be used as a forecast vintage; PIT and availability-at-origin are unproven; human approval is missing.
- Research reanalysis: **BLOCKED** — exact source/dataset approval is missing and the manifest explicitly remains research-only.

No model was trained, evaluated, registered, deployed or scheduled during this pass.

## 3. Remaining blockers before any research model training

1. A named source/data owner must approve the specific EAC4 reanalysis research track, its modeled-target semantics, its intended use and the exact manifest/hash. This approval is distinct from production approval.
2. Confirm the accepted research feature schema and immutable snapshot ID with the reviewer. Any feature/schema change requires a new snapshot and a new review.
3. Keep PM2.5 and PM10 as separate targets and evaluate each separately.
4. Keep retrospective reanalysis features clearly labeled; do not claim operational point-in-time validity.

If a separately scoped EAC4 retrospective research model is approved, it still must be reported as predicting the EAC4 modeled reanalysis product, not ground-observed pollution and not a future operational forecast.

## 4. Remaining blockers before operational forecast training

1. Obtain a historical forecast-vintage archive with immutable run IDs, provider model/version, initialization time, lead, valid time, retrieval/availability time and response snapshot hash bound to each individual response.
2. Prove `availability_time_utc <= forecast_origin_utc` row by row using strict as-of joins.
3. The reviewed CAMS Global archive has a documented maximum horizon of five days; the product requests seven. Days 6–7 require another qualified source or must be explicitly unavailable.
4. OpenAQ PM2.5 currently has three independent sensors across three locations, including conflicting event identities and temporal gaps. This is useful for local observation validation where supported, not national truth.
5. Validate model outputs against held-out observations by pollutant, governorate, period and lead; no calibration/reliability percentage before validation.
6. Confirm the applicable Egyptian or US EPA public-facing AQI/severity standard and averaging windows before presenting AQI or health-risk labels.

## 5. DWH Gate 0 and MLOps blockers

DWH pre-schema technical artifacts pass, but `SCHEMA_FREEZE_GO=NO`. Owner approvals and production evidence still required:
- CAPMAS boundary vintage/licensing decision.
- OpenAQ source-label conflict policy and metadata-history ownership/retention.
- Production Kafka/Bronze/Silver offset/checkpoint migration and cutover reconciliation.
- Provider model/run provenance, forecast cadence limitations and source/consumer contract approval.
- Batch identity contract sign-off and explicit DWH schema freeze approval.

MLOps release work still required after dataset approval:
- Immutable dataset and feature snapshot registration.
- Training-only imputer/scaler/encoder fitting.
- Rolling-origin backtests with persistence/seasonal baselines.
- Metrics by pollutant, geography, period and forecast lead; separate evaluation for days 6–7.
- Artifact schema/feature-order compatibility, model review, registry approval, deployment canary and post-deployment monitoring.
- Forecast-run history, data-as-of provenance and verification against subsequently available observations.

Existing historical PM2.5 experiment artifacts have 18 declared features, while the current OpenAQ hourly feature contract declares 17. The weather/reanalysis artifact declares 36. None is approved for production use; the inference contract should continue rejecting incompatible artifacts.

## 6. Validation results

- EAC4 target-cohort SHA-256 and structural/data-quality validation: **PASS**.
- Research feature candidate builder: **PASS**, 117,990 rows, 47 features.
- Feature-builder lag-order unit test: **1 passed**.
- Training-gate unit tests: **6 passed**.
- Full ML unit suite: **54 passed, 1 non-blocking Joblib physical-core detection warning**.
- Ruff on new/changed Python files: **PASS**.
- Python compile checks: **PASS**.
- YAML contract parsing: **PASS**.
- Operational and research preflights: **BLOCKED as intended**.
- Existing model artifacts and production checkpoints were not rewritten.

## 7. Change boundary

- No model training or experiment fitting.
- No model registry, ML Gold publication, production inference or schedule activation.
- No Kafka offsets or Spark checkpoints reset.
- No Azure resource or credential changes.
- No Git commit or GitHub push.
- Data and feature outputs were written only to the isolated Research/Staging location.


## 8. Research training runner prepared, but not executed

Added `ml/training/train_eac4_reanalysis_research.py`. Its first action is `require_training_release("eac4_reanalysis_research")`, before reading the feature Parquet or creating an output directory. After approval it will fit separate PM2.5 and PM10 research models, compare HistGradientBoosting and ExtraTrees on the validation split, refit the selected candidate on train+validation, then evaluate the locked test against a governorate-by-period climatology baseline. Any saved artifacts go under `07_Machine_Learning/Models/research/eac4_reanalysis/<data_snapshot_id>/` and are explicitly not production models.

The runner was invoked once with the current missing approval file. It stopped at the authorization gate with `TrainingReleaseBlocked`; no dataset was loaded and no model artifact directory was created. The runner's guard test also passed.

The release gate now verifies both the approval file's dataset-manifest SHA-256 and each artifact path/hash declared in that manifest. A unit test modifies a Parquet artifact without changing the manifest and confirms release remains blocked.

Final regression after adding the guarded runner:
- Full ML unit suite: **53 passed, 1 warning**.
- Full non-Spark regression suite: **412 passed, 12 skipped, 1 deselected, 1 warning**.
- Separate Docker Spark suite from the prior validation pass: **22 passed, 5 skipped**.


The research runner consumes only the exact dataset-manifest path returned by the approved release record (not a hard-coded default), preventing an approval for one dataset from authorizing a different snapshot. Its tests prove both that approval is checked before dataset loading and that the approved manifest path is the path passed to the loader.
