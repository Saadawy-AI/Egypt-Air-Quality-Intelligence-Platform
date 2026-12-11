# Egypt National Air-Quality Reference Data Acquisition Research — 2026-12-10

## Executive decision

A much stronger independent-station candidate exists than the current sparse OpenAQ coverage: Egypt's National Ambient Air Quality Monitoring Network, described on the Center of Hazard Mitigation, Environmental Studies and Research (CHMESR / Cairo University) website as an EEAA-associated network. Its technical overview describes continuous PM2.5, PM10 and meteorological measurements, 24/7 telemetry, and 15-minute readings. The public pages expose data-request routes and the EEAA portal publishes monthly air-quality reports.

**Decision: pursue formal access to the network's station-level observations and QA metadata before any further label training. No request has been sent, no data downloaded and no source has been ingested.**

## What the official sources currently say

### CHMESR technical overview

The CHMESR technical overview says the national network was established in 1999 with EEAA and DANIDA, later expanded with JICA, and is technically/operationally managed by CHMESR at Cairo University. It describes:
- 116 telemetry stations across 27 governorates.
- 24/7 monitoring with readings every 15 minutes.
- PM2.5, PM10, SO2, NOx, CO, O3 and local meteorological parameters.
- Fine-particle diagnostics using Beta Attenuation, with periodic gravimetric sampling.
- An accreditation reference to ISO 17025.

Source: https://chmesr.gov.eg/page/air?lang=en

### Published station directory — different scope/count

CHMESR's public air-quality station directory exposes 13 named ambient-air stations across 8 governorates, reporting 11 of the 13 as active. The listed PM2.5 sites include locations in Cairo, Qalyubia, Giza, Alexandria, Suez, Port Said and Assiut, with a background site in Aswan. The directory also publishes station IDs such as AQ-CAI-01, AQ-QLY-01, AQ-GIZ-01, AQ-SUZ-01 and AQ-ASW-01.

Source: https://chmesr.gov.eg/air-quality-network

### Additional CHMESR activity page — mixed network count

A separate activity page describes 58 published monitoring stations across 20 governorates, but breaks this total into 13 ambient-air stations and 45 environmental-noise stations. This appears to be a broader count covering more than the air network.

Source: https://chmesr.gov.eg/web/public/page/activity?lang=ar

### EEAA research-report portal

EEAA's official Environmental Monitoring Reports page lists monthly air-quality reports, including December 2025, November 2025 and October 2025 in the retrieved page. Download requires registration or login. The portal asks scientific/research users to send the final thesis, report or paper to eeaa@moenv.gov.eg and directs enquiries to that address.

Source: https://www.eeaa.gov.eg/QualityReport/Index

### Contact routes

- CHMESR general/data enquiries: info@chmesr.gov.eg.
- CHMESR published telephone: +20 2 35728232.
- CHMESR contact page lists Sunday–Thursday, 09:00–15:30 as business hours.
- EEAA report / research enquiries: eeaa@moenv.gov.eg.

Sources:
- https://www.chmesr.gov.eg/contact
- https://www.eeaa.gov.eg/QualityReport/Index

## Material discrepancy to resolve before relying on network coverage

The same CHMESR web presence currently presents:
1. a technical overview of 116 air-monitoring stations across 27 governorates;
2. a public air-quality directory with 13 listed ambient-air stations across 8 governorates (11/13 shown active); and
3. an activity page with 58 combined monitoring stations across 20 governorates, explicitly including 13 air stations and 45 noise stations.

These numbers should not be combined or interpreted as equivalent inventories. The public directory may be a published subset, the technical overview may refer to a wider operating network, and the 58-station number includes noise monitoring. The current accessible evidence does not establish which station inventory and time period apply to the raw PM2.5/PM10 data available for academic reuse.

**Required clarification from CHMESR/EEAA:** request the current authoritative ambient-air station inventory, its as-of date, station active/retired history, and a reconciliation of the 116 vs 13 figures (separating air stations from noise stations).

## Data package required for EAQI

Ask for a research-use extract with the following minimum scope:

| Data item | Required fields / evidence | Why EAQI needs it |
|---|---|---|
| PM observations | PM2.5 and PM10; raw numeric value; units; station ID; valid timestamp; original averaging period; quality/validation flags; missing/suspect flags | Independent observed labels, separately per pollutant |
| Temporal resolution | Native 15-minute records where available, plus any hourly/daily aggregates and exact aggregation method | Preserve high-frequency evidence and compute comparable 1-hour/24-hour series without guessing |
| Station catalogue | Stable station ID; latitude/longitude in original axis order; coordinate reference system; governorate; site type (industrial/traffic/urban/background); commissioning and decommission dates; active status | Valid station identity, temporal deployment boundaries and correct spatial joins |
| Instrument metadata | Instrument make/model, measurement method, measurement range, firmware/configuration if applicable, declared reporting/averaging interval | Interpret what the recorded variable represents |
| QA / calibration | Calibration certificates or equivalent reference checks; calibration and maintenance dates; data-validation SOP; QA/QC flags and acceptance rules; audit trail for corrected/rejected values | Determine whether individual samples are fit for station-point research validation |
| Coverage / uptime | Expected samples per station/pollutant/time interval; actual valid counts; completeness/uptime; outage log | Quantify temporal representativeness and avoid fabricating missing measurements |
| Provenance / revisions | Extract timestamp, data-generation timestamp, version/revision ID, update history, source endpoint/export identifier, checksums if available | Preserve immutable source vintages and distinguish event time from publication/retrieval time |
| Reuse / governance | Written research-use permission, attribution requirements, redistribution rules, derivative-publication terms, privacy/security requirements | Ensure lawful and approved use in code, dashboards, reports and any publication |

### Requested historical window

Preferred: 2023-01-01 through the latest available date, for all stations and both PM2.5 and PM10. A shorter window can still be useful, but it should include at least two full seasonal cycles and explicit station deployment dates.

Do not ask the provider only for AQI values. Request pollutant-level concentrations and the underlying validity/quality metadata.

## Proposed qualification pipeline after access is granted

1. **Intake:** save provider delivery unchanged under a new research staging cohort. Hash every original file and retain delivery metadata and licence/approval evidence.
2. **Schema and units:** validate station identifiers, units, time zones, pollutant codes, interval semantics and missing/quality flags. Preserve original timestamp and raw value.
3. **Station history:** join to station deployment metadata by stable station ID and valid-time interval. Do not apply current station coordinates retrospectively when a site moved.
4. **QA qualification:** maintain accepted, suspect, invalid, and unknown statuses based on provider-supplied criteria. Do not invent calibration passes.
5. **Temporal qualification:** calculate native cadence, coverage, outages, duplicated timestamps and within-station conflicts. Never interpolate to manufacture ground-truth labels.
6. **Spatial qualification:** retain station-point support. A station-point value is not a governorate-area mean; any area-level comparison requires a separate representativeness design.
7. **Independent matching:** compare station PM2.5/PM10 against CAMS/Open-Meteo model output at the same station location and compatible time/averaging interval, without feeding the station observation into its own predictors.
8. **Research approval:** freeze a cohort manifest and SHA-256 hashes; obtain explicit owner approval of the exact cohort before training or evaluation.
9. **Validation:** reserve chronological test periods and report performance by station, governorate, site class, pollutant and season. Keep PM2.5 and PM10 separate.

## Current project impact

- Current OpenAQ PM2.5 coverage remains Cairo-concentrated and cannot validate the national model independently.
- Current OpenAQ inventory has no PM10 sensors.
- The national network is a plausible high-value source for both PM2.5 and PM10, but raw access, station inventory, QA metadata, calibration evidence and reuse permission have not been verified.
- The existing OpenAQ station-label gate remains fail-closed: 0 eligible station-point research labels, 0 governorate-area labels and 0 operational PIT predictors.
- No additional training is authorized or recommended until the official observed dataset is obtained, qualified and separately approved.

## No-actions

No email, contact form, data request, login, download, API call, Kafka publication, cloud job, model training or external data transfer was performed in this research step.


## Verification update — official network counts and actual data-access routes (10 Dec 2026)

A newer official-source comparison uncovered a more important inventory discrepancy than the previously noted 116-vs-13 public directory difference.

### Current official counts are not consistent

| Source | Published figure | What it appears to describe | Interpretation |
|---|---:|---|---|
| EEAA network description | 120 stations | 20 industrial + 63 residential/urban + 11 traffic + 2 reference + 22 mixed-activity + 2 mobile; regional breakdown sums to 120 | Official EEAA network count; page has no clear as-of date on the retrieved content |
| CHMESR network overview | 116 stations | 24/7 telemetry network, 15-minute transmission, PM2.5/PM10 and other criteria pollutants, 27 governorates | Current operator description; page itself was crawled in December 2026 |
| CHMESR administrative page | 116 air + 49 noise | National air telemetry and separate environmental-noise network | Supports the distinction between air and noise networks |
| CHMESR director profile/photo caption | 121 stations | Caption of a network presentation | May be an expansion / snapshot figure; not a station inventory |
| CHMESR public air-station directory | 13 named stations in 8 governorates, 11/13 shown active | Publicly listed locations and pollutant coverage | Treat as the published directory only, not proof that the full network has 13 sites |

The earlier figure of 58 combined stations could not be corroborated in the currently retrieved official pages and is not used in this updated assessment.

Sources:
- EEAA network station classification and geographic breakdown: https://www.eeaa.gov.eg/Topics/77/25/40/Details
- CHMESR 116-station technical overview: https://chmesr.gov.eg/air?lang=en
- CHMESR administration page (116 air / 49 noise): https://www.chmesr.gov.eg/web/public/page/admin
- CHMESR director profile with 121-station caption: https://chmesr.gov.eg/page/director
- CHMESR public directory: https://chmesr.gov.eg/air-quality-network

**Required clarification:** ask the data custodian for the authoritative station register with an as_of_date, stable station IDs, active/inactive status, station class, exact coordinates, deployment intervals and an explicit reconciliation of 116 vs 120 vs 121. Do not take any public count as a valid training-cohort station count.

### EEAA report portal — correction to the earlier assumption

The current retrieved EEAA Environmental Monitoring Reports index shows a 2026 guide for continuous water-quality monitoring stations and first/second-quarter 2026 environmental-noise reports. It requires account registration/login for file downloads and asks research users to email the final thesis/report/paper to eeaa@moenv.gov.eg.

The current index result does **not** establish that recent station-level PM2.5/PM10 time series are openly downloadable there. Therefore, the earlier statement that current monthly air-quality datasets were visible in the portal is not verified by this latest retrieval; do not rely on it as evidence of data availability.

Sources:
- https://www.eeaa.gov.eg/QualityReport/Index
- https://www.eeaa.gov.eg/Login/SignUp
- https://www.eeaa.gov.eg/Login/1/Login

### CHMESR access workflow

The CHMESR ambient-air network page exposes “Request Data” / “Request Monitoring Report” calls to action. Its contact page exposes a message form with full name, email, subject and message (maximum 5,000 characters), says it targets a reply within 24 business hours, and publishes info@chmesr.gov.eg and +20 2 35728232.

Sources:
- https://chmesr.gov.eg/air?lang=en
- https://chmesr.gov.eg/contact

This supports a documented access route, but it is not proof that an API or unrestricted bulk download endpoint exists. No request was submitted.

### Updated decision

Prioritize a formal two-recipient enquiry: CHMESR as the technical operator/data custodian, and EEAA as the national-network owner/official reporting authority. Ask for the authoritative inventory and data-access process first, then a sample extract/data dictionary and QA package. Keep all training blocked until a specific data delivery, reuse terms, station history and QA evidence are received, qualified and separately approved.

The companion copy-ready request drafts are stored in:
docs/reports/EEAA_CHMESR_FORMAL_DATA_REQUEST_DRAFT_2026-12-10.md.


## Authorization status update — user confirmation (10 Dec 2026)

The user has confirmed that written permission has already been obtained from CHMESR for the EAQI work, and that EEAA may rely on that CHMESR authorization. Treat this as the current project authorization basis. **A separate EEAA permission is not a remaining blocker and should not be requested again.**

This status is recorded from the user's direct confirmation in the project conversation. The authorization letter itself has not been attached or independently reviewed in this workspace. Therefore, before a specific official data release is loaded, the release manifest must reference the actual CHMESR authorization record and the data steward must map the permission's scope to the delivered datasets and intended activities. This is evidence binding, not a request for a second EEAA authorization.

The EEAA draft in `EEAA_CHMESR_FORMAL_DATA_REQUEST_DRAFT_2026-12-10.md` is superseded as a permission request. Do not send it to seek duplicate approval. EEAA may still be contacted for administrative coordination, authoritative inventory reconciliation or technical routing, without asking it to re-authorize the CHMESR permission.

**Project gate update:** CHMESR authorization / EEAA reliance — user-confirmed; separate EEAA authorization — not required. Data receipt, schema mapping, release-specific permission reference, QA/calibration review, station representativeness and model-cohort approval remain separate steps.
