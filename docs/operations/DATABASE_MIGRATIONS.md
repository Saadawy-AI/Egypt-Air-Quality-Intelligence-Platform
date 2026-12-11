# Database Migration Operations

## Files

- `postgres/schemas/schema.sql`: canonical schema-only snapshot from the verified live database. Used only to initialize a brand-new `airquality` database.
- `postgres/migrations/*.sql`: forward-only migrations for existing databases.
- `postgres/migrations/run_migrations.sh`: migration runner. It bootstraps the ledger when absent, applies files in lexical order, records each successful version and skips versions already present in `platform_migrations`. The pre-ledger OpenAQ correction is baselined only when its exact target-row count is zero; otherwise it is applied once.
- `postgres/init/01-create-databases.sh`: creates application roles/databases and loads the schema snapshot into a newly initialized `airquality` database.
- `docker-compose.yml`: `postgres-migrations` runs after PostgreSQL health and before services that need the application schema.

## Normal deployment

```bash
docker compose up -d
```

The migration runner is a one-shot service. It exits with code 0 after applying pending migrations. A failed migration stops dependent services from starting because they require `service_completed_successfully`.

The runner creates `platform_migrations` when upgrading a pre-ledger database. The historical OpenAQ correction is baselined only when its exact target-row count is zero; otherwise it is applied once. Successful migrations are recorded by filename stem, including migrations that do not insert their own ledger row.

## Run migrations explicitly

```bash
docker compose run --rm postgres-migrations
```

Check the ledger:

```bash
docker compose exec postgres psql -U airquality -d airquality \
  -c "SELECT version, applied_at FROM platform_migrations ORDER BY version;"
```

## Add a migration

1. Create a new file with a sortable UTC/date prefix, for example `20261210_001_add_example.sql`.
2. Use a transaction where the DDL supports it.
3. Make it safe to run once and ensure the runner records the same filename stem in `platform_migrations`. Existing migration files must not be edited.
4. Test against a disposable database created from `postgres/schemas/schema.sql`.
5. Back up the live database, apply the migration, and verify constraints, indexes, row counts and application integration.
6. After successful production application, refresh the canonical schema snapshot from the live database and append the migration version to its baseline inserts.

## Important safety rules

- Never replay `schema.sql` against an existing populated database.
- Never remove or recreate the PostgreSQL data volume as a migration strategy.
- Do not add a historical data-rewrite migration to the bootstrap runner unless it is safe for an empty database and has been deliberately baselined for existing installations.
- Keep credentials in the ignored local environment file; never place them in migration files or documentation.
