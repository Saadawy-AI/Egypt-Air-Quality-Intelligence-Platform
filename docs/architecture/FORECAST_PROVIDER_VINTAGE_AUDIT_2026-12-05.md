# Forecast Provider Vintage Audit — 2026-12-05

## Scope

Read-only inspection of the existing Open-Meteo air-quality/weather clients, shared normalizer, Silver schema, Spark Gold aggregation, OLAP forecast DDL, Gold loader, and ML training DAG. No application code, live database, or streaming transport components were changed.

## Findings

### 1. Provider API responses are currently flattened into generic hourly records

Both clients request hourly arrays with `forecast_days=2` and `timezone=settings.TIMEZONE`. Each response is wrapped with source, governorate and coordinates, then `normalize_meteo_records()` expands each array position into an individual record.

The normalizer currently preserves:
- source name;
- governorate and coordinates;
- valid timestamp from the provider's hourly `time` array;
- measured/forecast variable values;
- the AQI payload version marker in the special AQI enrichment case.

It does not preserve:
- the exact request/retrieval timestamp as a dedicated field;
- an explicit provider forecast vintage/snapshot identifier;
- provider model name or model version;
- an authoritative provider model issue/initialization timestamp;
- an explicit flag distinguishing forecast horizon rows from historical/nowcast/observation rows;
- provider response metadata such as timezone/offset and per-variable units in the normalized record.

### 2. Provider forecasts are stored as generic model estimates

The Silver schema stores the normalized `data` and `metadata` maps, but has no typed forecast-vintage columns. Spark Gold's `aggregate_silver()` treats all Open-Meteo hourly records as generic measurements and groups them into hourly aggregates. It does not route future-valid records to `forecasting.fact_provider_forecast_hourly`.

The Gold loader routes the seeded Open-Meteo `model_output` sources into the generic model-estimate facts (`core.fact_air_quality_model_hourly` and `weather.fact_weather_model_hourly`), not the ground-observation facts. This preserves the broad model-output classification, but still loses the distinction between provider-issued forecasts and other model estimates: no provider forecast vintage is persisted, and the loader has no insert path into `forecasting.fact_provider_forecast_hourly`. This is a semantic classification/provenance gap, not merely a missing 7-day request parameter.

### 3. Current provider schema cannot truthfully identify the model issue time

The provider response is expanded by valid timestamp. The code does not capture a provider-issued model initialization timestamp. A client-side request time can be captured as `retrieved_at_utc`, but it must not be relabeled as `issued_at_utc`: retrieval time and provider model issue time are different concepts.

The current DWH table `forecasting.fact_provider_forecast_hourly` requires `issued_at_utc` and has `retrieved_at`. Its uniqueness grain is source + provider model name/version + issue time + valid time + governorate + metric + quantile. The ingestion path currently cannot reliably populate the required issue time or provider model identity. Using placeholders such as `unspecified` or copying retrieval time into issue time would create misleading vintage identity and must not be used as a production workaround.

### 4. The ML candidate is not a production 7-day forecasting model

The weekly ML DAG trains and registers a one-step-ahead PM2.5 candidate. The training features use observed PM2.5 lags and rolling statistics. The DAG explicitly has no automatic deployment. A candidate passing its one-hour holdout baseline gate is not equivalent to approval for recursive 168-hour inference.

The current schema's forecast run requires a registered model version, while the existing model registration lifecycle can produce candidate/rejected versions. A production forecast publisher must explicitly select an approved/production version and must reject candidates.

### 5. Forecast output tables remain separate and empty

The designed forecast outputs are:
- `forecasting.forecast_runs`;
- `forecasting.fact_forecast_values_hourly`;
- `forecasting.fact_forecast_values_period`;
- `forecasting.forecast_verification`.

They remain empty in the live warehouse as documented in the prior forecasting gap report. No production publisher currently writes them.

## Design decisions required before implementation

1. **Define provider vintage semantics.** Store request retrieval time separately from provider issue/initialization time. If the API does not expose a true issue time or stable model-run identifier, identify each immutable retrieved response with a generated snapshot ID and retain the retrieval timestamp; do not claim that this is the provider's issue time.
2. **Preserve raw response provenance.** Persist response-level metadata (provider endpoint, normalized request parameters, request/retrieval timestamp, timezone, UTC offset, response metadata, provider model selection, and response checksum) alongside the hourly values. Do not put secrets or API credentials into this metadata.
3. **Separate provider forecasts from observations.** Detect forecast rows using provider-supported semantics and explicit response boundaries. Route forecast snapshots to the provider forecast fact path, and actual/observation rows to observation facts. Do not infer forecast status solely from a timestamp being in the future.
4. **Resolve DDL grain.** Review whether `issued_at_utc` should be nullable when unavailable, whether `retrieved_at` plus a first-class snapshot/vintage key should be authoritative, and whether provider response metadata needs a companion snapshot table. Preserve idempotent loading and allow multiple retrieval vintages for the same valid timestamp.
5. **Define provider model identity.** Use an explicitly requested and documented model selection where supported. If automatic provider model selection is retained, record it as automatic/unknown rather than fabricating a specific model version.
6. **Build independent publishers.** Provider forecast ingestion and ML forecast inference should have separate tasks and run identifiers. Provider forecasts must not be represented as ML model runs.
7. **Validate completeness before publication.** Require 168 unique hourly valid times per governorate/metric/quantile and 21 valid Cairo periods per governorate/metric/quantile. A partial run must remain failed/incomplete and must not be published.
8. **Make Cairo periods DST-aware.** Derive each period's UTC boundaries using the IANA `Africa/Cairo` timezone database. Do not assume every local day has 24 hours or that local period boundaries always map to a fixed UTC offset.
9. **Verify forecasts against actuals.** Match by governorate, metric and valid interval; retain the actual fact/source reference and distinguish missing actuals from revised actuals.
10. **Keep model governance explicit.** The 168-hour air-quality model must be trained/evaluated for its actual horizon strategy (direct multi-horizon or validated recursive inference). A one-step candidate must not be promoted implicitly. Weather forecasts require a separate weather model or correctly ingested provider forecasts; historical reanalysis is not a substitute for future forecasts.

## Safe implementation sequence

1. Extend the ingestion contract with typed response-level provenance and a stable provider snapshot identifier; add unit tests for normalizer behavior and backward compatibility.
2. Add an isolated provider-vintage persistence design and migration, validated against a disposable PostgreSQL database before any live rollout.
3. Implement provider forecast routing separately from observation aggregation; add idempotency, retry, duplicate-vintage and mixed historical/forecast response tests.
4. Add a forecast completeness validator and publication-state transition tests.
5. Implement horizon-specific PM2.5 inference only after a model version is approved for that horizon; add a separate weather forecast strategy.
6. Add forecast-to-actual verification and end-to-end integration tests.
7. Only then extend provider request horizons from two to seven days and enable production scheduling.

## Explicit non-actions

- No `forecast_days` change was made.
- No forecast rows were fabricated or inserted.
- No live database schema or data was modified.
- No production model was approved or deployed.
- No Git commit, push, reset, or branch operation was performed.
