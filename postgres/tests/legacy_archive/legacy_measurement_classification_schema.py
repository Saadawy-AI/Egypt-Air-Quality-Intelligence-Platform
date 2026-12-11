import re
from pathlib import Path


SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "schema.sql"


def _classification_view(schema):
    match = re.search(
        r"CREATE VIEW public\.fact_hourly_measurements_classified AS(.*?);",
        schema,
        flags=re.DOTALL,
    )
    assert match is not None
    return match.group(0)


def test_classification_view_is_created_after_fact_and_source_tables():
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    fact_table = re.search(
        r"CREATE TABLE public\.fact_hourly_measurements\s*\(", schema
    )
    view = re.search(
        r"CREATE VIEW public\.fact_hourly_measurements_classified AS", schema
    )

    assert fact_table is not None
    assert view is not None
    assert view.start() > fact_table.start()
    assert "JOIN public.dim_source s ON" in _classification_view(schema)


def test_classification_keeps_observations_separate_from_model_output():
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    view_sql = _classification_view(schema)

    assert "'openaq'::text" in view_sql and "'esp32_pm_sensor'::text" in view_sql
    assert "'open_meteo_air_quality'::text" in view_sql
    assert "'open_meteo_weather'::text" in view_sql
    assert "THEN 'observation'::text" in view_sql
    assert "THEN 'model_output'::text" in view_sql
    assert "ELSE 'unclassified'::text" in view_sql
    assert "avg_latitude" in view_sql
    assert "avg_longitude" in view_sql
    assert "location_count" in view_sql
    assert "source_record_count" in view_sql


def test_schema_is_a_complete_psql_restore_dump():
    schema = SCHEMA_PATH.read_text(encoding="utf-8")

    assert schema.startswith("--\n-- PostgreSQL database dump")
    assert "\\restrict " in schema
    assert "\\unrestrict " in schema
    assert "PostgreSQL database dump complete" in schema
