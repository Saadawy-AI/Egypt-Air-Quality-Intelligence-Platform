# ML Forecast-Vintage Source Feasibility — 2026-12-10

## Decision

**CAMS Global Atmospheric Composition Forecasts is a viable candidate source for a separately qualified forecast-vintage cohort. It is not ground truth, and it does not by itself authorize model training, operational qualification, or deployment.**

This is a source-feasibility audit only. No data were downloaded, no cohort was built, no model was fitted, and no approval metadata was changed.

## 1. Verified official source characteristics

Official ADS dataset: CAMS Global Atmospheric Composition Forecasts
- Dataset ID: `cams-global-atmospheric-composition-forecasts`
- Forecast cycles: 00 UTC and 12 UTC daily.
- Forecast horizon: 5 days.
- Surface fields: hourly; model/pressure-level fields: 3-hourly.
- Horizontal grid: 0.4° × 0.4°.
- Temporal coverage listed by ADS: 2015 to present.
- PM2.5 and PM10 are listed as available surface variables.
- Each run starts from an analysis/assimilated initial state; forecast fields are model output.
- Historical archive is available through ADS/CDS API; archive retrieval is subject to a 5-day delay and older requests may be slow-access.

Official CAMS documentation describes the archived global product as 6-hourly analyses and 3-hourly forecasts up to 5 days, available since 2012 with a 5-day delay. The ADS dataset overview currently describes forecast product coverage as 2015 to present and hourly single-level fields. The dataset page and documentation use somewhat different archive start-date descriptions; actual date/variable availability must therefore be checked against the API for the selected period before cohort freeze.

## 2. Why this source is materially better than the one-day analysis pilot

The local pilot at `data/staging/research/cams_global_analysis_2026_pilot_20261116` contains only one analysis date and four 6-hourly valid times. It is not a forecast-vintage dataset.

The archived forecast product has explicit initialization cycles and lead times. Those dimensions make it possible to preserve:
- forecast initialization/run time;
- forecast lead time;
- valid time;
- retrieval/availability timestamp;
- provider dataset/version metadata;
- raw response/file checksum and extraction lineage.

The 5-day horizon is sufficient to investigate 24-hour and 48-hour lead windows, subject to successful variable/lead availability checks.

## 3. Relationship to the existing EAC4 research cohort

The approved EAC4 cohort remains a retrospective modeled-reanalysis research cohort. Its current manifest explicitly sets:
- `point_in_time_features_verified = false`
- `forecast_vintage_status = not_qualified`
- `availability_time_utc_verified = false`
- `operational_forecast_eligible = false`

The ADS EAC4 dataset overview currently lists temporal coverage 2003–2025, 3-hourly, and PM2.5/PM10 among its variables. Therefore the locally recorded 2024–2025 source period is not rejected solely on temporal-coverage grounds. This does not change the fact that EAC4 is reanalysis and not an archived forecast vintage or ground-monitor truth.

CAMS Global Forecasts must remain a distinct source cohort from EAC4. Do not concatenate their targets or treat their values as interchangeable without a separately documented cross-product contract.

## 4. Recommended qualification protocol (not executed)

1. Select a bounded historical period and a small Egypt-area spatial subset.
2. Query ADS metadata/API for PM2.5 and PM10 availability across representative dates and both 00/12 UTC cycles.
3. Confirm exact lead-time cadence and availability for lead hours 0–120; verify whether PM fields are hourly at surface for the chosen dates.
4. Download a small pilot containing multiple consecutive forecast cycles, preserving raw GRIB/NetCDF bytes and request payloads.
5. Build an immutable manifest with dataset ID, source version/cycle, initialization time, lead time, valid time, retrieval time, units, grid, area, checksum, and extraction lineage.
6. Validate no duplicate run/lead/valid-time keys, no missing expected lead intervals, and no run-time leakage.
7. Keep forecast fields separate from EAC4 reanalysis and OpenAQ station observations.
8. Separately assess whether qualified Egyptian station observations can support an independent target comparison. The existing OpenAQ audit is sparse and does not currently establish national PM10 validation.
9. Freeze the cohort and obtain explicit approval for source, period, targets, and research-only use before any model fitting or candidate comparison.

## 5. Limitations and gates

- CAMS Global forecasts are model output, not independent ground truth.
- CAMS global model upgrades occur over time; model-version changes must be captured and stratified.
- The 5-day forecast horizon does not imply the source is available at the exact issue time; actual publication/availability timestamps must be established.
- ADS historical archive access has a delay and some older data may be slow-access.
- Forecast-vintage availability does not solve the independent station-validation gap.
- No operational forecast eligibility is established by this report.

## 6. Verification performed

- Read-only inspection of EAC4 feature/supervised manifests and the local Global Analysis pilot manifest.
- Official ADS dataset pages and CAMS documentation reviewed.
- `python -m pytest testing/unit/ml/test_forecast_vintage_archive.py -q`: **5 passed**.
- No source data, model, cloud resource, registry, or Git state was modified.

## 7. Official references

- CAMS Global Atmospheric Composition Forecasts (ADS): https://ads.atmosphere.copernicus.eu/datasets/cams-global-atmospheric-composition-forecasts
- CAMS Global forecast documentation: https://confluence.ecmwf.int/pages/viewpage.action?pageId=394236419
- CAMS EAC4 reanalysis (ADS): https://ads.atmosphere.copernicus.eu/datasets/cams-global-reanalysis-eac4
- CAMS product availability overview: https://confluence.ecmwf.int/spaces/CKB/pages/56659592/What+data+and+charts+are+available+through+CAMS+Copernicus+Atmosphere+Monitoring+Service

---
