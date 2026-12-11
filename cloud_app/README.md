# EAQI Streamlit Community Cloud Compatibility Entrypoint

This folder preserves the original Community Cloud entrypoint path so the existing deployed URL can continue to work without recreating the Streamlit app.

- Main file: `cloud_app/streamlit_app.py`
- Dependencies: `cloud_app/requirements.txt`
- Multipage wrappers: `cloud_app/pages/`

The entrypoint forwards to `streamlit_cloud/app.py`. Each page wrapper forwards to the matching `streamlit_cloud/pages/` wrapper, which in turn executes the original page implementation under `09_Consumption/Streamlit/pages/`.

Do not delete or rename this compatibility path while the deployed app is configured to use it.
