#!/bin/sh
set -eu

: "${PGHOST:?PGHOST is required}"
: "${PGDATABASE:?PGDATABASE is required}"
: "${PGUSER:?PGUSER is required}"
: "${PGPASSWORD:?PGPASSWORD is required}"

if [ "$PGDATABASE" != "egypt_air_operations" ]; then
  echo "Refusing to run OLTP migrations against unexpected database: $PGDATABASE" >&2
  exit 1
fi

if ! command -v psql >/dev/null 2>&1; then
  echo "psql is required to apply database migrations." >&2
  exit 1
fi

MIGRATIONS_DIR=${MIGRATIONS_DIR:-/migrations}
if [ ! -d "$MIGRATIONS_DIR" ]; then
  echo "Migration directory does not exist: $MIGRATIONS_DIR" >&2
  exit 1
fi

psql -X -v ON_ERROR_STOP=1 -c "
  CREATE TABLE IF NOT EXISTS public.platform_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
  );
"

found=0
for migration in "$MIGRATIONS_DIR"/*.sql; do
  [ -f "$migration" ] || continue
  found=1
  version=$(basename "$migration" .sql)

  applied=$(psql -X -A -t -v ON_ERROR_STOP=1 \
    -c "SELECT 1 FROM public.platform_migrations WHERE version = '$version' LIMIT 1;")

  if [ "$applied" = "1" ]; then
    echo "SKIP $version (already applied)"
    continue
  fi

  echo "APPLY $version"
  psql -X -v ON_ERROR_STOP=1 -f "$migration"
  psql -X -v ON_ERROR_STOP=1 -c \
    "INSERT INTO public.platform_migrations(version) VALUES ('$version') ON CONFLICT DO NOTHING;"
  echo "APPLIED $version"
done

if [ "$found" -eq 0 ]; then
  echo "No OLTP migrations found; operational bootstrap schema is current."
fi

echo "OLTP migration run completed."
