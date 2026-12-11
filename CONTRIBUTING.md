# Contributing to EAQI

Thanks for helping improve Egypt Air Quality Intelligence.

## Before making a change

1. Read the [README](README.md) and [Project Map](docs/PROJECT_MAP.md).
2. Identify the owning capability folder before changing code.
3. Check whether the change affects a data contract, Airflow DAG, Databricks Job path, Docker image, or published snapshot.
4. Never include credentials, private data, generated runtime state, or local environment files in a commit.

## Development checks

Run the checks relevant to your change from the repository root:

```bash
python -m pytest -q
ruff check .
ruff format --check .
docker compose config -q
```

For orchestration and ingestion changes, also run:

```bash
python -m pytest tests/unit/airflow tests/unit/ingestion -q
```

## Pull requests

- Keep changes focused and explain the problem, implementation, and operational impact.
- Add or update tests for changed behavior and data contracts.
- Update documentation when schedules, runtime paths, data products, or release status change.
- Call out any cloud-side effects, cost implications, migration, or backfill requirements.
- Do not promote experimental models or forecasts without the documented validation and release approval.

## Runtime safety

Do not run destructive volume, database, lakehouse, checkpoint, or cloud cleanup commands as part of routine development. Preserve operational state unless a reviewed migration or recovery procedure explicitly requires a change.
