FROM apache/airflow:3.0.6

USER airflow

# Airflow is the orchestration image. Keep forecast inference dependencies in
# an isolated virtual environment so they cannot alter Airflow's own packages.
COPY --chown=airflow:0 02_Data_Ingestion/Collectors/ingestion /opt/airflow/ingestion
COPY --chown=airflow:0 01_Data_Sources/Registry /opt/airflow/01_Data_Sources/Registry
COPY --chown=airflow:0 02_Data_Ingestion/Source_Adapters /opt/airflow/02_Data_Ingestion/Source_Adapters
COPY --chown=airflow:0 03_Data_Transport /opt/airflow/03_Data_Transport
COPY --chown=airflow:0 05_Orchestration/Airflow/dags /opt/airflow/dags
COPY --chown=airflow:0 05_Orchestration/Airflow/requirements-orchestration.txt /tmp/requirements-orchestration.txt
COPY --chown=airflow:0 05_Orchestration/Airflow/requirements-forecast-runner.txt /tmp/requirements-forecast-runner.txt

# Respect the exact Airflow release constraints for the orchestration runtime.
RUN pip install --no-cache-dir \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-3.0.6/constraints-3.12.txt" \
    -r /tmp/requirements-orchestration.txt \
    && mkdir -p /home/airflow/.venvs \
    && python -m venv /home/airflow/.venvs/eaqi-forecast \
    && /home/airflow/.venvs/eaqi-forecast/bin/pip install --no-cache-dir \
       -r /tmp/requirements-forecast-runner.txt \
    && rm /tmp/requirements-orchestration.txt /tmp/requirements-forecast-runner.txt

ENV PYTHONPATH=/opt/airflow:/opt/airflow/dags:/opt/airflow/02_Data_Ingestion/Source_Adapters:/opt/airflow/03_Data_Transport
