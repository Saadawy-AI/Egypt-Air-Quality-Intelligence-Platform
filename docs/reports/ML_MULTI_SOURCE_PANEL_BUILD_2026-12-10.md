# EAQI Multi-Source Panel Build — 2026-12-10

- Output: `data/processed/ml_multisource_v4`
- Generated: 2026-12-10T10:27:28.591915+00:00
- Panels: 15

## Build summary

- EAC4 candidate rows: 117990
- EAC4 weather feature rows: 884925
- EAC4 targets point-in-time eligible: 0
- EAC4 additional single-level rows: 473688; variables: ['aod550', 'd2m', 'duaod550', 'msl', 'pm1', 't2m', 'u10', 'v10']
- EAC4 model-level-60 trace-gas rows: 296055; variables: ['co', 'go3', 'no', 'no2', 'so2']
- EAC4 auxiliary complete rows: 769041
- openaq_station_pm25: 20116 rows; 3 sensors; 1 parameter codes
- openaq_station_weather: 162 rows; 2 sensors; 2 parameter codes
- open_meteo_air_quality_bronze: 1258572 variable-level raw events; 3 synthetic/test events; 18 unreadable Parquet files
- open_meteo_weather_bronze: 974010 variable-level raw events; 0 synthetic/test events; 2 unreadable Parquet files
- openaq_measurements_bronze: 1015 variable-level raw events; 0 synthetic/test events; 2 unreadable Parquet files
- CAMS Global Analysis: 7128 grid-cell/time/variable rows; 4 valid times; variables ['PM10', 'PM25']
- OpenAQ vs EAC4 matched diagnostic rows: 9767; ground-truth-equivalent rows: 0
- OpenAQ-derived PM2.5 horizon feature rows: 14912; series ['Cairo']
- cams_global_forecast_20261110_20261117_v3: 1664 forecast-output records; 16 cycles; leads [24, 48]; 26 governorates represented
- cams_global_forecast_20261118_20261125_v1: 1664 forecast-output records; 16 cycles; leads [24, 48]; 26 governorates represented
- CAPMAS geography dimension: 27 governorates

## Panel artifacts

| Panel | Rows | SHA-256 |
|---|---:|---|
| eac4_reanalysis_targets | 117990 | `0b1eedd0fc4ec5d792dffae594f4741724c052209cea65fa356b5cc64848e803` |
| eac4_reanalysis_weather | 884925 | `441f3d811d387b14473587056adf09586738ef6b573ece134f572069950402ec` |
| eac4_additional_single_level | 473688 | `62959cfe669c899ebe9ee1cf4ed8ba7863c1431e108ce6bce41135d8bf125e96` |
| eac4_additional_trace_gases_level60 | 296055 | `151a5d951454132a8a6623d6a7705fd3d7ff859235dc926ff06c3051380a77be` |
| openaq_station_pm25 | 20116 | `a532244698f4cb93819eddbc731589d7dd72565c6781fa8a70c34bcd01957fb7` |
| openaq_station_weather | 162 | `776f2e5c39c42c8b88fd65524e023c87e87ec5600f441a3dd0e963500647d4aa` |
| open_meteo_air_quality_bronze | 1258572 | `d4efd93dcfd5c97fb91e1385ab7cf6354974601f42f2f24b00e2af8571375de1` |
| open_meteo_weather_bronze | 974010 | `61ffa1dc7acba5de9f1689def46cd3e435332f3dc350799ed55ba82bd7bfb652` |
| openaq_measurements_bronze | 1015 | `78bb72d538d642383fbe29ba01e62c98a260e6634fa9feb70e36a9d4bc23caa2` |
| cams_global_analysis_diagnostic | 7128 | `25a746844ba8113d55c2a30774bf65de3d485ea022967d35e93b8f42f1a88798` |
| openaq_cams_eac4_cross_source_diagnostics | 9767 | `18eb5ca1abb7e1ad2c4b967c9ff89d24c68bb20aae8551ad2290d43031701000` |
| openaq_pm25_horizon_feature_snapshot | 14912 | `a1cbaf77b0c9588bd8470cd45bf0b47eed4ce199fc0c5f37b40eaba9b9025ff1` |
| cams_global_forecast_20261110_20261117_v3_forecast_panel | 1664 | `0621f90733ce3d930e8d96cb3c2875b440ce749248eba2ed568fdae8502e4a37` |
| cams_global_forecast_20261118_20261125_v1_forecast_panel | 1664 | `5ffb56b9b56c60b470eec6ada31efb386fb2f8d61bd856753187f51b41a3ba53` |
| capmas_governorate_dimension | 27 | `770edd060b2b90abd0245768976c7ca1f909cf1436bd227646a64f4be0ae05ac` |

## Eligibility and safety decisions

- EAC4 pollutant targets remain retrospective reanalysis labels; EAC4 lagged weather remains research-only because historical issue-time availability is not proven.
- OpenAQ PM2.5 records remain independent station observations but require sensor-level QA, conflict handling, and spatial/temporal qualification before supervised training.
- No OpenAQ PM10 station panel was found in the current v2 observation inventory.
- CAMS Global forecast outputs are retained as forecast-model reference/emulation records, never station labels. The provider run ID and response availability timestamp are not bound to each exact response.
- Open-Meteo raw historical forecast-vintage snapshots are not present in the local staging inventory; no PIT qualification is claimed.
- CAPMAS is a geography dimension, not a measurement source.
- Cross-source OpenAQ/CAMS matched tables are intentionally not used as training labels because station-point vs governorate-area support is not equivalent and existing audit marks them non-PIT/non-ground-truth-equivalent.
- No data is silently interpolated, imputed across source families, or substituted from outside a polygon.

## Non-actions

- No model training or tuning.
- No Databricks/Unity Catalog query or job.
- No Azure mutation or paid compute.
- No model registry, ML Gold, deployment or scheduled inference.
- No Git commit or push.

## Native 3-hourly EAC4 integration addendum

- EAC4 3-hourly PM2.5/PM10 target rows: 315,792.
- EAC4 3-hourly single-level PM1/weather/AOD rows: 1,263,168.
- EAC4 3-hourly model-level-60 trace-gas rows: 789,480.
- Fused research matrix rows: 157,896; columns: 46.
- The matrix uses exact valid_time_utc and governorate grain. PM2.5/PM10 targets remain separately named; PM1, meteorology, AOD and level-60 gases remain distinct features with native units.
- All EAC4 fields remain retrospective modeled reanalysis, not independent ground truth and not PIT operational predictors.
- No training, tuning, cloud action, deployment, registry write, Git commit or push was performed.

| New panel | Rows | SHA-256 |
|---|---:|---|
| eac4_reanalysis_3hourly_targets | 315792 | 079dfe49369f6397ef9d56bc6fa812b54b54a44ddcbb0e68eca77b6f2f18f58c |
| eac4_reanalysis_3hourly_single_level | 1263168 | 1b87a256acb5b8299a4e3f6b10f6f6f9548acd754d5e31e88c9d37bef2bf2f30 |
| eac4_reanalysis_3hourly_trace_gases_level60 | 789480 | 66f9bd81c86f9a25ce94a756192c51c260f8de663ce93647454a585dd930b1b0 |
| eac4_reanalysis_3hourly_fused_research_matrix | 157896 | 9f72d979fe43d42222eb13bd8ecb8e728da103e185782ced3c6bf73d09cc9f50 |

## Validation and source-ingestion caveats

- Final panel registry contains 19 panels. The panel artifacts sum to 6,588,031 rows across different grains and overlapping source representations; this is not a count of unique independent observations.
- The 3-hourly EAC4 fused research matrix has 157,896 rows, 27 governorates and 5,848 distinct UTC timestamps from 2024-01-01 through 2025-12-31. Its PM2.5, PM10, PM1, weather, AOD and model-level-60 trace-gas columns have zero missing values in this cohort and no duplicate governorate/time grain.
- Native 3-hourly auxiliary data is now available with exact valid_time_utc, so it can be aligned correctly for retrospective EAC4 research. The lower-frequency 3-period aggregates remain separately preserved.
- Bronze ingestion audit skipped 22 unreadable Parquet files: 18 Air Quality, 2 Weather and 2 OpenAQ measurement files. All reported the same PyArrow OSError class/message family (repetition-level histogram size mismatch). The exact skipped file paths and errors are retained in panel_manifest.json under source_read_warnings; no unreadable file was silently treated as clean data.
- The Open-Meteo Bronze panels contain 1,258,572 Air Quality variable rows and 974,010 Weather variable rows from readable files. Three Air Quality test/synthetic records are explicitly flagged. Provider run identity, response-bound availability time and units are absent from the captured raw event envelope, so these records are not PIT-qualified training predictors.
- Final panel validation passed for all 19 panel files and checksums. Full unit suite: 466 passed, 13 skipped. Ruff, compileall and git diff --check passed for the maintained build/contract/validation scripts (existing CRLF normalization warnings only).
