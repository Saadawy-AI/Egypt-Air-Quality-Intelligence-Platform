# Training

Research trainers and explicit task-scoped release-approval gates. Candidate model training is not orchestrated by a dedicated Airflow DAG.

## Current implementation

- [07_Machine_Learning/Training/](../../07_Machine_Learning/Training/)

## Compatibility boundary

Research training is run through explicit, task-scoped training entrypoints guarded by training_gate.py and immutable dataset-manifest checks. The daily Airflow research-forecast DAG performs inference and publication only; it does not train models. Do not weaken release gates or repurpose the inference DAG as a training scheduler.
