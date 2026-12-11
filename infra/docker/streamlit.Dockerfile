FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir --default-timeout=120 --retries=10 streamlit==1.67.0 pandas==2.2.3 numpy==2.1.3 joblib==1.4.2 scikit-learn==1.6.1 catboost==1.2.8
COPY streamlit/app.py streamlit/Analysis_Dashboard.py ./
COPY streamlit/ui.py ./ui.py
COPY streamlit/research_forecast.py ./research_forecast.py
COPY streamlit/forecast_dashboard.py ./forecast_dashboard.py
RUN mkdir -p ./pages ./ml/inference
COPY ml/__init__.py ./ml/__init__.py
COPY ml/inference/forecast_product.py ./ml/inference/forecast_product.py
COPY streamlit/pages/01_AQI_Monitoring.py ./pages/01_AQI_Monitoring.py
COPY streamlit/pages/02_CAMS_EAC4_Reanalysis.py ./pages/02_CAMS_EAC4_Reanalysis.py
COPY streamlit/pages/03_Cross_Source_Analytics.py ./pages/03_Cross_Source_Analytics.py
COPY streamlit/pages/04_CAMS_Global_Forecast_Research.py ./pages/04_CAMS_Global_Forecast_Research.py
COPY streamlit/pages/05_AI_Air_Quality_Forecast.py ./pages/05_AI_Air_Quality_Forecast.py
COPY streamlit/research_daily_forecast.py ./research_daily_forecast.py
COPY streamlit/pages/06_AI_Five_Day_Research_Forecast.py ./pages/06_AI_Five_Day_Research_Forecast.py
EXPOSE 8501
RUN useradd --system --uid 10001 --create-home --shell /usr/sbin/nologin app
ENV HOME=/home/app
USER 10001:10001
CMD ["streamlit", "run", "Analysis_Dashboard.py", "--server.address=0.0.0.0"]
