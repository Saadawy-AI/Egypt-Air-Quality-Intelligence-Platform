# EAQI Project Directory and Docker Layout

## Single project root

The canonical V2 working project root is:

`D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform-v2`

The former `Egypt-Air-Quality-Intelligence-Platform` checkout is retired from the active runtime. V2 owns the Docker Compose project, local environment files, source mounts, and all active containers. Keep the old checkout only as an offline backup until the V2 cutover is accepted.

## Directory conventions

- `ingestion/`: source API clients, normalization, envelopes, and Kafka publication.
- `spark/`: Bronze/Silver Spark jobs, storage contracts, and DWH helpers.
- `airflow/`: DAGs, orchestration configuration, and runtime logs.
- `ml/`: approved target contracts, model interfaces, and training/evaluation code.
- `streamlit/`: Analytics and Operations UI.
- `monitoring/`: telemetry collector, notifications, and operational worker.
- `postgres/`: OLTP schema, migrations, and database tests.
- `infra/`: Dockerfiles and Azure/Databricks infrastructure definitions.
- `scripts/`: supported operational, audit, and publication utilities; `scripts/devtools/` holds diagnostic probes.
- `testing/`: unit, integration, acceptance, end-to-end, and performance tests.
- `docs/`: architecture, operations, and implementation records.
- `data/`: local runtime data, source/reference datasets, snapshots, certificates, and checkpoints. Preserve this directory unless a specific data-retention operation is approved.
- `backups/` and `archive/`: preserved historical copies, diagnostics, retired Compose definitions, and maintenance artifacts.

## Docker ownership

The canonical Compose project name is `egypt-air-quality`. Normal service containers are separate containers grouped under that single Docker Compose project; do not collapse databases, Kafka, Spark, Airflow, and Streamlit into one monolithic container.

- Normal runtime: `docker compose up -d`
- Status: `docker compose ps -a`
- Logs: `docker compose logs -f`
- Optional clean-room OLTP: `docker compose --profile fresh-database up -d postgres-oltp-fresh`
- Optional local Silver stream: `docker compose --profile local-silver up -d spark-silver`
- Devtools and Spark tests use their dedicated overlay files, both with the same project name.

Never use `docker compose down -v` for routine maintenance. Named volumes hold PostgreSQL, Kafka, Airflow metadata, and project data.
