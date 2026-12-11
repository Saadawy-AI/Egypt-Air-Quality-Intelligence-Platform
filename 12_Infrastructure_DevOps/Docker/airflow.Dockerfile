FROM apache/airflow:3.0.6

USER airflow

# Airflow is an orchestration image. It does not contain Spark, ML training,
# or the historical Parquet-processing dependencies used by ingestion tools.
COPY --chown=airflow:0 02_Data_Ingestion/Collectors/ingestion /opt/airflow/ingestion
COPY --chown=airflow:0 05_Orchestration/Airflow/dags /opt/airflow/dags
COPY --chown=airflow:0 05_Orchestration/Airflow/requirements-orchestration.txt /tmp/requirements-orchestration.txt

# Respect the exact Airflow release constraints while adding only the
# lightweight runtime libraries required by Kafka ingestion and Azure Jobs API.
RUN pip install --no-cache-dir \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-3.0.6/constraints-3.12.txt" \
    -r /tmp/requirements-orchestration.txt

ENV PYTHONPATH=/opt/airflow:/opt/airflow/dags
