# EAQI ML Notebook Execution Structure

**Decision date:** 2026-12-09  
**Status:** Approved notebook organization; implementation remains behind the ML entry gate  
**Execution:** Azure Databricks Serverless + PySpark  
**Storage:** Delta Lake on ADLS Gen2, governed by Unity Catalog

## 1. Approved structure

The ML workflow will be implemented as nine ordered Databricks notebooks. Each notebook is a separately testable stage, reads the validated output of its predecessor, writes versioned outputs to the ML Gold domain where applicable, and records run metadata.

Silver
  |
  v
Gold / ML
  |
  +--> 01_Data_Preparation
  |       +--> Data Validation
  |       +--> Missing Values
  |       +--> Duplicate Removal
  |
  +--> 02_EDA
  |       +--> Statistical Analysis
  |       +--> Correlation Analysis
  |       +--> Outlier Detection
  |
  +--> 03_Feature_Engineering
  |       +--> Date-Time Features
  |       +--> Lag Features
  |       +--> Rolling Features
  |       +--> Weather Features
  |       +--> Geospatial Features
  |
  +--> 04_Feature_Transformation
  |       +--> Encoding
  |       +--> Transformation
  |       +--> Rescaling
  |       +--> Feature Selection
  |       +--> PCA
  |
  +--> 05_Model_Training
  |       +--> Train / Validation / Test
  |       +--> Baseline Models
  |       +--> Model Training
  |       +--> Cross Validation
  |       +--> Hyperparameter Tuning
  |
  +--> 06_Model_Evaluation
  |       +--> Evaluation Metrics
  |       +--> Error Analysis
  |       +--> Feature Importance
  |       +--> SHAP
  |
  +--> 07_Model_Artifacts
  |       +--> Trained Models
  |       +--> Scalers
  |       +--> Encoders
  |       +--> PCA Models
  |       +--> Model Metadata
  |
  +--> 08_Predictions
  |       +--> Predictions Dataset
  |       +--> Model Version
  |
  +--> 09_Monitoring
          +--> Data Drift
          +--> Model Performance
          +--> Retraining

## 2. Notebook responsibilities and handoff contracts

| Notebook | Reads | Main output / handoff |
|---|---|---|
| 01_Data_Preparation | Silver source tables | Validated, deduplicated, quality-profiled ML input dataset |
| 02_EDA | Prepared dataset | EDA tables/reports, distribution summaries, correlation outputs, outlier flags |
| 03_Feature_Engineering | Prepared dataset + approved weather/geospatial sources | Feature-enriched dataset with point-in-time-safe temporal, weather, and spatial features |
| 04_Feature_Transformation | Engineered feature dataset | Train-fitted transformation pipeline metadata and transformed feature dataset/splits |
| 05_Model_Training | Versioned transformed dataset | Baseline and candidate model runs, fold results, tuning results |
| 06_Model_Evaluation | Candidate models + untouched evaluation data | Evaluation report, error slices, explainability outputs, release-gate result |
| 07_Model_Artifacts | Approved candidate + preprocessing pipeline | Versioned model package and metadata; registry integration only after access verification |
| 08_Predictions | Approved model version + inference features | Versioned predictions Delta dataset and export manifest |
| 09_Monitoring | Source/feature/prediction/ground-truth history | Data/model drift and performance monitoring outputs; retraining recommendation/trigger |

Each notebook must:
- Be idempotent for a given input snapshot and parameter set.
- Accept explicit source_snapshot_id, dataset_version, target_contract_version, and run_id parameters as relevant.
- Validate its input contract before processing.
- Write outputs to a new immutable/versioned run path or use a carefully controlled Delta publish operation; never silently overwrite historical experiment evidence.
- Publish a manifest only after row counts, schema, quality gates, and read-after-write checks pass.
- Record notebook/code revision, runtime, source lineage, feature contract, and timestamps.
- Fail closed when required source columns, target definitions, or quality thresholds are missing.

## 3. Separation between notebooks and Gold data

The nine items above are notebook/workflow stages, not nine physical folders that must contain all their data. Notebook source code belongs in the Databricks workspace/repository (and version control). Their durable datasets, reports, manifests, and model artifacts belong in ADLS Gen2 under the ML Gold root.

Proposed storage namespaces:

- eaqi/ml/datasets/prepared/
- eaqi/ml/eda/
- eaqi/ml/features/engineered/
- eaqi/ml/features/transformed/
- eaqi/ml/experiments/training/
- eaqi/ml/experiments/evaluation/
- eaqi/ml/artifacts/models/
- eaqi/ml/artifacts/preprocessing/
- eaqi/ml/predictions/
- eaqi/07_Machine_Learning/Evaluation/monitoring/data_drift/
- eaqi/07_Machine_Learning/Evaluation/monitoring/model_performance/
- eaqi/ml/manifests/

The final physical paths and Unity Catalog table names will be frozen only after the prediction target, entity grain, horizon, and source contract are approved.

## 4. Methodological controls

- EDA is descriptive and may inspect the full approved analysis snapshot, but all learned preprocessing, feature selection, PCA, and model selection must be fitted inside training folds only.
- Lag and rolling features must be computed after sorting by entity and event time, with strict point-in-time boundaries. No future values may enter a feature row.
- Weather features must be joined by valid time and geographic key using only information available at prediction time.
- Geospatial features must use a versioned, validated governorate/grid/station mapping. Missing geographic labels must not be guessed.
- Outlier detection initially flags observations. Exclusion, clipping, or winsorization requires documented domain justification and a comparison showing its effect.
- Duplicate removal uses an approved business key and deterministic survivor rule.
- Train/validation/test splitting is chronological for forecasting. The final test partition remains untouched until final evaluation.
- PCA is fitted on training data only. LDA is included only if a classification target is approved and class/sample constraints permit it.
- Imbalance treatment is classification-only and occurs inside training folds.
- Regression uncertainty and classification probability calibration are separate task-specific evaluation paths.
- SHAP/explainability must be calculated on a documented sample and compatible model/background dataset; explanations are not causal claims.
- Retraining creates a candidate version. It cannot automatically replace the currently approved model without passing release gates.

## 5. Orchestration

The notebooks are independently executable for development and testing, but production execution will be orchestrated by Airflow through Databricks Jobs. Initial execution mode is manual. After source readiness, reproducibility, and monitoring feedback are proven, scheduled inference and controlled scheduled retraining can be enabled as separate workflows.

## 6. Current implementation gate

The notebook structure is approved. Actual feature/model implementation is blocked until the prediction contract is approved: target and unit, regression/classification task, forecast horizon, entity grain, prediction cadence, source/ground-truth semantics, and intended dashboard consumer. Do not infer these choices from the current monthly PM2.5 ranking or AQI monitoring products.


## 7. Approved target contract amendment — 2026-12-09

The prediction target is now approved at the business level. See `ML_PREDICTION_CONTRACT_GOVERNORATE_AQI_2026-12-09.md` for the authoritative contract.

Notebook implementation must now be designed for:
- Primary regression target: maximum valid hourly US AQI per governorate, Cairo-local date, and 8-hour period.
- Three periods: 00:00–08:00, 08:00–16:00, 16:00–24:00 Africa/Cairo.
- Seven-day forecast horizon; record issue time and lead time for each period.
- Secondary PM2.5 regression target only if independently qualified.
- Preserve six detailed US AQI bands in storage; map to four simplified Arabic UI groups only at presentation time.
- Period coverage checks, target provenance, forecast-vintage tracking, and point-in-time-safe features are mandatory.
- Evaluate by horizon, governorate, period, season, and source cohort. Compare with persistence/seasonal-naive and archived Open-Meteo forecast baselines where vintage data exists.

The target approval does not authorize training yet. The next authorized implementation step is source-readiness profiling: inspect Silver schemas and quantify hourly AQI/PM2.5/weather history, geographic coverage, missingness, duplicate grain, timestamp semantics, and availability of archived forecast vintages. Do not start model training or publish ML Gold until the technical entry gate passes.
