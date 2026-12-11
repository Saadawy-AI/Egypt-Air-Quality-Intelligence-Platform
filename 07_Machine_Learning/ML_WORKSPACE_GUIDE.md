# Machine Learning Workspace

## Purpose

The ml/ tree contains source qualification, historical research, training gates, forecast inference contracts, publication validation, and monitoring. It is not a blanket production ML pipeline. Operational eligibility is controlled per dataset, model, source vintage, and publication batch.

## Structure

| Directory | Responsibility |
|---|---|
| contracts/ | Versioned forecast, source-vintage, and supervised-data contracts |
| evaluation/ | EDA/source audits, historical cohort builders, temporal validation, point-in-time joins and station gates |
| training/ | Research training runners, comparison baselines, task-scoped release approvals and training gates |
| inference/ | Rolling forecast period generation, candidate validation and gated Forecast Gold publication |
| monitoring/ | PSI/missingness drift and quality-gated performance |
| models/ | Ignored local model artifacts; do not commit generated models without a release decision |

## Current five-day forecast product

Contract: contracts/governorate_3period_5day_forecast_v2.yaml

Output grain: governorate × Cairo-local date × daily period × pollutant.

Periods:
- MORNING: 06:00–12:00
- MIDDAY: 12:00–18:00
- EVENING_NIGHT: 18:00–06:00 next date

Maximum complete output: 27 × 5 × 3 × 2 = **810 values** per batch. Only complete dates are exposed; missing values are not imputed for publication.

## Key code

- inference/forecast_product.py: date-window and period coverage validation.
- inference/publish_forecast_snapshot.py: strict publication gate and immutable batch archive.
- monitoring/forecast_monitoring.py: PSI/missingness drift and quality-gated evaluation.
- training/training_gate.py: release-approval gate.
- training/train_noaa_gfs_eac4_emulation_research.py: research-only NOAA-to-EAC4 emulator training.
- Feature_Engineering/multisource_asof_join.py: canonical point-in-time join implementation.
- Feature_Engineering/build_eac4_research_feature_candidate.py: retrospective research-only feature builder.
- evaluation/source_vintage_contract.py: source-vintage metadata validation.

## Five-day 26-governorate research model (2026-12-10)

A separate CatBoost research-emulation model pair has now been trained for the user-approved 26-governorate scope (Damietta excluded), five Cairo-local dates, three periods, and separate PM2.5 / PM10 targets. The complete research batch contains 780 rows (26 × 5 × 3 × 2). Both selected models beat the seasonal governorate-period-month baseline on aggregate held-out MAE and RMSE: PM2.5 improves MAE by 6.32% and RMSE by 8.63%; PM10 improves MAE by 8.89% and RMSE by 9.61%.

This is a separate research scope from the existing candidate product contract above, which still specifies 27 governorates / 810 rows. Do not assume the 27-governorate publication contract accepts the 26-governorate research bundle. Resolve that contract difference explicitly before product integration.

The research model targets are CAMS EAC4 modeled reanalysis values, not station observations. Archived NOAA GFS provider availability at historical issue time is not verified; all rows remain PIT- and operationally ineligible. The model can produce a prediction file when supplied with a fresh batch of the exact 37 NOAA GFS-derived governorate-period feature columns. The inference adapter does not ingest or spatially aggregate raw GFS files by itself. Its successful historical smoke test is a software/model-load check, not a current-date forecast or operational skill validation.

Training runner: `training/train_eaqi_five_day_research.py`
Inference adapter: `inference/predict_eaqi_five_day_research.py`
Model artifacts: `models/research/eaqi_five_day_emulation/<snapshot_id>/`
Training and inference remain separate from production Forecast Gold and the Streamlit production forecast consumer.

CAMS Global forecast experiments are also research candidates. Their historic local panels have short horizons and incomplete governorate/availability lineage. OpenAQ station labels do not currently pass the strict reference gate.

## Production boundary

The Streamlit forecast page reads only a separately approved/published Forecast Gold snapshot. It does not call research joblib files directly. At the current review:
- no operational Forecast Gold snapshot was present;
- no daily inference schedule was enabled;
- calibrated prediction interval artifacts were not produced;
- a production SHAP explanation bundle was not produced;
- independent national station validation was not available.

See ../docs/PROJECT_MAP.md and ../docs/reports/README.md for the evidence chain.
