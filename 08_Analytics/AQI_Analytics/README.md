# AQI Analytics

The consumer publication path for the hourly governorate AQI Gold product.

- export_governorate_aqi_snapshot.py exports only a validated and fresh AQI Gold product to the Streamlit consumer contract.
- refresh_aqi_snapshot.py remains a local operational CLI under scripts/; it invokes the configured Databricks export Job and atomically materializes the local consumer snapshot.
- [AQI Gold publisher](../../04_Big_Data_Processing/Gold/AQI/README.md)
- [Streamlit AQI consumer](../../09_Consumption/Streamlit/pages/01_AQI_Monitoring.py)

The deployed export notebook path remains /Shared/eaqi/notebooks/export_governorate_aqi_snapshot.
