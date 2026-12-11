FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/workspace

WORKDIR /workspace

COPY 02_Data_Ingestion/Collectors/ingestion/requirements.txt /tmp/reqs/ingestion.txt
COPY 12_Infrastructure_DevOps/PostgreSQL/requirements.txt /tmp/reqs/postgres.txt
COPY 07_Machine_Learning/requirements.txt /tmp/reqs/ml.txt
COPY 11_Monitoring_Quality/monitoring/requirements.txt /tmp/reqs/monitoring.txt
COPY requirements-dev.txt /tmp/reqs/dev.txt

RUN pip install --no-cache-dir \
    -r /tmp/reqs/ingestion.txt \
    -r /tmp/reqs/postgres.txt \
    -r /tmp/reqs/ml.txt \
    -r /tmp/reqs/monitoring.txt \
    -r /tmp/reqs/dev.txt \
    pyyaml \
    && rm -rf /tmp/reqs

RUN useradd --create-home --uid 10001 appuser
USER 10001:10001

CMD ["python", "--version"]
