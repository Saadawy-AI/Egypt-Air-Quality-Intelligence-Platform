# Monthly Analytics Gold Publisher

This is the Databricks Serverless/PySpark publisher for the monthly governorate PM2.5 analytics Star Schema.

- publish_governorate_monthly_gold.py builds the monthly fact and conformed dimensions from validated Silver Delta.
- Quality gates enforce the 27-governorate, 12-month, 324-row grain, temporal/spatial completeness and dimensional-key contracts.
- The publisher is separate from hourly AQI monitoring and does not introduce PostgreSQL OLAP.

The workspace notebook path remains /Shared/eaqi/notebooks/governorate_monthly_analytics_v1.
