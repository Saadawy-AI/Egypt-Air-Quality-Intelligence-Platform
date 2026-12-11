"""Safely bootstrap the dedicated OLTP operations database on a running PostgreSQL service."""

from pathlib import Path
import os
import subprocess
import tempfile

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
ENV_FILE = ROOT / ".env.oltp"
SCHEMA_FILE = ROOT / "12_Infrastructure_DevOps" / "PostgreSQL" / "oltp" / "schema.sql"
CONTAINER = os.getenv("OLTP_CONTAINER_NAME", "egypt-air-quality-postgres-1").strip()
DB_SUPERUSER = os.getenv("OLTP_SUPERUSER", "postgres").strip()
OS_USER = os.getenv("OLTP_OS_USER", "postgres").strip()
DATABASE = "egypt_air_operations"
APP_ROLE = "operations_app"


def read_env_file(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def docker(*args: str) -> str:
    result = subprocess.run(
        ["docker", *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return result.stdout.strip()


def psql(database: str, sql: str) -> str:
    return docker(
        "exec",
        "--user",
        OS_USER,
        CONTAINER,
        "psql",
        "-X",
        "-A",
        "-t",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        DB_SUPERUSER,
        "-d",
        database,
        "-c",
        sql,
    )


def main() -> int:
    if not ENV_FILE.is_file() or not SCHEMA_FILE.is_file():
        raise SystemExit(
            "Missing .env.oltp or canonical OLTP schema. Generate credentials first."
        )
    env = read_env_file(ENV_FILE)
    password = env.get("OPERATIONS_DB_PASSWORD")
    if not password:
        raise SystemExit(".env.oltp has no OPERATIONS_DB_PASSWORD value.")

    running = docker("inspect", "--format", "{{.State.Running}}", CONTAINER)
    if running.lower() != "true":
        raise SystemExit(f"OLTP PostgreSQL container is not running: {CONTAINER}")

    with tempfile.TemporaryDirectory(prefix="egypt-air-oltp-") as temp_dir:
        role_sql = Path(temp_dir) / "operations_role.sql"
        wrapper = Path(temp_dir) / "apply_oltp_schema.sql"
        escaped_password = password.replace("'", "''")
        role_exists = psql(
            "postgres", f"SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}'"
        )
        role_statement = (
            f"ALTER ROLE {APP_ROLE} WITH LOGIN PASSWORD '{escaped_password}';"
            if role_exists == "1"
            else f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{escaped_password}';"
        )
        role_sql.write_text(role_statement + "\n", encoding="utf-8")
        docker("cp", str(role_sql), f"{CONTAINER}:/tmp/egypt_air_operations_role.sql")
        try:
            docker(
                "exec",
                "--user",
                OS_USER,
                CONTAINER,
                "psql",
                "-X",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                DB_SUPERUSER,
                "-d",
                "postgres",
                "-f",
                "/tmp/egypt_air_operations_role.sql",
            )
        finally:
            docker("exec", CONTAINER, "rm", "-f", "/tmp/egypt_air_operations_role.sql")

        database_exists = psql(
            "postgres", f"SELECT 1 FROM pg_database WHERE datname = '{DATABASE}'"
        )
        if database_exists != "1":
            psql("postgres", f"CREATE DATABASE {DATABASE} OWNER {APP_ROLE}")
        else:
            psql("postgres", f"ALTER DATABASE {DATABASE} OWNER TO {APP_ROLE}")

        wrapper.write_text(
            f"SET ROLE {APP_ROLE};\n\\i /tmp/egypt_air_oltp_schema.sql\n",
            encoding="utf-8",
        )
        docker("cp", str(SCHEMA_FILE), f"{CONTAINER}:/tmp/egypt_air_oltp_schema.sql")
        docker("cp", str(wrapper), f"{CONTAINER}:/tmp/egypt_air_oltp_apply.sql")
        try:
            docker(
                "exec",
                "--user",
                OS_USER,
                CONTAINER,
                "psql",
                "-X",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                DB_SUPERUSER,
                "-d",
                DATABASE,
                "-f",
                "/tmp/egypt_air_oltp_apply.sql",
            )
        finally:
            docker(
                "exec",
                CONTAINER,
                "rm",
                "-f",
                "/tmp/egypt_air_oltp_schema.sql",
                "/tmp/egypt_air_oltp_apply.sql",
            )

    table_count = psql(
        DATABASE,
        "SELECT count(*) FROM information_schema.tables "
        "WHERE table_schema='public' AND table_type='BASE TABLE'",
    )
    service_count = psql(DATABASE, "SELECT count(*) FROM public.service_registry")
    forbidden_count = psql(
        DATABASE,
        "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename IN "
        "('dim_source','dim_governorate','dim_metric','dim_date',"
        "'fact_hourly_measurements','fact_hourly_forecasts',"
        "'fact_hourly_risk_assessments','model_registry','model_evaluations')",
    )
    if forbidden_count != "0":
        raise SystemExit("OLTP bootstrap contains forbidden analytical tables.")
    if int(table_count) != 11:
        raise SystemExit(f"Unexpected OLTP table count: {table_count} (expected 11).")

    print(
        f"OLTP_BOOTSTRAP_OK database={DATABASE} role={APP_ROLE} "
        f"tables={table_count} registered_services={service_count} "
        "analytical_tables=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
