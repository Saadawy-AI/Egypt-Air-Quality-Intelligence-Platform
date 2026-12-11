# Streamlit Applications

Canonical home for the EAQI analytics dashboard and the separately scoped OLTP operations dashboard.

- app.py: governorate PM2.5 ranking dashboard.
- pages/: AQI monitoring, CAMS EAC4, cross-source analytics, platform operations and forecast/research pages.
- ui.py: shared visual system and branding.
- research_forecast.py and research_daily_forecast.py: gated research forecast consumers.
- forecast_dashboard.py: forecast display helpers.
- assets/ and components/: application static assets and reusable UI components.

Docker build definitions remain in 12_Infrastructure_DevOps/Docker and copy from this directory. Compose bind mounts and CI formatting checks use this canonical path.

## Public Community Cloud app

The deployment-ready public app lives in the repository-level cloud_app/ directory. It is deliberately separate from the workstation Streamlit runtime and consumes only versioned, validated snapshots. See cloud_app/README.md for its entrypoint, dependency set, deployment settings, and public-scope boundaries.
