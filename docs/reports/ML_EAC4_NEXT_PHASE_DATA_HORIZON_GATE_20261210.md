# ML Next-Phase Data Horizon Gate — 2026-12-10

## Decision

**Candidate-model comparison is BLOCKED pending a genuinely new, sufficiently long, explicitly approved evaluation cohort.** No candidate training or hyperparameter tuning was run in this step.

## 1. Previously consumed temporal scope

The approved EAC4 feature-candidate manifest binds the research cohort to:
- Source: CAMS EAC4 reanalysis only.
- Temporal scope: 2024-01-01 through 2025-12-31 (Africa/Cairo).
- Spatial scope: 27 Egyptian governorates.
- Targets: PM25 and PM10, 58,995 rows each.
- Features: 47 lagged meteorology, calendar/period and governorate features.
- Snapshot: 8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a.

The rolling temporal validation used six windows ending 2025-12-31:
2024 Q3, 2024 Q4, 2025 Q1, 2025 Q2, partial 2025 Q3, and 2025 Q4. Therefore, these windows are diagnostic evidence already examined; they must not be repurposed as an untouched final test set after seeing their results.

## 2. Newer local data inspected

The only later-dated air-quality candidate identified in the research staging inventory is:
`data/staging/research/cams_global_analysis_2026_pilot_20261116/manifest.json`

Manifest facts:
- Product: CAMS Global Atmospheric Composition **analysis**, not EAC4 reanalysis.
- Date: 2026-11-16 only.
- Four valid times: 00:00, 06:00, 12:00, 18:00 UTC.
- Native frequency: 6-hourly.
- Grid: 27 × 33 over the defined Egypt-area bounding box.
- PM2.5 and PM10 fields are present, with finite grid values.
- Manifest explicitly states this is a separate source cohort and model output, not ground-monitor observation.

This is not a sufficiently long independent temporal evaluation window. It is also a different product/source cohort from the approved EAC4 training cohort. Its rows cannot be appended to EAC4 or treated as interchangeable targets without a separate source-qualification and approval process.

## 3. Existing authorization boundary

The current approval file authorizes only:
- task: `eac4_reanalysis_research`
- source cohort: `cams_eac4_reanalysis`
- snapshot: `8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a`
- targets: PM25 and PM10
- scope: retrospective research-only training.

It does not authorize a new CAMS Global Analysis cohort, an expanded 2026 source/time scope, or operational use. No approval metadata was changed.

## 4. Candidate comparison protocol to preserve

Once a new independent cohort is available and explicitly approved for research:
1. Freeze source manifests, checksums, target definitions, feature schema and temporal bounds before any fitting.
2. Preserve the historical EAC4 rolling results as diagnostics only; do not tune against those reported folds.
3. Compare a fixed candidate set: HistGradientBoosting, ExtraTrees and CatBoost (if installed and reproducibly version-pinned), separately for PM25 and PM10.
4. Use train-only preprocessing and a predeclared chronological validation interval for model selection.
5. Keep a later, untouched chronological test interval sealed until all model choices are frozen.
6. Compare against at least a seasonal climatology baseline and a persistence/naive baseline where the target cadence supports it.
7. Report MAE, RMSE, R², bias, fold stability, governorate/season breakdowns and uncertainty diagnostics.
8. Keep the output research-only; no registry, ML Gold, deployment or inference schedule.

## 5. Actions performed in this gate

- Read-only inspection of the EAC4 feature manifest, training approval, supervised-cohort manifest, training runner, rolling-validation runner, existing model summary, and CAMS Global Analysis pilot manifest.
- No data was modified or combined.
- No model was fitted or tuned.
- No Databricks/Azure action, Git commit/push, registry write, deployment, ML Gold publication or inference schedule occurred.

## 6. Required next input

To proceed with candidate comparison, the project needs a separate, adequately long and qualified chronological cohort beyond the already-used 2024–2025 windows, plus explicit authorization covering that source, period, targets and research-only training. The one-day 2026 Global Analysis pilot does not satisfy this gate.
