# Operational OLTP Database Migrations

The active PostgreSQL migration runner manages only the `egypt_air_operations` OLTP database. The analytical DWH is Databricks Delta Lake and is not migrated through PostgreSQL SQL files.

## Active files

- `12_Infrastructure_DevOps/PostgreSQL/oltp/schema.sql`: canonical fresh-install OLTP schema.
- `12_Infrastructure_DevOps/PostgreSQL/migrations/*.sql`: forward-only OLTP migrations.
- `12_Infrastructure_DevOps/PostgreSQL/migrations/run_migrations.sh`: runner for the `platform_migrations` ledger.
- `12_Infrastructure_DevOps/PostgreSQL/init/01-create-databases.sh`: creates `operations_app` and `egypt_air_operations` only. Airflow metadata is a separate PostgreSQL service and database.
- `docker-compose.yml`: the `postgres-migrations` one-shot service waits for PostgreSQL health and gates dependent services.

## Normal deployment

```bash
docker compose up -d
```

The migration runner exits after applying pending OLTP migrations. A failure prevents dependent services from starting.

## Run explicitly

```bash
docker compose run --rm postgres-migrations
```

## Add a migration

1. Create a sortable date-prefixed SQL file under `12_Infrastructure_DevOps/PostgreSQL/migrations/`.
2. Keep it strictly OLTP-scoped; do not add DWH dimensions, facts, Gold tables or ML data.
3. Use a transaction where supported and preserve the runner's filename-stem ledger contract.
4. Test against a disposable `egypt_air_operations` database bootstrapped from `oltp/schema.sql`.
5. Back up the target before production application and verify constraints, indexes, row counts and application integration.
6. Never edit an already-applied migration.

## Safety rules

- Never replay the fresh-install schema against a populated database.
- Never delete/recreate PostgreSQL data volumes as a migration strategy.
- Never run SQL under `migrations/legacy_archive/` as an active migration.
- Keep credentials in ignored local environment files; never put secrets in migrations or documentation.
- No database deployment or mutation is part of this repository layout migration.
