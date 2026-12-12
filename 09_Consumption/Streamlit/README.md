# Streamlit Applications

Canonical home for the EAQI analytics dashboard and the separately scoped OLTP operations dashboard.

- `app.py`: Egypt Overview governorate PM2.5 ranking dashboard (main view of local port 18501).
- `pages/`: AQI Snapshot & Hourly Outlook, Experimental Five-Day PM2.5/PM10, Approved Five-Day Forecast, CAMS Model Research Explorer, Historical CAMS EAC4, Cross-Source Analytics, Seasonal PM2.5 Trends, and the separate Platform Operations page.
- `ui.py`: shared visual system and branding.
- `research_forecast.py`, `research_daily_forecast.py`, `forecast_dashboard.py`, and `seasonal_analytics.py`: shared data validation and research helpers.
- `assets/` and `components/`: application assets and reusable UI components.

Docker build definitions remain in `12_Infrastructure_DevOps/Docker` and copy the canonical source files from this directory. The local analytics app at port 18501 intentionally excludes `03_Platform_Operations.py`; that page is hosted by the separate operations container on port 18502.

## Streamlit Community Cloud

Deploy the full port 18501 application using `streamlit_cloud/app.py` as the Community Cloud main file. The Cloud entrypoint registers the original page scripts in this directory directly, with explicit labels matching the local `Analysis_Dashboard.py` entrypoint and `pages/` filenames. No page implementation is copied or forked. See `streamlit_cloud/README.md` for deployment settings and the exact hosted scope.
