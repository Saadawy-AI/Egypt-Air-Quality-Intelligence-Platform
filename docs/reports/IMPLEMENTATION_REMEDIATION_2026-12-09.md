# EAQI Implementation Remediation — 2026-12-09

## Scope and operating constraints

This remediation improves the implemented path from ingestion and Spark processing through Databricks Gold publication, snapshot handoff, Streamlit presentation, and operations monitoring. It does not claim that every external source/provider, cloud workspace, or production-readiness gate is fully verified.

No ADS extraction, ML training, ML DAG unpause, legacy database deletion, Git commit, or Git push was performed. Existing local worktree changes and untracked datasets were preserved. Secrets were not read into output or displayed.

## Implemented changes

### Git hygiene
- Added ignore rules for local processed/reference datasets, diagnostics, remediation backups, crash dumps, replay logs, and root-level temporary audit files.
- This protects local source/reference artifacts from accidental staging; it does not delete them or rewrite Git history.

### Databricks → Airflow → Streamlit snapshot handoff
- Hourly AQI export task now retrieves the successful Databricks notebook task output through the Jobs API.
- AQI snapshot publication validates the manifest status, 27 unique governorates, non-empty hourly series, and source retrieval freshness at export time.
- Monthly CAMS export task now retrieves the successful Databricks notebook output and validates 27 unique ranking rows and 324 fact rows.
- Both DAGs atomically replace the shared snapshot file only after successful validation; failed/truncated/invalid exports leave the last known-good snapshot intact.
- Databricks idempotency tokens now include the Airflow task attempt to avoid retry attempts reattaching to a prior failed run.
- AQI Gold now validates source_batch_ref, extraction_run_ref, envelope version, response SHA-256, and content fingerprint; those lineage fields are retained in the fact table. Conflicting payloads at the same retrieval/grain are rejected. Provider initialization metadata is no longer used as a deduplication tie-breaker.
- Legacy Silver rows without the v1 source envelope are excluded from the operational AQI Gold input and counted in the manifest, rather than allowing them to block a fresh lineage-complete batch.
- Monthly CAMS remains manual because its historical source window is refreshed deliberately. The hourly data pipeline remains scheduled at minute 25 of every hour.

### CAMS Global temporal contract
- Corrected monthly Silver and Gold manifest semantics: provider-native CAMS Global cadence is 10,800 seconds (3 hours), while the API returns requested hourly timestamps at 3,600-second cadence through provider interpolation.
- Added per-grid-cell checks for 8,760 unique hourly timestamps and the expected period boundaries before monthly aggregation.
- Hourly API output must not be described as 8,760 independent native model analyses.

### Operations monitoring
- Collector now requests Docker inspect and one-shot stats, records restart count/CPU/memory when available, detects both container lifecycle and health-check transitions, and prunes status history older than the configured retention window (default 30 days).
- Operations UI now distinguishes fresh/stale/never-sampled telemetry and accurately describes writable notification-preference/test-event functions.
- Notification worker no longer reactivates an intentionally disabled recipient on every poll, applies exponential retry backoff, and HTML-escapes both title and message for HTML-mode Telegram notifications.

### Least privilege and network boundaries
- Snapshot-only Analytics Streamlit no longer receives Airflow Admin credentials or Control API credentials and no longer joins the control-plane/Airflow API networks.
- Operations Streamlit no longer receives Telegram bot credentials or Control API credentials; Telegram delivery secrets remain with the worker.
- Operations Streamlit uses a dedicated Airflow Viewer identity. Viewer authentication and DAG-list access were verified.
- Docker socket proxy is configured read-only for container telemetry; the Control API is moved behind an explicit opt-in Compose profile and is not part of the normal application network.

### Tests and static checks
- Updated Airflow architecture tests to reflect the six current DAG definitions and the hourly cloud pipeline schedule.
- Windows local Spark worker tests are skipped by default because the Windows socket transport crashes intermittently; the supported Linux Docker Spark test runner is the authoritative Spark integration environment.
- Retired local Gold aggregation tests are explicitly skipped because that implementation was removed; current AQI Gold is published in Databricks.
- Ruff rules now recognize Databricks-injected notebook globals and the existing compact audit-script style. Ruff passes.
- Updated architecture decision records with the current split between hourly AQI monitoring Gold and monthly CAMS analytics Gold.

## Verification performed

- Python compileall: passed.
- Docker Compose YAML parse and docker compose config --quiet: passed after remediation.
- Local unit suite: 375 passed, 12 skipped, 1 warning.
- Ruff: All checks passed.
- Airflow DAG import errors: none reported.
- Airflow DAG inventory: six current DAGs parsed; the ML training DAG remains paused. Five old DAG definitions remain paused in metadata and were not deleted.
- Airflow Viewer authentication and GET /api/v2/dags: passed; six current DAGs returned.
- Application containers (Analytics Streamlit, Operations Streamlit, collector, notification worker) were recreated/restarted successfully. Analytics and Operations health endpoints both returned HTTP 200. Airflow API/scheduler, PostgreSQL, Kafka, and Spark services reported healthy.
- Linux Docker Spark integration suite: 20 passed, 5 skipped. The three skipped tests target the retired local Gold aggregation; two require a disposable PostgreSQL registry integration DSN.
- Monthly CAMS DAG run manual__2026-12-09-remediation-v2 completed all three tasks successfully. The local ranking snapshot was atomically refreshed and verified: 27 unique governorates, 324 fact rows, validation passed, native CAMS cadence 10,800 seconds, hourly API output cadence 3,600 seconds.
- Hourly end-to-end DAG run manual__2026-12-09-e2e-remediation: ingestion succeeded with 7/7 OpenAQ messages and 2,592/2,592 Open-Meteo messages published (100% delivery); Bronze and Silver Databricks tasks succeeded. The first AQI Gold attempt correctly rejected 5,666 legacy rows without lineage. The notebook was updated to exclude and count legacy rows while requiring lineage on all published rows; the Airflow retry is pending and must finish before final acceptance.
- Databricks notebook workspace sources were synchronized with the local CAMS Silver, CAMS monthly Gold, and AQI Gold scripts; hashes were checked after import.
- The Airflow export task key and single-task job output behavior were verified against the live Databricks Jobs API. The monthly export task successfully used the single-task fallback and published the snapshot.
- Docker socket proxy read-only GET access to container list, inspect, and one-shot stats was verified. Collector DB samples now contain non-null CPU, memory, and restart metrics; the latest sample is current.
- Analytics and Operations containers were checked to have no Control API credentials; neither receives Telegram secrets. The source-control API container was removed from the running stack and moved to an explicit opt-in Compose profile; Docker socket proxy POST is disabled.
- Snapshot materialization is now live-verified for the monthly product. AQI snapshot publication remains pending the successful AQI Gold retry.

## Explicit remaining gates

1. Live end-to-end confirmation: The manual hourly run has completed ingestion (7 OpenAQ + 2,592 Open-Meteo messages, 100% delivered), Bronze, and Silver. AQI Gold attempt 1 failed closed because legacy Silver rows lacked source-envelope lineage; the notebook now excludes/counts legacy rows and requires lineage for published rows. The Airflow retry and subsequent AQI snapshot export still need to complete.
2. Monthly Gold republish: Completed and verified by manual__2026-12-09-remediation-v2; 27 unique governorates, 324 facts, validation passed, native cadence 10,800 seconds and API cadence 3,600 seconds.
3. Collector runtime telemetry: Verified. Docker list/inspect/stats GET calls work with POST disabled, and non-null CPU/memory/restart samples are being persisted. The collector applies 30-day retention.
4. Canonical DWH identity: Production Silver natural identity still needs an approved source/location/sensor/period contract. The current canonical cross-source DWH schema freeze remains SCHEMA_FREEZE_GO=NO; do not wire the draft Postgres identity registry into the retired OLAP database.
5. Forecast vintage history: Operational Gold remains latest-retrieval-wins. An append-only forecast-vintage history product is not implemented and must be separately designed/approved; provider initialization metadata is not a verified per-response vintage key.
6. Data coverage: Existing historical OpenAQ cohort remains Cairo-only and sparse; CAMS EAC4 and CAMS Global are model/reanalysis products, not regulatory ground truth. Nationwide validation requires co-located regulatory-grade monitors.
7. ML readiness: The approved AQI target contract exists, but available historical vintages do not yet provide adequate seven-day training coverage. ML training remains paused.
8. Legacy PostgreSQL databases: The old airquality and airflow databases remain preserved pending backup/reconciliation. No destructive cleanup was performed.
9. PostgreSQL least privilege: Streamlit Operations, notification worker, and platform collector still share the operations_app DB login. Separate per-service database roles and grants remain a hardening item; no credentials or grants were changed in this step.
10. Airflow metadata cleanup: Five historical DAG definitions remain paused; they were not deleted.
11. Azure production readiness: Private endpoint/VNet/private DNS and Databricks private connectivity gates remain separate from the local LinkedIn-showcase readiness scope.

## Git and data preservation

- No commit or push was created.
- No existing changes were reset or reverted.
- .env remains ignored; no secret values are included in this report.
- Existing raw, processed, reference, diagnostics, and backup artifacts were not deleted.


## Final acceptance addendum - 2026-12-09

### Additional live-path defects found and corrected
- The first post-remediation AQI Gold attempt rejected the new Silver cohort because the Gold validator expected a bare 64-character content hash, while the Open-Meteo Silver contract correctly versions its fingerprint as p2- followed by 64 lowercase hex characters. The Gold validator now accepts the actual versioned contract; the local script and Databricks workspace notebook were hash-verified identical.
- A second live check found that a fresh extraction with unchanged provider values was being removed by Silver stateful deduplication because its state key used only logical record identity plus payload fingerprint. That discarded the new retrieval timestamp and caused the Gold freshness gate to see old data. Silver's state key now also includes source_batch_ref, while preserving the existing single-string checkpoint key schema and restoring the business record_id before writing. Exact retries of the same batch remain idempotent; new retrieval occurrences are retained even when values are unchanged.
- Added regression coverage for the p2 fingerprint contract and for distinct retrieval batches with identical payloads. The Docker Spark suite now includes an executable Spark test for the new state-key behavior.

### Updated verification
- Local test suite after the additional fixes: 382 passed, 12 skipped, 1 warning.
- Linux Docker Spark integration suite after the additional fix: 21 passed, 5 skipped.
- Ruff and Python compileall: passed.
- All Compose configurations (base, local, devtools, Spark test): parsed successfully.
- git diff --check: no whitespace errors; Git only emitted expected autocrlf normalization warnings.
- Analytics and Operations Streamlit AppTests: all five entry points/pages tested with zero exceptions.
- Airflow DAG import errors: none.
- Databricks workspace SHA-256 checks: local AQI Gold and Silver source files match their deployed workspace copies.
- The manual end-to-end run manual__2026-12-09-final-e2e-retrieval-occurrence completed successfully through source ingestion, Bronze, Silver, AQI Gold, and local snapshot export. The scheduled run scheduled__2026-12-09T15:25:00+00:00 also completed successfully through all five tasks.


### Spark Connect worker path correction
- The live Silver retry then exposed a second, independent Spark Connect issue: the notebook configured ADLS paths and dbutils on the driver, but foreachBatch executed in a clean worker process. The module-level write_batch function therefore resolved its output path to the local /opt/project-data fallback and would also have attempted driver-only dbutils filesystem checks.
- Corrected the foreachBatch contract to capture the resolved Silver and quarantine ADLS URIs plus the notification flag in the driver-side closure and pass them as explicit write_batch arguments. Removed worker-side dbutils existence checks; durable output is verified by Spark read-after-write row counts instead. This keeps all remote filesystem setup on the notebook driver and makes the worker function independent of driver-only module globals.
- Added regression assertions for captured paths, captured notification mode, and read-after-write verification. Local implementation and Databricks workspace module SHA-256 values match.
- The failed Databricks Silver attempt was cancelled after confirming it could not succeed with the old worker code. Airflow has the Silver task in retry delay; its retry will replay the uncommitted Bronze batch using the corrected workspace module. Final AQI Gold and snapshot acceptance remains pending that retry.


## Final operational acceptance - 2026-12-09

- Two consecutive end-to-end runs succeeded after the fixes: one manual acceptance run and the next scheduled hourly run. In both runs, ingestion, Bronze, Silver, AQI Gold, and snapshot export finished successfully.
- The successful ingestion batch contained 7 OpenAQ messages and 2,592 Open-Meteo messages. Bronze and Silver completed; the Silver retry reprocessed the uncommitted batch using the corrected Spark Connect-safe foreachBatch callback.
- The local AQI snapshot was atomically refreshed and passed validation. Latest snapshot counts: 1,512 fact/series rows, 56 hourly time-dimension rows, 27 current governorate rows, 864 future forecast rows, 6 category rows, and 1 AQI standard row. The operational future forecast coverage represented by Gold is 32 hourly steps; this is not the approved 7-day ML horizon.
- Both Streamlit health endpoints returned OK. All five Streamlit AppTest entry points completed with zero exceptions after the refreshed snapshot.
- Final code verification: 382 local tests passed, 12 skipped, 1 warning; Linux Docker Spark suite 21 passed, 5 skipped; Ruff and compileall passed; all Compose configurations parsed; Airflow DAG import-error list was empty; git diff --check reported no whitespace errors.
- Databricks AQI Gold and Silver workspace files were SHA-256 verified against their local source files.
- No commit or push was performed. No legacy database was deleted. ML training was not run and the ML DAG remains paused because historical forecast-vintage coverage and the 7-day target source strategy are not ready.
