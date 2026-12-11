# EAC4 Expanding-Window Temporal Validation

- Run: 20261210T024930Z
- Snapshot: 8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a
- Fixed selected estimator refit per fold; no fold-based hyperparameter tuning.
- Targets: CAMS EAC4 modeled reanalysis, not ground truth.
- Operational eligibility: NOT QUALIFIED.

## Fold results

| Target | Fold | Train rows | Test rows | MAE | RMSE | R² | Bias | Seasonal MAE | MAE gain % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| PM25 | 2024_Q3 | 14661 | 7452 | 11.7645 | 14.8685 | 0.1033 | 8.0648 | 14.9478 | 21.30% |
| PM25 | 2024_Q4 | 22113 | 7425 | 15.6640 | 25.7857 | 0.5054 | -5.7797 | 16.7885 | 6.70% |
| PM25 | 2025_Q1 | 29538 | 7209 | 14.8573 | 22.8959 | 0.6446 | -3.1057 | 17.5186 | 15.19% |
| PM25 | 2025_Q2 | 36747 | 7371 | 14.2671 | 21.1401 | 0.3862 | 1.5693 | 15.3455 | 7.03% |
| PM25 | 2025_Q3_partial | 44118 | 5994 | 9.2190 | 12.2652 | 0.4657 | 0.1257 | 10.3861 | 11.24% |
| PM25 | 2025_Q4 | 50112 | 8883 | 13.8966 | 21.3206 | 0.6348 | -0.7564 | 15.3414 | 9.42% |
| PM10 | 2024_Q3 | 14661 | 7452 | 23.6254 | 28.3575 | -0.3988 | 19.9689 | 22.3974 | -5.48% |
| PM10 | 2024_Q4 | 22113 | 7425 | 23.7347 | 38.5712 | 0.4604 | -7.7100 | 25.2413 | 5.97% |
| PM10 | 2025_Q1 | 29538 | 7209 | 22.6588 | 34.6382 | 0.6061 | -5.5150 | 26.5643 | 14.70% |
| PM10 | 2025_Q2 | 36747 | 7371 | 23.1358 | 36.4503 | 0.3732 | 0.8653 | 25.0594 | 7.68% |
| PM10 | 2025_Q3_partial | 44118 | 5994 | 14.2316 | 19.0605 | 0.5145 | -0.5033 | 16.0693 | 11.44% |
| PM10 | 2025_Q4 | 50112 | 8883 | 20.7655 | 31.1117 | 0.6123 | -0.1468 | 22.8119 | 8.97% |

## Fold-level conclusion

- PM25: 6/6 folds beat seasonal climatology on MAE and RMSE; mean fold MAE 13.2781; worst fold MAE 15.6640.
- PM10: 5/6 folds beat seasonal climatology on MAE and RMSE; mean fold MAE 21.3586; worst fold MAE 23.7347.

## Interpretation limits

- These are retrospective expanding-window reanalysis experiments, not forecast-vintage backtests.
- EAC4 targets are modeled values, not station observations.
- Historical issue-time availability of lagged predictors remains unverified.
- Results do not authorize registration, deployment, ML Gold publication, or scheduled inference.

## Artifacts

- Summary: D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\ml\models\research\eac4_reanalysis\8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a\rolling_temporal_validation\run_20261210T024930Z\rolling_validation_summary.json
- Fold metrics: D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\ml\models\research\eac4_reanalysis\8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a\rolling_temporal_validation\run_20261210T024930Z\rolling_fold_metrics.csv
- Governorate metrics: D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\ml\models\research\eac4_reanalysis\8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a\rolling_temporal_validation\run_20261210T024930Z\rolling_governorate_metrics.csv
- Predictions: D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\ml\models\research\eac4_reanalysis\8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a\rolling_temporal_validation\run_20261210T024930Z\rolling_predictions.csv


## Spatial consistency across rolling folds

Mean governorate MAE averaged across all six folds:

| Target | Governorate | Mean MAE | Worst-fold MAE | Mean bias |
|---|---|---:|---:|---:|
| PM2.5 | Cairo | 22.2057 | 33.5011 | -1.8849 |
| PM2.5 | Qalyubia | 21.7816 | 32.929994 | -2.2453 |
| PM2.5 | Gharbia | 19.2917 | 29.6389 | -4.1309 |
| PM2.5 | Sharqia | 19.1764 | 30.0738 | -2.8347 |
| PM10 | Cairo | 33.0504 | 49.3789 | -2.6656 |
| PM10 | Qalyubia | 32.8884 | 49.5561 | -2.9626 |
| PM10 | Gharbia | 29.5887 | 44.4475 | -4.3612 |
| PM10 | Sharqia | 29.2766 | 44.5420 | -3.1660 |

The same high-error governorate cluster recurs across rolling windows, so the spatial weakness is not confined to the original late-2025 holdout. Gharbia and Monufia show the strongest average negative bias for both pollutants; Cairo and Qalyubia have the largest average MAE.

## Failure analysis: PM10, 2024 Q3

PM10 is the main exception to the otherwise consistent baseline advantage:

- Model MAE: 23.6254 versus seasonal baseline MAE 22.3974 (model is 5.48% worse).
- Model RMSE: 28.3575 versus seasonal baseline RMSE 28.5483 (model is marginally better).
- Mean residual bias: +19.9689 µg/m³, indicating strong overprediction.
- The fold has only six months of prior training history (14,661 rows per target).

Largest local errors in this fold include Port Said (MAE 36.4521, bias +32.1581), New Valley (MAE 32.1369, bias +28.3971), and Ismailia (MAE 27.9788, bias +24.4574). This pattern warrants investigation of the early-period target distribution, spatial aggregation, and training-window coverage before any retraining or correction. Do not tune on this fold and then report it as an untouched evaluation set.

## Recommended next research actions

1. Audit target distributions and seasonal/spatial support for PM10 in 2024 Q3, especially Port Said, New Valley, Ismailia, Aswan, and Dakahlia.
2. Investigate persistent spatial errors in Cairo, Qalyubia, Gharbia, and Sharqia across both pollutants.
3. Add a later rolling-origin experiment once more complete multi-year EAC4 history is available; current six windows cover the available Jan 2024–Dec 2025 cohort.
4. Keep all changes in research branches/artifacts and reserve a fresh untouched temporal window for any future model-selection experiment.
5. Continue to block operational claims until forecast vintages, point-in-time feature availability, and independent station validation are qualified.


## Additional PM10 2024 seasonal-distribution audit

The PM10 Q3 2024 overprediction aligns with a pronounced quarterly target-level shift in the EAC4 cohort:

| Period | PM10 target mean | Median |
|---|---:|---:|
| 2024 Q1 | 70.3338 | 54.9844 |
| 2024 Q2 | 68.2651 | 59.5898 |
| 2024 Q3 | 48.6404 | 44.6637 |
| 2024 Q4 | 66.3505 | 52.4947 |
| 2025 Q1 | 70.3987 | 54.5526 |
| 2025 Q2 | 67.8616 | 57.9956 |
| 2025 Q3 | 50.7441 | 46.3371 |
| 2025 Q4 | 66.8576 | 53.2098 |

The first rolling fold's training history ends on 2024-06-30. Its combined Q1/Q2 training mean is approximately 69.30 µg/m³, while the Q3 2024 target mean is 48.64 µg/m³ (about 20.66 µg/m³ lower). The model's Q3 prediction mean is 68.61 µg/m³, close to the earlier training-level mean. This is consistent with the model having insufficient prior examples of the Q3 seasonal regime; it is a supported hypothesis from this cohort, not proof of a physical cause or data defect.

The same broad seasonal pattern appears in 2025: PM10 Q3 mean 50.74 versus Q2 mean 67.86, followed by Q4 mean 66.86. By the 2025 Q3 fold the model has prior-year Q3 examples, and its bias is near zero. This strengthens the case for longer seasonal history and multi-year rolling evaluation rather than a post-hoc correction.

Quarterly target summaries above are descriptive cohort statistics; they are not an independent source validation.
