# EAQI Complete Streamlit & Platform Audit

**Review date:** 11 December 2026  
**Timezone:** Africa/Cairo  
**Scope:** Local repository, running Docker Compose environment, Streamlit application pages, local OLTP telemetry collector, Python/Spark tests, Git state, GitHub CI history, and read-only Azure inventory.  
**Git branch:** `audit/streamlit-platform-hardening-2026-12-11`  
**Tested local revision:** `4803c4c431a55d7eaade5803fe4f7fcf7afaa755`

> This report distinguishes executed checks from inherited project evidence, unverified items, and release blockers. It is not a production-readiness certification.

---

## A. Executive summary

The EAQI application now has a consistent English-language Streamlit interface with a shared navy/teal design system across its analytics, AQI, CAMS, research, and operations experiences. This audit went beyond visual review and checked the running containers, data-backed pages, selectors, output controls, runtime telemetry, Python regression suite, and containerized Spark integration tests.

Several engineering defects were also corrected:
1. The held-out research prediction CSV was consumed by the CAMS research page but was not included in the mandatory model-bundle checksum list.
2. Cross-source analytics and research forecast/model pages repeated file parsing and model loading on page reruns; signature-aware caching now limits that repeated work.
3. The platform collector referenced an undefined `sample` variable while recording container metadata; the code now derives missing-container status from the actual container identity and is covered by unit tests.
4. The GitHub Actions Python job installed an incomplete dependency set. The NOAA decoder requirements file also contained literal backslash-n sequences rather than separate lines, so `eccodes` was not being installed. The dependency files and CI install list were corrected locally.

A research-only daily AQI panel was added to the five-day research page using the already-published daily summary fields. It is explicitly separated from the six-hour/overnight PM2.5 and PM10 concentration forecasts and carries a research-only disclaimer.

**Local verification outcome:**
- Full host Python test suite: **696 passed, 13 skipped, 1 non-blocking warning**.
- Isolated Linux Spark integration suite: **22 passed, 5 skipped**.
- Additional DWH source-label integration test: **1 passed**.
- Main Streamlit entrypoint and pages 01–06: **0 AppTest exceptions on all eight paths**.
- Operations Dashboard: **0 AppTest exceptions**.
- Streamlit and Operations health endpoints: **HTTP 200 / `ok`**.
- Ruff, Streamlit formatting, Python compile, Compose validation, and Git whitespace validation: passed.

The local application is suitable for a technical demonstration of the validated paths. The five-day PM model remains research-only and is not operationally approved. The remote GitHub Actions result inspected during this audit was not green; the local dependency fix has not been pushed or run remotely.

## B. Problems discovered

| Severity | Finding | Impact | Resolution / status |
|---|---|---|---|
| High | `test_predictions.csv` was consumed by the research page but was not a mandatory checksum-bound bundle file. | A changed prediction artifact could be loaded without the bundle validator detecting it. | Fixed; file added to bundle contract and tamper regression test added. |
| High | Platform collector used an undefined `sample` name when serializing container details. | Collector cycle could fail with NameError at insert preparation. | Fixed and unit-tested; rebuilt collector; fresh 15-service telemetry batch verified. |
| High | GitHub CI did not install required research decoder/spatial dependencies. | Full pytest failed during collection on Python 3.12 before tests ran. | Dependency files and workflow updated locally; remote rerun pending because no push/dispatch was made. |
| Medium | Cross-source analytics read multiple CSV/JSON artifacts on each rerun. | Repeated local file I/O and parsing during ordinary filter interaction. | Added 5-minute Streamlit cache with file signature invalidation. |
| Medium | CAMS Global research bundle and forecast frames were repeatedly loaded. | Model loading and integrity checks could recur on unrelated widget changes. | Added signature-aware resource/data caching (5-minute TTL). |
| Medium | Five-day research source data already contained a derived daily AQI field, but the page did not expose it as a clearly labelled product element. | Users could see concentration estimates without the associated research daily summary and its provenance/method semantics. | Added selected-date AQI KPIs and a five-day daily AQI table with strict research-only caveats. |
| Low | Some English governorate names contained leading/trailing spaces. | Inconsistent selector/table labels and unnecessary visual noise. | Added safe whitespace normalization at snapshot presentation boundaries. |
| Low | Previous release information had no single audit report bringing visual, application, runtime, test, and cloud-access boundaries together. | Evidence was distributed across dated technical reports. | This audit report added. |

### Findings that remain open

- No approved operational Forecast Gold snapshot is available in the local Streamlit forecast path. The published forecast page therefore remains fail-closed rather than displaying unapproved numbers.
- Five-day ML point-in-time eligibility and independent station-label gates remain blocked by the existing source evidence. This audit did not alter model eligibility.
- The full PostgreSQL identity-registry integration tests require a disposable database DSN and were skipped.
- Browser-based screenshot/responsive visual testing was not possible with the available host tools: no browser executable or Playwright/Selenium runtime was available. Streamlit AppTest and live HTTP health checks were used instead.
- No before/after latency or memory benchmark was collected. Caching improvements are architectural, not a measured percentage speedup.
- A full software-composition/dependency vulnerability scan (for example, pip-audit) and an exhaustive secret-history scan were not available in the environment.

## C. Fixes implemented

### 1. Research artifact integrity

**Files**
- `streamlit/research_forecast.py`
- `testing/unit/streamlit/test_research_forecast.py`

Added `test_predictions.csv` to the required bundle artifact list. Added a test fixture that builds a valid artifact manifest, verifies it, then changes the held-out predictions file without changing its size and expects the bundle validator to reject the SHA-256 mismatch.

### 2. Signature-aware caching

**Files**
- `streamlit/pages/03_Cross_Source_Analytics.py`
- `streamlit/pages/04_CAMS_Global_Forecast_Research.py`
- `streamlit/pages/06_AI_Five_Day_Research_Forecast.py`

The cross-source page now caches its validated artifact bundle for five minutes; file names, sizes, and modification timestamps participate in the cache key. The CAMS research page caches validated model assets and model objects using a resource cache and a bundle/source signature. The five-day research page caches its validated daily and period datasets using the manifest, checksum-sidecar, and CSV file signatures. Replacing a published artifact changes the signature and invalidates the cache key.

### 3. Data-label normalization

**Files**
- `streamlit/app.py`
- `streamlit/pages/01_AQI_Monitoring.py`
- `streamlit/pages/02_CAMS_EAC4_Reanalysis.py`
- `streamlit/pages/05_AI_Air_Quality_Forecast.py`
- `streamlit/pages/06_AI_Five_Day_Research_Forecast.py`

English governorate labels are stripped of extraneous whitespace before display. Forecast dimensions prefer English names and avoid falling back to Arabic presentation labels.

### 4. Daily AQI research panel

**File**
- `streamlit/pages/06_AI_Five_Day_Research_Forecast.py`

The page now displays the daily summary's:
- research 24-hour AQI;
- research AQI category;
- dominant pollutant;
- five-day AQI/method table.

This is calculated from the already-present daily summary artifact and its stored `AQI_method` field. The six-hour and overnight period averages for PM2.5 and PM10 remain separate concentration forecasts and are not converted into AQI. The text explicitly states that this is a US EPA 2024-breakpoint research derivation, not an official Egyptian AQI, live regulatory reading, or health advisory.

### 5. Platform collector runtime repair

**Files**
- `monitoring/notifications/platform_collector.py`
- `testing/unit/monitoring/test_platform_collector.py`

Replaced the undefined `sample` reference with a small metadata helper. Missing-container detection now comes from the absence of a container ID, and resource availability is based on CPU/memory sample values. Added three tests covering absent containers, missing resource samples, and present container/resource details.

The collector image was rebuilt and its service recreated. A read-only OLTP query found a subsequent complete batch of 15 registered services. All 15 had running state; several reported `unknown` health because those containers have no Docker healthcheck, not because they were marked unhealthy.

### 6. CI dependency correction

**Files**
- `requirements-noaa-gfs.txt`
- `requirements-research.txt` (new)
- `.github/workflows/ci.yml`

The NOAA requirements file had been stored as one line containing literal `\n` sequences. It is now a conventional two-line requirements file with `eccodes==2.50.1`.

Added a separate research dependency set:
- `duckdb==1.4.0`
- `xarray==2025.4.0`
- `shapely==2.2.0`

The GitHub Actions Python job now installs both this research dependency file and the corrected NOAA decoder dependency file. Both were added to the pip cache dependency paths. CI keeps Streamlit pinned to the same version used by the local application image.

**Remote CI status:** the historical run inspected (run ID `48665782470`) had successful Compose validation and Ruff lint, a cancelled Python 3.11 job, and a Python 3.12 collection failure caused by the absent packages listed above. The local workflow/dependency changes have not been published, so there is no evidence yet that GitHub Actions is green after the correction.

## D. UI/UX and product improvements

The shared visual system in `streamlit/ui.py` is used by the main dashboard and page set. The previous English-only pass is verified again by an Arabic-script scan of `streamlit/**/*.py`: **zero Arabic-script matches**.

The current design includes:
- shared navy/teal brand identity and EAQI sidebar;
- compact application topbar;
- consistent typography and section hierarchy;
- common spacing, KPI-card, table, alert, tab, expander, and button styling;
- responsive layout rules for narrower viewports;
- no required external font download.

### Verified page inventory

| Streamlit entrypoint/page | AppTest exceptions | Metrics | Selectors | Dataframes | Download controls |
|---|---:|---:|---:|---:|---:|
| Main `Analysis_Dashboard.py` | 0 | 3 | 0 | 1 | 0 |
| Governorate ranking `app.py` | 0 | 3 | 0 | 1 | 0 |
| 01 AQI Monitoring | 0 | 8 | 1 | 2 | 0 |
| 02 CAMS EAC4 Reanalysis | 0 | 18 | 4 | 9 | 0 |
| 03 Cross-Source Analytics | 0 | 8 | 1 | 3 | 0 |
| 04 CAMS Global Forecast Research | 0 | 9 | 4 | 4 | 0 |
| 05 AI Air Quality Forecast | 0 | 0 | 0 | 1 | 0 |
| 06 Five-Day Research Forecast | 0 | 9 | 3 | 3 | 3 |
| Separate Platform Operations | 0 | 19 | 0 | — | — |

The 05 page produced the expected empty/blocked state because no approved Forecast Gold snapshot was present in its configured path. The page did not fabricate a prediction.

### Interaction checks

AppTest changed filters and re-ran the following pages without exceptions:
- AQI Monitoring: selected Suez.
- CAMS EAC4: changed map date, map period, governorate, and detail period.
- Cross-Source Analytics: selected Suez.
- CAMS Global Research: selected an initialization cycle, governorate, and 24-hour analysis horizons.
- Five-Day Research: selected Suez, 15 December 2026, Evening/Night.

The Five-Day Research page rendered all three download controls and the daily AQI panel. Download-button presence was inspected; a real browser download-and-open workflow was not executed.

## E. Performance

Code-level performance changes were made through caching:
- cross-source artifact bundle: cached for 300 seconds with source-file signature invalidation;
- CAMS research assets/models: cached as resources for 300 seconds with source/model signature invalidation;
- daily and period forecast batch: cached for 300 seconds with data and checksum-sidecar signatures.

No benchmark harness or before/after latency/memory measurement was run. Therefore no numeric speedup or memory reduction is claimed.

## F. Testing results

### Host Python and static checks

| Check | Result |
|---|---|
| `python -m pytest -q` | **696 passed, 13 skipped** |
| Ruff lint (`ruff check .`) | Passed |
| Ruff formatting check (`ruff format --check streamlit/`) | Passed |
| Python compile check | Passed |
| Docker Compose config validation | Passed |
| `git diff --check` | Passed |
| Arabic UI text scan | 0 matches |

The single warning in the full host suite was a non-blocking Joblib warning: Windows physical-core discovery failed (WinError 2), so Joblib used the logical CPU count.

Skipped host tests include Spark integration tests that are intended for the Linux Spark runtime and PostgreSQL identity-registry integration tests requiring `EAQI_IDENTITY_REGISTRY_TEST_DSN` pointed at a disposable isolated database.

### Linux Spark integration

The isolated `docker-compose.spark-test.yml` runtime ran:
- **22 passed, 5 skipped** for `testing/unit/spark_jobs`;
- **1 passed** for the additional DWH source-label conflict integration test.

The five skips are three retired legacy Gold tests and two PostgreSQL registry integration cases that require a disposable registry DSN.

### Live application / service health

- Main Streamlit: `http://127.0.0.1:18501/_stcore/health` → HTTP 200 / `ok`.
- Operations Streamlit: `http://127.0.0.1:18502/_stcore/health` → HTTP 200 / `ok`.
- Streamlit and Operations containers: running.
- Platform collector: running and producing OLTP status batches.
- Airflow API Server: healthy.
- Airflow Scheduler: healthy.
- Spark Bronze: healthy.

These are local Docker/runtime observations. They do not certify cloud job success, cloud data freshness, browser rendering on all devices, or production availability.

## G. Infrastructure and integrations

### Azure

- Azure CLI was installed and authenticated in the active subscription context; account state was `Enabled`.
- A read-only Azure resource inventory returned the EAQI storage, Databricks workspace/access connectors, networking, Event Hubs, and Key Vault resources.
- No Azure resource was modified, created, deleted, or resized.

### Databricks

- Databricks CLI was not discoverable on the current host PATH during this audit, and no Databricks-specific connector tools were available.
- Existing dated evidence in the repository records the latest authenticated read-only Workspace/Unity Catalog audit from 10–11 December. It recorded 21 Jobs, no active runs at that inspection, paused incremental Bronze/Silver schedules, stopped warehouse/terminated clusters, and the attached Unity Catalog metastore/default catalog.
- This audit did not start a SQL Warehouse or cluster, run a Job, submit SQL, change catalog/permissions, or write to ADLS/Delta.
- The previously recorded regional default-compute/quota warning remains unresolved.

### GitHub

- Repository and commit history were inspected using the GitHub connector.
- The previously completed workflow run ID `48665782470` was examined at job/log level; it revealed the missing Python dependencies on Python 3.12.
- CI dependency fixes are local-only; no PR, push, or remote workflow dispatch was made. Remote CI must be rerun after the owner chooses to publish this branch.

## H. Security and reliability

- `.env` and `.env.*` (other than `.env.example`) are ignored by Git; the local secret files were not opened or displayed.
- `git ls-files .env .env.*` returned only the tracked example file.
- A limited high-confidence pattern scan over tracked/unignored source files found zero likely credential matches. This is a regex scan, not a full secret-history proof.
- No secret values were printed in the audit report.
- No full vulnerability/SBOM scan was performed because `pip-audit` was unavailable.
- The Docker socket collector continues to use the existing restricted socket proxy; this audit did not broaden its API access.
- No SQL/OLTP write was used for the collector verification query; the query was executed inside a read-only transaction.

## I. Remaining issues and unverified items

1. **Production ML release:** no verified point-in-time provider-vintage cohort and no independent qualified station-label cohort; five-day PM forecast remains research-only.
2. **Forecast Gold snapshot:** not present in the local published forecast consumer path; the operational forecast page correctly blocks its values.
3. **Remote GitHub CI:** historical Python 3.12 job failed collection; local dependency fixes are not yet verified on GitHub Actions.
4. **Registry integration:** PostgreSQL registry integration tests need a dedicated disposable test DB DSN.
5. **Browser-level QA:** no interactive browser or screenshot capture tool was available, so layout screenshots, responsive viewport rendering, and real download interactions remain unverified.
6. **Performance measurement:** no controlled before/after timing or memory benchmark.
7. **Security supply chain:** no pip-audit or equivalent dependency vulnerability scan, and no full historical Git secret scan.
8. **Databricks live inspection:** no fresh CLI-level metadata inspection was run in this continuation because the CLI executable was unavailable on PATH. The prior dated read-only report remains the evidence source for the current Workspace inventory.
9. **Cloud quota:** the Databricks regional compute quota/default-size warning remains unresolved.
10. **Source semantics:** research-derived daily AQI is based on a US EPA 24-hour breakpoint implementation in the research artifact; it is not an official Egyptian regulatory index and is not a public-health advisory.

## J. Screenshots and evidence

No screenshots are included because there was no available graphical browser/screenshot facility on the connected host. Evidence used instead:
- Streamlit AppTest element inventory and zero-exception results;
- changed-filter AppTest reruns;
- live Streamlit health endpoints;
- local Docker Compose status;
- read-only OLTP telemetry query;
- host pytest/Ruff/compile/Compose results;
- isolated Linux Spark integration results;
- read-only Azure inventory;
- GitHub workflow job and error log inspection.

This is explicitly a substitute evidence set, not a claim that the application was manually clicked in a browser.

## K. Files changed or added during the audit

### Direct changes made in this audit
- `streamlit/research_forecast.py`
- `streamlit/pages/03_Cross_Source_Analytics.py`
- `streamlit/pages/04_CAMS_Global_Forecast_Research.py`
- `streamlit/pages/06_AI_Five_Day_Research_Forecast.py`
- `streamlit/app.py`
- `streamlit/pages/01_AQI_Monitoring.py`
- `streamlit/pages/02_CAMS_EAC4_Reanalysis.py`
- `streamlit/pages/05_AI_Air_Quality_Forecast.py`
- `monitoring/notifications/platform_collector.py`
- `testing/unit/streamlit/test_research_forecast.py`
- `testing/unit/monitoring/test_platform_collector.py` (new)
- `requirements-noaa-gfs.txt`
- `requirements-research.txt` (new)
- `.github/workflows/ci.yml`
- `README.md`
- `docs/reports/EAQI_COMPLETE_STREAMLIT_PLATFORM_AUDIT_2026-12-11.md` (this report)

### Existing pending work preserved, not attributed solely to this audit
The work tree already contained extensive uncommitted EAQI implementation and documentation changes from earlier work, including shared Streamlit branding, previous ingestion/archive changes, the Operations dashboard, migrations, and prior project reports. Those files were retained without reset or cleanup. The complete current state can be reviewed with:
`git status --short`.

No files were deleted as part of this audit other than temporary one-off local patch scripts after their execution.

## L. Run and deployment instructions

From the Windows project directory:

```cmd
docker compose config --quiet
docker compose up -d --build streamlit streamlit-operations platform-collector
docker compose ps
```

Open:
- Main analytics dashboard: [http://localhost:18501](http://localhost:18501)
- Operations dashboard: [http://localhost:18502](http://localhost:18502)

For the Python and Spark test commands, see the updated [README Testing and Validation section](../../README.md#testing-and-validation).

### Git and deployment boundary

- Active branch: `audit/streamlit-platform-hardening-2026-12-11`.
- Local branch is three commits ahead of `origin/main` and tracks its dedicated remote audit branch.
- No Git staging, commit, push, PR, merge, or main-branch update was made.
- No Azure, Event Hubs, ADLS, Databricks, Unity Catalog, or paid cloud-resource write/start operation was performed.
- No production release was published.

---

## M. Follow-up: CAMS EAC4 multi-year interactive map (11 Dec 2026)

The Interactive Governorate PM2.5 Map now supports Year → Month → Day selection across all calendar months in 2024 and 2025. It uses a separate research-stage extension assembled from the source yearwide CAMS EAC4 PM2.5 reaggregations:

- Output: `data/analytics/cams_eac4_map_research_2024_2025.csv` (157,896 rows; 731 dates; 27 governorates).
- Provenance: `data/analytics/cams_eac4_map_research_2024_2025_manifest.json`.
- Rebuild: `python scripts/prepare_cams_eac4_research_map.py`.
- App source: `streamlit/pages/02_CAMS_EAC4_Reanalysis.py`.

The map labels this extension as research-only and explicitly retains January 2024 validated Gold for Governorate Deep Dive, Monthly Gold and EDA. The source manifests mark both annual cohorts as research staging, not Bronze/Gold/production. The 2024 source manifest declares 2,920 native timestamps while its leap-corrected yearwide CSV contains 2,928 unique timestamps; this discrepancy is included in the output manifest and must be reconciled before any Gold promotion. The annual period audits also show 27 incomplete evening/night groups at each year-end.

Validation: Streamlit AppTest completed with zero exceptions; tested switching to 2024 → February → 29 February 2024. The map page formatting, Ruff lint, and Python compilation checks passed. The generated analytics CSV is under the repository's ignored `data/analytics/` directory, so it remains a local runtime artifact unless an explicit data-distribution strategy is chosen.

## Final status

**Local demonstration status: READY WITH BOUNDARIES.** The local Streamlit pages, operations dashboard, selected filter journeys, download controls, collector runtime, and the tested Python/Spark suites passed the evidence listed above.

**Production forecast status: NOT READY.** The research model's point-in-time and independent-label gates remain blocked, and no approved Forecast Gold snapshot is available.

**Remote CI status: NOT YET VERIFIED AFTER THE FIX.** The dependency root cause was corrected in the local branch, but GitHub Actions has not been rerun against these local changes.

The dashboard can be demonstrated as an English-language analytics/research/operations application, provided its research-only ML limitations and the unavailable production forecast are disclosed.
