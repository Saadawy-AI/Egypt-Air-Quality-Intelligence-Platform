# EAQI ML Platform Readiness Blueprint

**Decision date:** 2026-12-09  
**Status:** Scope approved; preparation/design phase only  
**Execution status:** ML training and ML Gold publication are not yet authorized  
**Compute/storage standard:** Azure Databricks Serverless + PySpark + Delta Lake on ADLS Gen2 + Unity Catalog  
**Orchestration:** Apache Airflow  
**Consumer:** Streamlit through validated, versioned snapshots

> **Current-status note — 12 December 2026:** This is a dated readiness blueprint, not the current Airflow inventory. The dedicated candidate-training DAG was subsequently retired. Research model training remains available through task-scoped scripts and the release gate; the active daily research-forecast DAG performs inference only.

## 1. Purpose and boundary

The ML platform will be built from zero as a separate Gold domain. It will not reuse the retired PostgreSQL OLAP/DWH design and will not mix ML datasets with Monthly Analytics Gold or AQI Monitoring Gold.

Approved end-to-end capability scope:

1. Data extraction and source profiling
2. Duplicate removal and missing-value handling
3. EDA and outlier detection
4. Feature engineering and categorical encoding
5. Numerical transformations, rescaling, normalization, and standardization
6. Feature selection, PCA, and LDA where methodologically valid
7. Class-imbalance treatment where the selected target is classification
8. Leakage-safe train/validation/test splitting
9. Baseline models, model selection, and training
10. Hyperparameter tuning, cross-validation, and regularization
11. Model evaluation, metrics, and error analysis
12. Model explainability
13. Calibration, probability calibration, and prediction uncertainty where supported by the task
14. Model serialization, persistence, versioning, inference, and deployment
15. Model/data/prediction monitoring and scheduled retraining

This is a capability checklist, not a requirement to apply every technique blindly to every model. Class-imbalance treatment, LDA, and probability calibration are classification-specific; PCA is unsupervised dimensionality reduction; regression forecasting needs regression-appropriate uncertainty and evaluation methods.

## 2. Domain separation and publication rules

Gold domains remain separate:

- gold/analytics/: monthly governorate PM2.5 ranking Star Schema.
- gold/monitoring/: provider-supplied hourly US AQI monitoring.
- gold/ml/: ML-only datasets, feature sets, evaluation outputs, inference outputs, and monitoring products.

No ML table may overwrite or become part of the Analytics Star Schema or AQI fact tables. ML Gold must preserve target definition, feature lineage, source provenance, event-time semantics, model version, and dataset version.

Until the ML entry gate in section 11 is approved:
- Do not train candidate models as part of production workflows.
- Do not publish ML feature datasets or predictions to Gold.
- Do not register production models or enable inference.
- Keep the legacy eaqi_databricks_ml_training DAG paused and the legacy ML job unused. Its Classic Compute, PostgreSQL assumptions, and DBFS output contract are obsolete.

## 3. Target and prediction contract — mandatory design gate

The business prediction target is not yet fixed. Before implementation, approve one explicit task definition:

- Prediction target and unit (for example, PM2.5 concentration in μg/m³ or a defined AQI category).
- Task type: regression, classification, or a separately justified multi-task design.
- Forecast horizon(s) and prediction cadence.
- Entity/grain: governorate, station, or grid cell. Do not mix these grains.
- Prediction timestamp and feature-availability cutoff.
- Historical lookback window.
- Whether the target represents CAMS model output, OpenAQ ground observations, or another source. These are different data products and must not be silently blended.
- Intended consumer and decision supported by the prediction.

A PM2.5 forecast is naturally a regression task. Class-imbalance treatment, LDA classification, class probabilities, and classification calibration must only be enabled if a separately approved classification target exists. If both regression and classification are required, maintain separate target contracts and evaluation tracks.

## 4. Source readiness and data lineage

Candidate source families may include CAMS/Open-Meteo history, OpenAQ observations, and meteorological covariates. Inclusion is conditional on source quality, historical coverage, geographic identity, licensing/usage constraints, and temporal availability.

Required source metadata:
- source_system, source_product, source_model, source_version when available.
- retrieved_at_utc, event_time_utc, and any source/model valid time.
- Geographic key and geographic mapping version.
- Canonical measurement name, unit, and conversion lineage.
- Raw batch/file identifier and ingestion/run identifier.
- Quality status, rejection reason, and completeness indicators.

CAMS modeled values and OpenAQ ground observations must remain distinguishable. Do not infer governorate assignment for unlabeled records without a validated spatial mapping procedure. Preserve UTC instants; derive Cairo business dates using the IANA Africa/Cairo timezone only at reporting boundaries.

## 5. ML Gold storage contract (proposed logical layout)

ADLS Gen2 Delta root:

abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/ml/

Versioned logical products:

- datasets/source_profiles/v1
- datasets/cleaned_observations/v1
- features/pm25_forecasting/v1 (name is provisional until target approval)
- features/feature_metadata/v1
- experiments/model_evaluations/v1
- predictions/batch/v1
- monitoring/data_quality/v1
- monitoring/model_performance/v1
- monitoring/drift/v1
- manifests/

Unity Catalog should expose governed ML tables in a dedicated schema when the required catalog/schema privileges are granted. Do not assume the current default schema is the final governance design. Use Delta tables with explicit schemas, partitioning justified by access patterns, and retention policies. Do not use DBFS FileStore as the production model or dataset store.

Each published dataset must carry:
- dataset_name, dataset_version, schema_version
- created_at_utc, source_snapshot_id, pipeline_run_id
- target_contract_version, feature_contract_version
- data_quality_status, row_count, and time coverage
- geographic coverage and source provenance
- deterministic content/run identifiers where practical

## 6. Data preparation and feature pipeline

Implement reusable, modular PySpark transformations with explicit input/output schemas:

1. Extract and profile source data.
2. Validate schema, types, units, timestamps, keys, and source provenance.
3. Remove duplicates using the approved business grain and deterministic survivor ordering. Never deduplicate on an arbitrary subset without a documented rule.
4. Handle missing values with target-aware policies; distinguish structurally absent, not observed, invalid, and late-arriving values. Never replace missing pollutant values with zero by default.
5. Run EDA and data-quality profiling, including temporal/geographic coverage and distributions.
6. Detect outliers using robust statistical and domain-aware methods. Flag before excluding or winsorizing; retain raw values and record treatment.
7. Engineer lag, rolling-window, calendar, spatial, and meteorological features only when they are available at prediction time.
8. Encode categorical features using train-fitted transformers; handle unseen categories explicitly.
9. Apply numerical transformations and scaling using train-fitted parameters only.
10. Perform feature selection and dimensionality reduction inside each training fold/pipeline to prevent leakage.
11. Compare PCA/LDA only when mathematically and statistically appropriate; record explained variance and transformation metadata.
12. Persist the approved feature dataset and its manifest only after quality gates pass.

All learned preprocessing objects (imputers, encoders, scalers, selectors, PCA/LDA transforms) must be fitted on training data only and persisted with the model pipeline.

## 7. Experimental design and model development

- Use chronological splits for time-dependent forecasting; do not use random splitting for time series.
- Keep train, validation, and test windows disjoint and ordered. The test set is held out until final evaluation.
- Use rolling-origin / time-series cross-validation for forecasting and stratified cross-validation for independent classification tasks where appropriate.
- Establish simple, task-appropriate baselines before complex models (persistence and seasonal-naive for forecasting; majority/prior and simple linear/logistic models for classification).
- Compare candidate models using the same folds, feature availability rules, and target contract.
- Tune hyperparameters on training/validation folds only.
- Apply regularization and early stopping where relevant.
- For imbalanced classification, report class distribution and use class weights/resampling only inside training folds. Do not resample validation or test data.
- Evaluate by time period, governorate/entity, target range, and relevant source cohorts. Aggregate metrics alone are insufficient.

## 8. Evaluation, explainability, and uncertainty

Regression evaluation may include MAE, RMSE, R², bias, and horizon-specific error; compare against persistence/seasonal-naive baselines. Classification evaluation may include per-class precision/recall/F1, macro-F1, balanced accuracy, ROC-AUC/PR-AUC where appropriate, confusion matrix, and calibration metrics.

Required analysis:
- Residual/error analysis and failure slices.
- Generalization across governorates, seasons, horizons, and source versions.
- Feature importance and a suitable explainability method (for example, permutation importance or SHAP) with documented limitations.
- Prediction intervals or another defensible uncertainty method for regression.
- Probability calibration and reliability analysis for classification, only when probabilities are used.
- Explicit release gates for unacceptable error, bias, uncertainty, and coverage.

Do not claim a model is production-ready based on one holdout score. Require multiple chronological folds and coverage across the intended deployment entities/time periods.

## 9. Model lifecycle, inference, and monitoring

Use MLflow/Unity Catalog Model Registry only after verifying workspace permissions, supported registry mode, and Serverless compatibility. Store model artifacts in governed cloud storage, not local ephemeral paths or DBFS FileStore.

Model package must include:
- Serialized estimator and complete preprocessing pipeline.
- Feature and target contract versions.
- Training dataset snapshot/version and code revision.
- Hyperparameters, metrics, validation windows, and baseline comparison.
- Dependency/runtime metadata and model signature.
- Explainability/calibration/uncertainty artifacts where applicable.

Inference must validate schema, feature freshness, missingness, and supported feature ranges before scoring. Predictions must include prediction time, target horizon, entity key, model version, feature/dataset version, inference run ID, and uncertainty/probability fields where applicable.

Monitoring must cover:
- Source freshness, volume, schema drift, null/duplicate rates, and geographic/temporal coverage.
- Feature distribution drift and prediction distribution drift.
- Delayed ground-truth performance by horizon/entity/cohort.
- Error, bias, calibration, and uncertainty coverage.
- Inference failures, latency, and model-version usage.

Scheduled retraining is a controlled workflow, not an unconditional timer. It should trigger only after source readiness and minimum new-label coverage checks; candidate models must pass the full evaluation and approval gates before promotion. Failed candidates must not replace the current approved model.

## 10. Airflow orchestration and operational controls

Create a new ML DAG only after the target, feature, and storage contracts are approved. Initially use manual triggering. The intended task boundaries are:

source_readiness → build_ml_dataset → validate_dataset → feature_engineering → train_candidates → tune_and_validate → evaluate_and_explain → approval_gate → register_model → batch_inference → validate_predictions → publish_ml_snapshot → monitor

Training, inference, and scheduled retraining should be separate DAGs or clearly separated workflows with independent retries, idempotency, and run identifiers. Airflow orchestrates Databricks Jobs API; Databricks Serverless executes PySpark. No PostgreSQL DWH dependency is permitted.

## 11. ML entry gate — do not start implementation until all pass

- [ ] User-approved prediction target, task type, entity grain, horizon, and consumer.
- [ ] Source semantics and ground-truth definition approved.
- [ ] Sufficient labeled history and geographic coverage demonstrated.
- [ ] Timestamp/valid-time semantics resolved.
- [ ] Feature availability and leakage policy documented.
- [ ] Data-quality and deduplication rules approved.
- [ ] Train/validation/test and cross-validation strategy approved.
- [ ] Baselines and release metrics defined.
- [ ] ADLS/Unity Catalog permissions and dedicated namespace confirmed.
- [ ] Serverless runtime/library compatibility verified.
- [ ] Model registry/artifact storage approach verified.
- [ ] Monitoring labels/feedback availability and retraining triggers defined.
- [ ] Streamlit ML consumer contract agreed.
- [ ] Legacy ML DAG/job confirmed paused and excluded.

## 12. Known blockers carried forward

The earlier 168-hour PM2.5 research experiment is not production-qualified: it had negative R², represented only one governorate, had limited eligible labeled history, and lacked robust rolling validation and sufficient covariates. It is research evidence only, not a production baseline or deployable model.

The existing legacy ML job/DAG uses obsolete Classic Compute, PostgreSQL assumptions, and DBFS FileStore output. It must not be reused. A new implementation must be designed against the approved Serverless/ADLS/Delta/Unity Catalog architecture.

## 13. Current decision

The requested ML capability scope is accepted as the design requirement. Preparation is authorized now; model training, ML Gold publication, model registration, deployment, and scheduled retraining remain gated until the entry criteria and prediction contract are approved. Monthly Analytics Gold and AQI Monitoring Gold remain unchanged.


## 14. Approved target amendment — 2026-12-09

The user has approved the business prediction contract documented in `ML_PREDICTION_CONTRACT_GOVERNORATE_AQI_2026-12-09.md`:

- Primary target: numeric US AQI regression at governorate × local date × 8-hour period grain.
- Three periods in `Africa/Cairo`: 00:00–08:00, 08:00–16:00, 16:00–24:00.
- Forecast horizon: seven Cairo-local dates, up to seven days ahead.
- Primary period target: maximum valid hourly US AQI in the period, a conservative product aggregation (not an official daily AQI calculation).
- Secondary target: PM2.5 concentration regression in µg/m³, conditional on independent source/data/model qualification; never derive it from AQI by a fixed conversion.
- UI: four simplified Arabic risk groups; stored data retain all six detailed US AQI bands.
- Streamlit input: governorate + date. Output includes numeric AQI, risk group, health guidance, and validated uncertainty; PM2.5 appears only if its own model is approved.
- Open-Meteo forecast is a candidate benchmark. It may be a feature only where historical forecast vintages can be reconstructed at prediction issue time. No future realized covariates or revised values may leak into training.
- A full run may produce up to 567 rows (27 × 7 × 3), but coverage must be demonstrated; never fabricate missing predictions.

This resolves the business target definition but does not pass the technical readiness gate. Source semantics, historical hourly coverage, forecast-vintage availability, temporal/geographic coverage, target construction, and model release criteria must be profiled before model training or ML Gold publication. The earlier 168-hour PM2.5 research remains non-production evidence and does not qualify the new AQI target.
