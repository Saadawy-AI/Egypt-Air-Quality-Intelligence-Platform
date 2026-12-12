# EAQI legacy Streamlit Cloud compatibility entrypoint

This directory preserves an earlier Streamlit Community Cloud entrypoint for compatibility with older app registrations.

**The current deployment uses `streamlit_cloud/app.py`**, not this compatibility wrapper.

- Current main file: `streamlit_cloud/app.py`
- Current dependency file: `streamlit_cloud/requirements.txt`
- Current runtime: Python 3.13
- Current public URL: https://egypt-air-quality-intelligence-platform.streamlit.app

The compatibility entrypoint forwards to `streamlit_cloud/app.py`, and its page wrappers forward to the canonical dashboard implementations in `09_Consumption/Streamlit`. Keep this folder while legacy deployments may still reference it, but do not select it when creating the current Community Cloud app.
