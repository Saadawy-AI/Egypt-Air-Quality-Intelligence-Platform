FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/07_Machine_Learning
WORKDIR /app
COPY 07_Machine_Learning/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY 07_Machine_Learning /app/07_Machine_Learning
CMD ["python", "-m", "ml.training.train_pm25"]
