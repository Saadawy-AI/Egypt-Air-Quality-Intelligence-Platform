FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY 02_Data_Ingestion/Collectors/ingestion/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --requirement /tmp/requirements.txt \
    && pip check \
    && rm -f /tmp/requirements.txt \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

RUN mkdir -p /app/data/logs && chown -R 10001:10001 /app/data

COPY --chown=10001:10001 02_Data_Ingestion/Collectors/ingestion /app/ingestion
COPY --chown=10001:10001 01_Data_Sources/Registry /app/01_Data_Sources/Registry
COPY --chown=10001:10001 02_Data_Ingestion/Source_Adapters /app/02_Data_Ingestion/Source_Adapters
COPY --chown=10001:10001 03_Data_Transport /app/03_Data_Transport
COPY --chown=10001:10001 eaqi_source_adapters /app/eaqi_source_adapters
COPY --chown=10001:10001 eaqi_transport /app/eaqi_transport

USER 10001:10001

CMD ["python", "-m", "ingestion.main"]