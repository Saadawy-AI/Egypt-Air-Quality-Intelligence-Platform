FROM apache/spark:3.5.7

USER root
COPY 04_Big_Data_Processing/Shared_Components/spark/requirements-runtime.txt /tmp/spark-requirements.txt
RUN python3 -m pip install --no-cache-dir "pytest==8.3.5" -r /tmp/spark-requirements.txt \
    && rm /tmp/spark-requirements.txt

ENV SPARK_HOME=/opt/spark \
    PYSPARK_PYTHON=/usr/bin/python3 \
    PYSPARK_DRIVER_PYTHON=/usr/bin/python3 \
    PYTHONPATH=/workspace:/workspace/04_Big_Data_Processing/Shared_Components:/workspace/02_Data_Ingestion/Source_Adapters:/workspace/03_Data_Transport:/opt/spark/python:/opt/spark/python/lib/py4j-0.10.9.7-src.zip \
    SPARK_LOCAL_IP=127.0.0.1

COPY --chown=185:185 04_Big_Data_Processing /workspace/04_Big_Data_Processing

WORKDIR /workspace
USER 185:185
