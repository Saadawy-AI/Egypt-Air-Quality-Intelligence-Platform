# AQI Gold Monitoring Product

## Status and scope

The project has a separate hourly AQI monitoring product in addition to the approved monthly PM2.5 Analytics Star Schema. The AQI product does not change the monthly PM2.5 fact grain or mix AQI index points with pollutant concentrations.

- Provider: Open-Meteo Air Quality API.
- Model/domain: CAMS Global (cams_global).
- Geography: 27 Egyptian governorates.
- Source cadence: hourly.
- Requested horizon: 2 days.
- Source type: model output, not ground-station observations.
- Current Gold job: 1002054200749385 (Databricks Serverless); latest successful run 196223990956427, task run 564801312882334.
- Snapshot export job: 720727514352538 (Databricks Serverless); latest successful run 608261662363390, task run 1013156527151027.
- Fresh source ingestion task succeeded: 7 OpenAQ records and 2,592 Open-Meteo records published to Event Hubs, with zero rejected or failed records.
- Bronze job 958782656785206 succeeded (run 520255731820365, task run 1094244216012393); Silver job 68058165618266 succeeded (run 310190988594555, task run 80583423466536).
- Bronze offset audit found 7,790 rows and zero duplicate Kafka positions. Silver source audit found 2,426 AQI records across all 27 governorates; all six AQI sub-index fields were numeric for the audited rows.
- Gold root: abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/monitoring/aqi/v1
- Unity Catalog: eaqi_databricks_workspace.default.

## AQI measures

The ingestion client requests the provider-supplied overall US AQI and six pollutant-specific sub-indices:

| Field | Meaning |
|---|---|
| us_aqi | Overall US AQI |
| us_aqi_pm2_5 | PM2.5 sub-index |
| us_aqi_pm10 | PM10 sub-index |
| us_aqi_nitrogen_dioxide | NO2 sub-index |
| us_aqi_carbon_monoxide | CO sub-index |
| us_aqi_ozone | O3 sub-index |
| us_aqi_sulphur_dioxide | SO2 sub-index |

Do not calculate AQI from instantaneous concentrations. The provider's AQI calculation uses pollutant-specific averaging periods and breakpoint methodology. Preserve the supplied index and its provenance. AQI points have no concentration unit.

## Source-to-Gold lineage

1. Python ingestion requests all seven AQI variables for every governorate from CAMS Global.
2. Normalization emits one hourly record per governorate/timestamp, with aqi_payload_version=1 and provider/model metadata.
3. Existing Kafka air-quality topic transports the records.
4. Bronze retains raw source records; Silver validates numeric values, timestamps, provenance and deduplicates model vintages.
5. The Databricks Serverless PySpark notebook 04_Big_Data_Processing/Gold/AQI/publish_governorate_aqi_gold.py reads Silver Delta and publishes the independent AQI Gold model.
6. The export notebook 08_Analytics/AQI_Analytics/export_governorate_aqi_snapshot.py produces the validated Streamlit consumer snapshot.
7. scripts/refresh_aqi_snapshot.py runs the Databricks export job and atomically replaces data/analytics/aqi_snapshot.json.
8. Streamlit page 09_Consumption/Streamlit/pages/01_AQI_Monitoring.py presents the latest common model hour, governorate ranking, pollutant sub-indices and hourly series.

The latest Silver source audit found 2,426 hourly AQI records across all 27 governorates, with all seven AQI measures numeric. The Gold publisher deduplicates those retained Silver variants to 1,296 unique governorate × event-hour grains (27 × 48). This confirms the source fields reached Silver; it does not by itself prove continuous scheduling.

## Latest Cloud publication validation

The successful Databricks Serverless Gold run published:
- 1,296 hourly fact rows (27 governorates × 48 event hours).
- 48 rows in dim_aqi_time.
- 1 US AQI standard row and 6 category rows.
- 27 current snapshot rows at one common Cairo model hour.
- 729 forecast rows (27 governorates × 27 future event hours in the inspected source window).
- All 27 current governorate rows had all six pollutant sub-indices.
- No duplicate fact grains.

The exported local snapshot passed its consumer checks: 27 unique governorates, 1,296 hourly series rows, and validation_status=passed. The oldest of the 27 governorate-latest retrievals was 2026-12-08 22:25:17 Africa/Cairo (22.05 minutes old at export); the newest was 22:25:31, a 0.22-minute retrieval spread. The latest common model hour was 2026-12-08 22:00 Africa/Cairo. The Streamlit AQI page AppTest completed with zero exceptions, zero stale-data warnings, one freshness success indicator, eight metrics, and two dataframes; the live Streamlit health endpoint returned HTTP 200.

## AQI Star Schema

The AQI monitoring product is isolated from the monthly PM2.5 Analytics schema.

### Dimensions

- dim_aqi_time: one row per unique UTC event instant, with Cairo date/hour and reporting timezone.
- dim_aqi_standard: US_EPA_AQI standard reference and provider/methodology caveat.
- dim_aqi_category: six official category bands and English/Arabic labels.
- dim_governorate: reused from the approved monthly Analytics geography dimension.
- dim_data_source: reused from the approved monthly Analytics source dimension.

### Fact

fact_governorate_aqi_hourly

Grain:
Event instant × Governorate × Source × AQI standard.

Measures:
- overall_aqi;
- aqi_pm25, aqi_pm10, aqi_no2, aqi_co, aqi_o3, aqi_so2;
- dominant_pollutant_code and dominant_pollutant_subindex;
- valid_subindex_count, is_complete, quality_status, quality_flags.

Lineage/time:
- event_time_utc and event_time_cairo;
- retrieved_at_utc and retrieved_at_cairo;
- provider model/run metadata and binding-status caveat;
- is_forecast and calculation_method_version.

Logical unique key:
event_time_utc + governorate_key + source_key + standard_key.

### Published consumer views

- vw_governorate_aqi_current: one common latest complete model hour across all 27 governorates, ranked by overall AQI.
- vw_governorate_aqi_forecast_48h: forecast rows after the current common model hour, up to 48 hours.

The current view intentionally uses the same event timestamp for all governorates. This prevents a ranking from comparing different model hours. The product does not publish an arithmetic national AQI: averaging governorate AQI indices is not a valid national AQI calculation.

## Official category bands

| AQI range | Official category | Arabic display |
|---:|---|---|
| 0–50 | Good | جيدة |
| 51–100 | Moderate | متوسطة |
| 101–150 | Unhealthy for Sensitive Groups | غير صحية للفئات الحساسة |
| 151–200 | Unhealthy | غير صحية |
| 201–300 | Very Unhealthy | غير صحية جدًا |
| 301+ | Hazardous | خطرة |

These category labels classify the provider-supplied overall US AQI. The pollutant with the highest sub-index is shown as the dominant AQI contributor; it is not a substitute for comparing pollutant concentrations.

## Timezone contract

Africa/Cairo is the project's sole reporting and operational timezone. All dashboard timestamps, retrieval times, current model hours, forecast labels, and publication times are Cairo-local. UTC is retained only as the canonical absolute event-time representation and for source lineage. See TIMEZONE_POLICY.md.

## Data quality rules

- Missing AQI is null, never zero.
- Overall AQI must be finite and non-negative.
- Each sub-index must be finite and non-negative when present.
- Current snapshot eligibility requires all six sub-indices for each of the 27 governorates.
- Duplicate model vintages at the same grain are resolved deterministically by latest retrieval time, then provider run metadata.
- Gold reads only the latest three Cairo ingestion dates and fails closed when the oldest of the 27 governorate retrievals is older than 180 minutes; the retrieval spread is also recorded.
- The published operational window is bounded to up to 24 hours of history and 48 hours of forecast, preventing append-only Silver from growing the AQI fact indefinitely.
- A complete current snapshot must contain exactly one row for each of 27 governorates at one common event timestamp.
- The latest global model metadata endpoint is not bound to every individual hourly response. Preserve and disclose this limitation.
- Snapshot export fails closed unless the Gold manifest contains a source retrieval age no greater than 180 minutes; an old manifest left behind by a failed publisher run cannot be exported as fresh data.
- Model-derived output must never be described as regulatory station data or certified live observation.

## Refresh procedure

After the AQI Gold publisher and snapshot-export job have been created:

1. Run the AQI Gold Serverless job after fresh Silver ingestion.
2. Run scripts/refresh_aqi_snapshot.py with DATABRICKS_AQI_EXPORT_JOB_ID configured.
3. Verify data/analytics/aqi_snapshot.json contains 27 current rows and a non-empty hourly series.
4. Restart/reload Streamlit if required; the page cache expires after five minutes.

The AQI Gold publisher is currently a manually triggered job. The Airflow ingestion task can publish to Event Hubs, but Airflow-to-Databricks Jobs API authentication is not configured yet; the local Databricks CLI profile is authenticated and can run cloud jobs manually. Bronze/Silver schedules remain paused. Do not claim continuous freshness until the service-principal credentials are configured, the Airflow DAG is chained through Bronze/Silver/AQI Gold/export, and the recurring schedule is explicitly enabled.
