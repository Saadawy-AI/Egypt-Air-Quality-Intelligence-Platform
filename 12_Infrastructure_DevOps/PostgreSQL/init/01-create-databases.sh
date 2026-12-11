#!/bin/bash
set -euo pipefail

: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}"
: "${OPERATIONS_DB_PASSWORD:?OPERATIONS_DB_PASSWORD is required}"

# Airflow metadata has its own PostgreSQL service, volume and private network.
# This bootstrap owns only the OLTP operations database.
psql -X -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v operations_password="$OPERATIONS_DB_PASSWORD" <<'SQL'
CREATE ROLE operations_app LOGIN PASSWORD :'operations_password';
CREATE DATABASE egypt_air_operations OWNER operations_app;
SQL

export PGPASSWORD="$OPERATIONS_DB_PASSWORD"
psql -X -v ON_ERROR_STOP=1 --username operations_app --dbname egypt_air_operations \
  --file /opt/bootstrap/schema.sql

echo "Isolated OLTP operations database initialized. Airflow metadata is provisioned separately."
