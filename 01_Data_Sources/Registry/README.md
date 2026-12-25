# Source Registry

- registry.py is the narrow runtime registry. It contains only the three implemented external API adapters: OpenAQ, Open-Meteo Air Quality, and Open-Meteo Weather.
- catalog.json (version 1.1.0) is the complete governed source-family inventory: runtime APIs, research archives, partner file-intake candidates, reference geography, and derived diagnostics.
- catalog.py validates catalog membership, checks the Open-Meteo variable lists against runtime settings, and summarizes activation conditions without launching network requests.
- Consumers must not infer that a registered client was successfully fetched in every cycle. OpenAQ is optional and requires a non-empty OPENAQ_API_KEY; when empty, the ingestion orchestrator deliberately skips it.
- Predictor and training-label eligibility are separate evidence gates. No currently catalogued source is approved as an operational predictor or an ML training label in the 25 December 2026 review.

The sources/catalog.json path under 02_Data_Ingestion/Collectors/ingestion/ is a compatibility mirror and is regression-tested to remain byte-identical to this canonical catalog.

See the EAQI source correction audit (docs/reports/EAQI_SOURCE_CATALOG_CORRECTION_2026-12-25.md).
