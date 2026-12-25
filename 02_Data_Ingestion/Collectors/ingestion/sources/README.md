# EAQI Source Catalog and Runtime Registry

- catalog.json is the compatibility mirror of the canonical 01_Data_Sources/Registry/catalog.json. The test suite requires both copies to be byte-identical.
- catalog.py validates the catalog and produces an ingestion-readiness summary. It checks that Open-Meteo Air Quality and Weather variable lists match runtime configuration.
- SOURCE_REGISTRY imported by __init__.py is intentionally narrower: it lists only sources with implemented runtime client and pipeline adapters.

The three implemented API adapters are OpenAQ, Open-Meteo Air Quality, and Open-Meteo Weather. OpenAQ is optional and requires a non-empty OPENAQ_API_KEY; an empty key causes run_ingestion to skip that source. The two Open-Meteo clients are requested by the ingestion orchestrator. The production and local Airflow DAGs target different brokers and run on different schedules.

Catalog membership does not imply current data availability, complete Egypt coverage, independent model lineage, verified provider availability, calibration, or operational/ML eligibility. See 01_Data_Sources/README.md and docs/reports/EAQI_SOURCE_CATALOG_CORRECTION_2026-12-25.md.
