# OpenAQ physical-observation Silver/DWH research prototype

`openaq_observation.py` is migrated from the legacy repository as a reproducible,
local-first PySpark research prototype. It parses the Bronze
`openaq_measurements` stream, validates source records and coordinates, applies
the versioned CAPMAS governorate polygons, retains source labels and conflicts,
and separates accepted records from quarantined records.

## Runtime boundary

This prototype is not a production Silver or Gold publisher. It does not create
a production manifest and does not replace the current Databricks Serverless
Gold/Delta pipeline. Its Gate 0 / source-data contract remains a research
candidate and must be requalified against the V2 data contracts before any
production orchestration or publication.

Keep it isolated from the scheduled Airflow production DAGs until its output
schema, boundary asset version, source lineage, rejection semantics and data
quality checks are independently validated.
