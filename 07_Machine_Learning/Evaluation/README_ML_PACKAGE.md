# EAC4 Research Model Evaluation

This evaluation pipeline audits already-trained CAMS EAC4 reanalysis research artifacts. It does not train models, write to a model registry, publish ML Gold, deploy serving, or schedule inference.

## Run

From the repository root, run:

    python -m ml.evaluation.evaluate_eac4_reanalysis_research

For a faster run without permutation importance:

    python -m ml.evaluation.evaluate_eac4_reanalysis_research --skip-permutation

Optional parameters:
- --manifest: approved feature-candidate manifest path.
- --output-dir: new output directory; it must not already exist.
- --permutation-repeats: number of repeated feature permutations (default: 3).

## Fail-closed checks

Before scoring, the evaluator checks the current manifest SHA-256, Parquet SHA-256, row count, snapshot ID, feature order, model metadata, model target semantics, and research-only status. It also verifies that current predictions reproduce the stored held-out test MAE, RMSE, and R².

## Diagnostics produced

- Overall held-out metrics, signed residual bias, median and 90th-percentile absolute error.
- Governorate-period climatology, seasonal governorate-period climatology, and one-step persistence comparisons.
- Per-governorate, governorate-season, season, period, and year-quarter diagnostics.
- Train/test feature distribution comparisons using standardized mean differences.
- Descriptive permutation importance on a deterministic test sample; it is not used for feature selection.
- Residual and actual-versus-predicted PNG plots.
- Row-level held-out predictions and machine-readable JSON summary.

Outputs are written under the snapshot's diagnostics/run_<UTC timestamp> folder, with a Markdown report under docs/reports/.

## Interpretation constraints

CAMS EAC4 target values are modeled reanalysis, not ground-monitor observations. Lagged predictor availability at a historical operational issue time is not verified. The persistence comparator uses a previous observed EAC4 target and is retrospective only. Residual quantiles are not calibrated prediction intervals because the current split has no separate calibration partition. The chronological test window must be reviewed for seasonal coverage before claiming year-round generalization.

This pipeline is a research diagnostics step only and does not qualify the model for operational forecasting.


## Expanding-window temporal validation

Run the separate rolling-origin diagnostic:

    python -m ml.evaluation.run_eac4_rolling_temporal_validation

The runner uses six non-overlapping test windows from 2024 Q3 through 2025 Q4. Each fold trains only on rows strictly earlier than its test window, with an expanding training history. It clones the already-selected HistGradientBoostingRegressor and preserves its hyperparameters; it does not retune or select a model using these folds. Each fold is compared with a governorate × season × period climatology fitted only on that fold's training history.

Outputs are written to the snapshot's rolling_temporal_validation/run_<UTC timestamp> directory:
- rolling_fold_metrics.csv
- rolling_governorate_metrics.csv
- rolling_predictions.csv
- rolling_validation_summary.json

The six folds cover all four calendar seasons and all 27 governorates. This remains retrospective EAC4 reanalysis validation: it is not a forecast-vintage backtest, and it does not establish historical issue-time availability of the lagged predictors.


## Official Egyptian ambient-air station dataset intake

The first-stage contract for a future CHMESR/EEAA PM2.5/PM10 station-level release is defined in:

- `07_Machine_Learning/Datasets/contracts/official_reference_station_dataset_v1.yaml`
- `07_Machine_Learning/Evaluation/reference_station_dataset_contract.py`
- `tests/unit/ml/test_reference_station_dataset_contract.py`

The validator is pure/local and does not load data, call APIs, train, or authorize deployment. It checks release metadata, station inventory identity and WGS84 coordinates, station deployment intervals, timezone-aware measurement timestamps, PM pollutant codes, explicit averaging intervals, supported concentration units, source record identities and duplicate event groups. Published national station-count figures are retained only as claims; only the actual delivered inventory is counted.

Run the contract tests:

    python -m pytest tests/unit/ml/test_reference_station_dataset_contract.py -q

An intake integrity pass is not research approval. Training, operational predictor use and governorate-area label use remain hard-coded false. Separate data-owner permission, station QA, calibration, spatial representativeness, label-gate review and cohort-specific approval remain mandatory.
