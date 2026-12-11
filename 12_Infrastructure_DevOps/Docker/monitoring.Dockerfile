FROM python:3.11-slim
WORKDIR /app
COPY 11_Monitoring_Quality/monitoring/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --default-timeout=120 --retries=10 -r /app/requirements.txt
COPY 11_Monitoring_Quality/monitoring /app/monitoring
COPY 10_Notifications/notifications /app/monitoring/notifications
ENV PYTHONUNBUFFERED=1
RUN useradd --system --uid 10001 --create-home --shell /usr/sbin/nologin app
ENV HOME=/home/app
USER 10001:10001
CMD ["python", "-u", "-m", "monitoring.alerts.anomaly_detector"]
