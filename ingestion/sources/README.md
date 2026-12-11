# EAQI Source Catalog

- `catalog.json` is the full governance and source-intake catalog: research archives, live API sources, partner deliveries, candidates, geography and derived diagnostics.
- `catalog.py` validates the catalog and produces a safe ingestion-readiness summary.
- `SOURCE_REGISTRY` in `__init__.py` is intentionally narrower: it lists only sources with implemented runtime client and Event Hubs pipeline adapters.

Do not add a provider to `SOURCE_REGISTRY` until its client, normalizer, lineage contract, publisher, source schema and tests exist. Catalog registration alone does not enable a production ingestion task.

All sources are adopted for their appropriate data role. The catalog does not imply that every source has current data, independent model lineage, verified provider availability or operational eligibility. See `docs/reports/EAQI_ALL_SOURCE_ADOPTION_AND_INGESTION_CATALOG_2026-12-10.md`.
