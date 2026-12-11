# Model inference

Production inference adapters belong here. Current candidate models are not approved for production deployment.


## Artifact contract enforcement

Before any future inference adapter loads or invokes a candidate, it must call
`validate_model_contract` from `ml.inference.model_contract` with the current
ordered feature list. The validator rejects feature-order/schema drift, estimator
dimension mismatches, and any artifact that is not explicitly approved for
production. The current checked-in `pm25_hgb_v2` metadata is research-only and
declares an 18-feature schema including `series_code`; current training code
declares 17 features and the artifact must therefore not be used by a future
inference adapter until retrained and reviewed. No inference endpoint is enabled.

Current artifact audit (2026-12-08): the checked-in `pm25_hgb_v2` estimator/metadata declare 18 features (including `series_code`), while the current training contract declares 17. The artifact validator rejects this mismatch; do not load it for inference. The artifact remains unmodified and research-only.


## Five-day governorate forecast product (2026-12-10)

The rolling five-day product contract is defined in
`07_Machine_Learning/Datasets/contracts/governorate_3period_5day_forecast_v2.yaml` and validated by
`forecast_product.py`. One complete Cairo-local date is 27 governorates ×
3 periods × PM2.5/PM10 = 162 records; a complete five-day run is 810 records.

`publish_forecast_snapshot.py` accepts an already-computed candidate batch
and a separate production approval bound to the exact batch ID, forecast
origin, generation time, model version, data snapshot ID, and target semantics.
It checks source lineage, source-response hashes or model-run IDs, native
period coverage attestation, source freshness, duplicate keys, and complete
27×3×2 date coverage. It publishes only complete dates, quarantines partial
dates, archives each immutable batch under `forecast_batches/<batch_id>.json`,
and atomically updates the latest snapshot. It cannot publish the CAMS EAC4
reanalysis emulator as an operational forecast.

The Streamlit consumer is `09_Consumption/Streamlit/pages/05_AI_Air_Quality_Forecast.py`.
It reads only a separately validated and production-approved snapshot. No
current production model or forecast batch passes the source-readiness gates,
so the page intentionally shows a no-published-forecast state until a qualified
candidate exists. This is not a live prediction endpoint.

No API ingestion, cloud job, model training, production release, Docker build,
service restart, deployment, Git commit, or Git push was performed while adding
these contracts and adapters.

The export embeds the exact approval scope and SHA-256 digest of the separate
production release record. The dashboard re-checks the scope binding and digest
format before reading any rows, and it adds snapshot age to the captured source
age so a once-fresh but subsequently stale batch cannot remain selectable.


## Five-day PM2.5 / PM10 research inference (2026-12-10)

Research-only model entrypoint:

```bash
python -m ml.inference.predict_eaqi_five_day_research --input-csv path/to/features.csv --output-csv path/to/predictions.csv
```

The adapter verifies the model bundle, dataset manifest hash, both model artifact hashes, feature schema, pollutant IDs and finite numeric inputs. It predicts PM2.5 and PM10 independently and returns concentration units (`ug/m3`) with explicit CAMS EAC4 research-emulation semantics. It requires an already prepared 37-feature NOAA GFS governorate-period batch; it does not ingest or aggregate raw weather grids.

The local smoke test passed for a complete historical held-out 780-row batch. This does not demonstrate a current-date forecast: a future, validated GFS feature batch must be supplied. The adapter does not publish snapshots, convert to AQI, serve production traffic, or issue health alerts.
