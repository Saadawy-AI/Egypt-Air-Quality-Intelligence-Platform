from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
COMPOSE_PATH = ROOT / "docker-compose.yml"
SPARK_DOCKERFILE = ROOT / "12_Infrastructure_DevOps/Docker/spark.Dockerfile"

BRONZE_ENTRYPOINT = (
    "/opt/spark-apps/04_Big_Data_Processing/Bronze/bronze/ingestion.py"
)
SILVER_ENTRYPOINT = (
    "/opt/spark-apps/04_Big_Data_Processing/Silver/silver/ingestion.py"
)


def _command_text(command: str | list[str]) -> str:
    if isinstance(command, str):
        return command
    return "\n".join(command)


def test_compose_spark_jobs_use_paths_shipped_in_the_v2_image():
    compose = yaml.safe_load(COMPOSE_PATH.read_text(encoding="utf-8"))
    services = compose["services"]

    bronze = services["spark-bronze"]
    silver = services["spark-silver"]
    bronze_command = _command_text(bronze["command"])
    silver_command = _command_text(silver["command"])

    expected_pythonpath = (
        "/opt/spark-apps:/opt/spark-apps/02_Data_Ingestion/Source_Adapters:"
        "/opt/spark-apps/03_Data_Transport:"
        "/opt/spark-apps/04_Big_Data_Processing/Shared_Components"
    )

    assert BRONZE_ENTRYPOINT in bronze_command
    assert SILVER_ENTRYPOINT in silver_command
    assert bronze["environment"]["PYTHONPATH"] == expected_pythonpath
    assert silver["environment"]["PYTHONPATH"] == expected_pythonpath
    assert (ROOT / "04_Big_Data_Processing/Bronze/bronze/ingestion.py").is_file()
    assert (ROOT / "04_Big_Data_Processing/Silver/silver/ingestion.py").is_file()


def test_spark_image_copies_layer_tree_and_exposes_shared_components():
    dockerfile = SPARK_DOCKERFILE.read_text(encoding="utf-8")

    assert (
        "COPY --chown=185:185 04_Big_Data_Processing "
        "/opt/spark-apps/04_Big_Data_Processing"
    ) in dockerfile
    assert (
        "/opt/spark-apps/04_Big_Data_Processing/Shared_Components"
        in dockerfile
    )


def test_airflow_compose_preserves_relocated_source_adapter_pythonpath():
    compose = yaml.safe_load(COMPOSE_PATH.read_text(encoding="utf-8"))
    airflow_env = compose["x-airflow-common"]["environment"]
    expected = (
        "/opt/airflow:/opt/airflow/dags:"
        "/opt/airflow/02_Data_Ingestion/Source_Adapters:"
        "/opt/airflow/03_Data_Transport"
    )
    assert airflow_env["PYTHONPATH"] == expected

    airflow_dockerfile = (
        ROOT / "12_Infrastructure_DevOps/Docker/airflow.Dockerfile"
    ).read_text(encoding="utf-8")
    assert expected in airflow_dockerfile
