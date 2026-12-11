# EAC4 Research Model Evaluation & Diagnostics

- Run: 20261210T023627Z
- Snapshot: 8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a
- Manifest SHA-256: b7a902c9f1957b5872327c72502bcc0a6d00c154eb9b853841bbe48088916d10
- Scope: retrospective research diagnostics on the locked chronological test split.
- Target semantics: CAMS EAC4 modeled reanalysis values; not ground-monitor observations.
- Operational eligibility: **NOT QUALIFIED**.

## Held-out test comparison

| Target | Model MAE | Climatology MAE | Seasonal climatology MAE | Persistence MAE* | Model RMSE | Model R² |
|---|---:|---:|---:|---:|---:|---:|
| PM25 | 13.9592 | 16.6937 | 15.3600 | 23.2148 | 21.2762 | 0.6368 |
| PM10 | 20.6689 | 25.1573 | 22.8387 | 32.7907 | 30.9315 | 0.6173 |

*Persistence metrics use rows with a prior target no more than 12 hours earlier; see coverage in evaluation_summary.json.

## Residual and subgroup diagnostics

- grouped_diagnostics.csv reports errors by governorate, governorate-season, season, period, and year-quarter.
- feature_distribution_shift.csv reports train/test means, standard deviations, and standardized mean differences.
- permutation_feature_importance.csv, when generated, is descriptive test-set importance; it is not used for feature selection.
- Residual quantiles summarize empirical test errors only; no calibrated prediction intervals are claimed.

## Governance and limitations

- No model registration, deployment, ML Gold publication, or inference schedule was executed.
- The models reproduce stored held-out test metrics against the exact manifest and feature snapshot.
- EAC4 reanalysis is not an independent observation source; no ground-station accuracy claim is made.
- Predictor availability at a historical operational forecast issue time remains unproven.

## Artifacts

- Evaluation output directory: D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\ml\models\research\eac4_reanalysis\8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a\diagnostics\run_20261210T023627Z
- Machine-readable summary: D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\ml\models\research\eac4_reanalysis\8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a\diagnostics\run_20261210T023627Z\evaluation_summary.json
