FROM apache/spark:3.5.7

USER root
# Registry writes execute inside Python workers, so the PostgreSQL driver must
# be installed in every Spark runtime image (not only on the driver host).
COPY 04_Big_Data_Processing/Shared_Components/spark/requirements-runtime.txt /tmp/spark-requirements.txt
RUN python3 -m pip install --no-cache-dir -r /tmp/spark-requirements.txt \
    && rm /tmp/spark-requirements.txt
# Ship Spark application code in the image instead of mounting it from Windows.
COPY --chown=185:185 spark /opt/spark-apps/spark
COPY --chown=185:185 04_Big_Data_Processing /opt/spark-apps/04_Big_Data_Processing
USER 185:185
