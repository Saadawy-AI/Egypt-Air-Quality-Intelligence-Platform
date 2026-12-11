# Aggregations and Analytical Products

Consumer-facing, validated analytical products and derived CAMS EAC4 descriptive analysis.

- export_governorate_ranking_snapshot.py exports the validated monthly PM2.5 Gold ranking.
- export_cams_eac4_gold_snapshot.py exports the validated CAMS EAC4 hourly/daily/monthly Gold snapshot.
- run_cams_analytics.py creates descriptive statistics, coverage/quality profiles, governorate and temporal summaries, outlier-review outputs and the CAMS EAC4 analytics report from the validated snapshot. It does not train or release ML models.
- [Monthly Gold publisher](../../04_Big_Data_Processing/Gold/Monthly/README.md)
- [CAMS EAC4 Streamlit consumer](../../09_Consumption/Streamlit/pages/02_CAMS_EAC4_Reanalysis.py)

Snapshot export notebooks retain their deployed Workspace paths. No Databricks Workspace files, Jobs or Cloud resources were modified.
