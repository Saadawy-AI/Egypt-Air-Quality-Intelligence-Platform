FROM apache/airflow:3.0.6

USER airflow

# Airflow is an orchestration image. It does not contain Spark, ML training,
# or the historical Parquet-processing dependencies used by ingestion tools.
COPY --chown=airflow:0 02_Data_Ingestion/Collectors/ingestion /opt/airflow/ingestion
COPY --chown=airflow:0 01_Data_Sources/Registry /opt/airflow/01_Data_Sources/Registry
COPY --chown=airflow:0 02_Data_Ingestion/Source_Adapters /opt/airflow/02_Data_Ingestion/Source_Adapters
COPY --chown=airflow:0 03_Data_Transport /opt/airflow/03_Data_Transport
COPY --chown=airflow:0 eaqi_source_adapters /opt/airflow/eaqi_source_adapters
COPY --chown=airflow:0 eaqi_transport /opt/airflow/eaqi_transport
COPY --chown=airflow:0 05_Orchestration/Airflow/dags /opt/airflow/dags
COPY --chown=airflow:0 05_Orchestration/Airflow/requirements-orchestration.txt /tmp/requirements-orchestration.txt

# Respect the exact Airflow release constraints while adding only the
# lightweight runtime libraries required by Kafka ingestion and Azure Jobs API.
RUN pip install --no-cache-dir \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-3.0.6/constraints-3.12.txt" \
    -r /tmp/requirements-orchestration.txt

ENV PYTHONPATH=/opt/airflow:/opt/airflow/dags
