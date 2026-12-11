# Reuse the analytics image's pinned Python dependencies, but run only
# the OLTP operations page in a separate container with separate credentials.
FROM egypt-air-quality-streamlit:latest
WORKDIR /app
USER root
RUN pip install --no-cache-dir --default-timeout=120 --retries=10 "psycopg[binary]==3.2.9"
COPY --chown=10001:10001 09_Consumption/Streamlit/pages/03_Platform_Operations.py ./Operations_Dashboard.py
RUN mkdir -p /app/monitoring
COPY --chown=10001:10001 11_Monitoring_Quality/monitoring/__init__.py ./monitoring/__init__.py
COPY --chown=10001:10001 11_Monitoring_Quality/monitoring/oltp_repository.py ./monitoring/oltp_repository.py
RUN rm -rf /app/pages
USER 10001:10001
EXPOSE 8501
CMD ["streamlit", "run", "Operations_Dashboard.py", "--server.address=0.0.0.0"]
