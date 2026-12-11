FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir --default-timeout=120 --retries=10 streamlit==1.67.0 pandas==2.2.3 numpy==2.1.3 joblib==1.4.2 scikit-learn==1.6.1 catboost==1.2.8
COPY 09_Consumption/Streamlit/app.py 09_Consumption/Streamlit/Analysis_Dashboard.py ./
COPY 09_Consumption/Streamlit/ui.py ./ui.py
COPY 09_Consumption/Streamlit/.streamlit/config.toml ./.streamlit/config.toml
COPY 09_Consumption/Streamlit/research_forecast.py ./research_forecast.py
COPY 09_Consumption/Streamlit/research_daily_forecast.py ./research_daily_forecast.py
COPY 09_Consumption/Streamlit/forecast_dashboard.py ./forecast_dashboard.py
COPY 09_Consumption/Streamlit/seasonal_analytics.py ./seasonal_analytics.py
COPY 09_Consumption/Streamlit/assets/five_day_model_diagnostics.json ./five_day_model_diagnostics.json
RUN mkdir -p ./pages ./07_Machine_Learning
COPY 07_Machine_Learning/ml ./07_Machine_Learning/ml
COPY 07_Machine_Learning/Inference ./07_Machine_Learning/Inference
ENV PYTHONPATH=/app/07_Machine_Learning
COPY 09_Consumption/Streamlit/pages/01_Live_AQI_Monitoring.py ./pages/01_Live_AQI_Monitoring.py
COPY 09_Consumption/Streamlit/pages/02_Five_Day_AI_Air_Quality_Forecast.py ./pages/02_Five_Day_AI_Air_Quality_Forecast.py
COPY 09_Consumption/Streamlit/pages/03_Published_AI_Air_Quality_Forecast.py ./pages/03_Published_AI_Air_Quality_Forecast.py
COPY 09_Consumption/Streamlit/pages/04_CAMS_Global_Forecast_Explorer.py ./pages/04_CAMS_Global_Forecast_Explorer.py
COPY 09_Consumption/Streamlit/pages/05_Historical_CAMS_EAC4_Analysis.py ./pages/05_Historical_CAMS_EAC4_Analysis.py
COPY 09_Consumption/Streamlit/pages/06_Multi_Source_Air_Quality_Analytics.py ./pages/06_Multi_Source_Air_Quality_Analytics.py
COPY 09_Consumption/Streamlit/pages/07_Seasonal_Air_Quality_Trends.py ./pages/07_Seasonal_Air_Quality_Trends.py
EXPOSE 8501
RUN useradd --system --uid 10001 --create-home --shell /usr/sbin/nologin app
ENV HOME=/home/app
USER 10001:10001
CMD ["streamlit", "run", "Analysis_Dashboard.py", "--server.address=0.0.0.0"]
