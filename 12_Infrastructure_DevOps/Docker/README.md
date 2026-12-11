# Docker Runtime Definitions

Canonical location for Dockerfiles and Docker-specific patches. Root Compose files remain at the repository root because they bind multiple independent project layers.

- airflow.Dockerfile: lightweight orchestration and ingestion runtime.
- ingestion.Dockerfile: ingestion worker image.
- spark.Dockerfile and spark-test.Dockerfile: Spark runtime and isolated test runner.
- streamlit.Dockerfile and streamlit-operations.Dockerfile: separate analytics and OLTP operations dashboards.
- monitoring.Dockerfile, ml.Dockerfile, postgres.Dockerfile: supporting service images.
- python-runtime.Dockerfile: read-only developer utility image.
- patches/: Docker build-time/runtime patch utilities.

Compose build contexts remain the repository root; dockerfile paths are resolved relative to that context. Dockerfile COPY sources reference the owning architecture layers; runtime PYTHONPATH entries expose layer-owned packages without root-level compatibility directories.
