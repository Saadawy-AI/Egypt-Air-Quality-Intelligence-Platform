FROM apache/spark:3.5.7

USER root
# Registry writes execute inside Python workers, so the PostgreSQL driver must
# be installed in every Spark runtime image (not only on the driver host).
COPY 04_Big_Data_Processing/Shared_Components/spark/requirements-runtime.txt /tmp/spark-requirements.txt
RUN python3 -m pip install --no-cache-dir -r /tmp/spark-requirements.txt \
    && rm /tmp/spark-requirements.txt
# Ship Spark application code in the image instead of mounting it from Windows.
COPY --chown=185:185 02_Data_Ingestion/Collectors/ingestion /opt/spark-apps/ingestion
COPY --chown=185:185 02_Data_Ingestion/Source_Adapters /opt/spark-apps/02_Data_Ingestion/Source_Adapters
COPY --chown=185:185 03_Data_Transport /opt/spark-apps/03_Data_Transport
COPY --chown=185:185 04_Big_Data_Processing /opt/spark-apps/04_Big_Data_Processing
ENV PYTHONPATH=/opt/spark-apps:/opt/spark-apps/02_Data_Ingestion/Source_Adapters:/opt/spark-apps/03_Data_Transport:/opt/spark-apps/04_Big_Data_Processing/Shared_Components
USER 185:185
