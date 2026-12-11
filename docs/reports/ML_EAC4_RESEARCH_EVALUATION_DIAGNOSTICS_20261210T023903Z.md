# EAC4 Research Model Evaluation & Diagnostics

- Run: 20261210T023903Z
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

## Test-window coverage

- Test dates: 2025-09-13 through 2025-12-31.
- Quarters represented: 2025Q3, 2025Q4.
- Seasons represented: autumn, winter.
- Seasons absent from this held-out window: spring, summer.
- The locked test set covers only the final portion of 2025, so it does not establish year-round or all-season generalization.

| Target | Quarter | Rows | MAE | RMSE | Bias |
|---|---|---:|---:|---:|---:|
| PM25 | 2025Q3 | 1431 | 8.2723 | 10.7618 | -0.8251 |
| PM25 | 2025Q4 | 7425 | 15.0553 | 22.7508 | -0.3939 |
| PM10 | 2025Q3 | 1431 | 12.6313 | 16.6339 | -1.0311 |
| PM10 | 2025Q4 | 7425 | 22.2180 | 32.9822 | -0.2332 |

## Seasonal and spatial diagnostics

| Target | Season | Rows | MAE | RMSE | Bias |
|---|---|---:|---:|---:|---:|
| PM25 | autumn | 6372 | 13.5289 | 21.3984 | -1.8668 |
| PM25 | winter | 2484 | 15.0632 | 20.9597 | 3.1360 |
| PM10 | autumn | 6372 | 19.9933 | 30.9441 | -2.2237 |
| PM10 | winter | 2484 | 22.4020 | 30.8992 | 4.4132 |

Highest-error governorates by model MAE:

| Target | Governorate | MAE | Bias (prediction − target) |
|---|---|---:|---:|
| PM25 | 01 | Cairo | 26.2090 | -8.9072 |
| PM25 | 14 | Qalyubia  | 25.7581 | -8.4855 |
| PM25 | 16 | Gharbia  | 22.1849 | -6.8785 |
| PM10 | 01 | Cairo | 37.2108 | -12.8372 |
| PM10 | 14 | Qalyubia  | 36.5968 | -12.3302 |
| PM10 | 16 | Gharbia  | 32.8310 | -9.7506 |

Governorates with the largest negative prediction bias:

| Target | Governorate | MAE | Bias (prediction − target) |
|---|---|---:|---:|
| PM25 | 01 | Cairo | 26.2090 | -8.9072 |
| PM25 | 14 | Qalyubia  | 25.7581 | -8.4855 |
| PM25 | 16 | Gharbia  | 22.1849 | -6.8785 |
| PM10 | 01 | Cairo | 37.2108 | -12.8372 |
| PM10 | 14 | Qalyubia  | 36.5968 | -12.3302 |
| PM10 | 16 | Gharbia  | 32.8310 | -9.7506 |

The overall near-zero mean bias should not be read as uniform performance; subgroup errors can be materially larger.

## Feature diagnostics

Top descriptive permutation features (test sample; importance is RMSE increase):

| Target | Feature | Family | RMSE increase |
|---|---|---|---:|
| PM25 | period_midday | calendar_period | 5.4642 |
| PM25 | governorate_01 | governorate_indicator | 4.1728 |
| PM25 | governorate_14 | governorate_indicator | 3.8532 |
| PM25 | lag3_v10 | lagged_meteorology | 2.1481 |
| PM25 | day_of_year_cos | calendar_period | 2.1018 |
| PM10 | period_midday | calendar_period | 6.8980 |
| PM10 | governorate_01 | governorate_indicator | 5.7259 |
| PM10 | governorate_14 | governorate_indicator | 5.2860 |
| PM10 | lag3_v10 | lagged_meteorology | 3.5454 |
| PM10 | day_of_year_cos | calendar_period | 2.9464 |

Largest absolute standardized train/test feature shifts:

| Target | Feature | Family | Standardized mean difference |
|---|---|---|---:|
| PM25 | day_of_year_sin | calendar_period | -1.6711 |
| PM25 | day_of_year_cos | calendar_period | 0.7871 |
| PM25 | lag3_d2m | lagged_meteorology | 0.3389 |
| PM25 | lag2_d2m | lagged_meteorology | 0.3329 |
| PM25 | lag1_d2m | lagged_meteorology | 0.3264 |
| PM10 | day_of_year_sin | calendar_period | -1.6711 |
| PM10 | day_of_year_cos | calendar_period | 0.7871 |
| PM10 | lag3_d2m | lagged_meteorology | 0.3389 |
| PM10 | lag2_d2m | lagged_meteorology | 0.3329 |
| PM10 | lag1_d2m | lagged_meteorology | 0.3264 |

The strong calendar-feature shift is consistent with a late-year-only test window and warrants multi-window temporal validation. It is not, by itself, proof of production data drift.

## Residual and subgroup diagnostics

- grouped_diagnostics.csv reports errors by governorate, governorate-season, season, period, and year-quarter.
- feature_distribution_shift.csv reports train/test means, standard deviations, and standardized mean differences.
- permutation_feature_importance.csv is descriptive test-set importance; it is not used for feature selection.
- Residual quantiles summarize empirical test errors only; no calibrated prediction intervals are claimed.

## Governance and limitations

- No model registration, deployment, ML Gold publication, or inference schedule was executed.
- The models reproduce stored held-out test metrics against the exact manifest and feature snapshot.
- EAC4 reanalysis is not an independent observation source; no ground-station accuracy claim is made.
- Predictor availability at a historical operational forecast issue time remains unproven.

## Artifacts

- Evaluation output directory: D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\ml\models\research\eac4_reanalysis\8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a\diagnostics\run_20261210T023903Z
- Machine-readable summary: D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\ml\models\research\eac4_reanalysis\8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a\diagnostics\run_20261210T023903Z\evaluation_summary.json
