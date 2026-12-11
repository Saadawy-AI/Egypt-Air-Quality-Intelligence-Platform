# Gate 0 Closure Decision Register — 2026-12-08

## Purpose and decision boundary

This register converts the open Gate 0 items into explicit technical dispositions, conservative defaults, evidence requirements, and approval owners. It is a decision-ready candidate, not a fabricated approval.

**Current overall status: NOT APPROVED FOR PRODUCTION WRITES.**

Split the former single gate into two independently reviewable gates:

- **Gate 0A — Data-contract freeze for the restricted internal DWH scope.** May be approved only for the explicitly eligible source/metric/geography subset below, with unresolved data excluded or represented as unknown.
- **Gate 0B — Cloud/production go-live.** Remains blocked until subscription, region, cost, identity, network, licensing, retention, recovery, and operational controls are explicitly approved and tested.

A schema freeze is not permission to publish public data, deploy Azure resources, change live streams, or apply SQL.

## Recommended baseline decisions

| Item | Recommended disposition | Technical state | Approval still needed |
|---|---|---|---|
| D1 source-label conflicts | Preserve ingestion-derived location.name/locality governorate hint; derive conformed governorate from the versioned polygon; set conflict flag; retain assignment method and boundary version | Fixed inverted normalization regex; 8-case Spark probe and real prototype mismatch detection PASS; 35/35 reconciliation checks pass | Owner confirms this remains the project policy; hint is not an authoritative provider-supplied admin field |
| D2 UM003 | Keep raw evidence; quarantine from conformed metrics/facts; no PM mass mapping | Implemented and tested | No blocker for eligible metrics; later provider clarification needed to map |
| D3/D14 OpenAQ identity/metadata | Natural keys are source+location and source+location+sensor; append-only content snapshots; observed_at is not source-effective time | Live API snapshot probe PASS: 4 locations, 12 sensors, 16 unique snapshots; persistent history publisher/store absent | Owner approves separate history subject, retention and operational owner |
| D5 geography and OpenAQ rights | CAPMAS 2017 boundary remains internal-only pending explicit terms. Current four-location OpenAQ inventory (12 sensors) has live license IDs 33/41 captured; both live API responses allow redistribution/modification/commercial use. ID 41 live shareAlike=false aligns with CC BY 4.0 deed, but the OpenAQ docs example says true | Current four-location source metadata captured; CAPMAS reuse terms and OpenAQ docs/API flag discrepancy remain open; future locations require refresh | Legal/data-rights owner approval and OpenAQ clarification; no engineering action can grant rights |
| D6/D12 Open-Meteo model/cadence | Preserve requested domain, returned grid, units, generation/retrieval metadata, and API output interval separately from native model interval. CAMS Global hourly output must not be called native hourly if provider metadata reports 3-hourly; record provider interpolation. Model run time is nullable unless an authoritative model metadata/run source is captured and matched | Most response metadata captured; authoritative run metadata not integrated | Owner approves snapshot-level facts when run metadata is absent |
| D7 time | UTC event instants; Africa/Cairo only for reporting using IANA zone rules; reject missing/ambiguous source instants rather than infer | Unit and controlled API checks implemented | Accept fail-closed policy |
| D8 batch identity | SHA-256 over canonical JSON of the six declared identity fields; stable vector and regression tests | Implemented in helper; not production writer | Owner signs exact test vector/canonicalization |
| D9 partitions/files | UTC event year/month; low-volume exception one compacted file per dataset/month; re-profile when volume grows | Read-only profile completed | Owner accepts low-volume exception |
| D10 Azure boundary | Event Hubs Kafka endpoint is candidate, not selected/deployed; Entra workload identities, private endpoints/DNS, separate OLTP/OLAP, checkpoints filesystem; no public network or Shared Key posture accepted by default | Architecture proposed; inventory and validation incomplete | Subscription, region, network/CIDR, DNS, budget, identity and security owner approvals |
| D11 source registry | Exactly the three supported sources and types; live OLAP seed reconciled read-only | Reconciled | No blocker for current source list; re-audit after seed changes |
| D13 AQI fields | Preserve all returned/requested US AQI fields as distinct model-derived metrics; never conflate with pollutant mass concentrations or Egyptian regulatory AQI | Request configuration and normalizer support present; end-to-end persisted-column proof must be rerun | Owner approves US AQI semantics/labels and downstream consumer wording |
| D15 OpenAQ schema | Read-time canonical union/projection; no source Parquet rewrite; enforce non-null/unique record IDs | Actual historical-loader + isolated Spark Structured Streaming file-source mixed-schema union PASS (2 variants, 6 files, 173 rows); 5 input/output rows across 10 microbatches with isolated checkpoint; canonical provenance projection PASS | Kafka offsets into Bronze, production 48-hour watermark behavior, notifications and active checkpoint migration/cutover remain untested |

## Source eligibility for Gate 0A

### Eligible conditional internal scope

1. OpenAQ measurements whose source identity, timestamp, metric, unit, location and license/attribution metadata pass the required gates.
2. PM2.5, PM1, temperature and relative humidity only where the exact provider unit matches the mapping.
3. Open-Meteo air-quality/weather values only as provider model outputs, not ground observations; retain request domain/parameters, returned grid, output timestamps, units, retrieval time and response checksum.
4. UM003 stays in raw/quarantine and is excluded from canonical metric facts.
5. Records with missing/unknown license evidence remain restricted and cannot enter public/exportable products.

### Explicitly excluded from Gate 0A production claims

- Any source record whose rights/attribution cannot be established for the intended use.
- Any OpenAQ boundary-based public claim until the 2017 boundary's redistribution terms or an appropriately licensed replacement are verified.
- Any Open-Meteo fact claiming a known provider model run/issue time where no authoritative run reference was captured.
- Any seven-day provider forecast or ML prediction claim; 168-hour forecast remains unqualified.
- Any metric with unknown unit/meaning or unresolved conversion.
- Any weather/air-quality model output placed in a physical observation fact.

## Open-Meteo temporal contract

The Air Quality API documents CAMS Global as a model with 3-hour native temporal resolution in its model table, while its returned hourly series can be interpolated to hourly output. Open-Meteo's model-update metadata documentation exposes temporal_resolution_seconds, last_run_initialisation_time, last_run_availability_time, and update cadence. These must be treated as distinct attributes:

- api_output_interval_seconds: observed from adjacent response timestamps (currently 3600 in the sampled response).
- native_model_interval_seconds: authoritative metadata value if captured; otherwise null.
- interpolation_status: provider_interpolated, not_interpolated, or unknown; do not infer from output cadence alone.
- provider_model_code: requested domain when explicit (for example cams_global), not a made-up cycle/version.
- provider_run_initialisation_utc: nullable; populate only from the matching authoritative metadata/run record.
- retrieved_at_utc: client retrieval instant, never a substitute for run initialisation.
- response_content_sha256: immutable response-content evidence.

For weather requests using dynamic/default model selection, record the selection policy as best_match/provider default and keep the concrete model/run nullable unless the response or authoritative model metadata identifies it. Do not manufacture a single-run identity.

## Gold contract boundary

Freeze Gold product families independently from the legacy output:

- gold/ml/features/ — point-in-time feature-set version, source snapshot, cutoff and leakage controls.
- gold/ml/predictions/ — model/version, artifact checksum, prediction run, generated/valid times, metric/unit, geography and horizon.
- gold/ml/evaluations/ — evaluation dataset/version, temporal window, horizon, sample count, code version, baseline and metrics.
- gold/analytics/ — explicit grain, keys, source lineage, units and quality state.
- Provider-issued forecasts remain a separate product and must preserve provider snapshot/run provenance.

Legacy hourly_measurements_v4 remains unchanged until a replacement passes parity and consumer migration. No new Gold path/schema is authorized by this register.

## Cloud and production controls

Before Gate 0B:

1. Confirm subscription, tenant, region and data-residency constraints.
2. Set a monthly budget ceiling and estimate Event Hubs tier, Databricks compute, ADLS transactions/storage, private endpoints, DNS, monitoring and egress.
3. Confirm network CIDRs do not overlap with corporate/VPN ranges; approve VNet/subnets, private DNS, routes, NSGs and egress.
4. Choose workload identity ownership and least-privilege RBAC scopes; prohibit personal interactive login for unattended production.
5. Decide retention/replay horizon for Kafka/Event Hubs, Bronze, Silver, Gold, metadata snapshots and checkpoints.
6. Approve backup/restore, disaster recovery, checkpoint migration and rollback.
7. Run a non-production compatibility spike and end-to-end soak before cutover.
8. Keep OLTP, OLAP and identity registry separate; provision database roles/grants and rotate credentials through approved secret management.
9. Obtain data-rights clearance for each intended use and distribution class.

No paid Azure resources, production database migrations, public network changes, production writes, active checkpoint changes, or service cutovers are authorized by this document.

## Approval record

The following require an explicit owner decision; their status is intentionally not changed to APPROVED by the engineering agent:

- [ ] Approve Gate 0A restricted internal DWH scope and source eligibility.
- [ ] Approve D7 fail-closed timestamp policy.
- [ ] Approve D8 canonical batch-ID test vector.
- [ ] Approve D9 low-volume partition/file exception.
- [ ] Approve OpenAQ metadata-history separate subject, owner and retention.
- [ ] Approve Open-Meteo snapshot-level facts when provider run metadata is unavailable.
- [ ] Approve US AQI labeling/semantics for dashboard consumers.
- [ ] Confirm intended use: private/non-commercial internal only, or public/commercial distribution.
- [N/A — OUT OF SCOPE FOR LINKEDIN SHOWCASE] Approve Gate 0B Azure subscription/region/network/budget/identity/security design.
- [ ] Approve legal/data-rights review for OpenAQ upstream providers and CAPMAS boundary data.

**Gate 0A result: READY FOR OWNER REVIEW, NOT APPROVED.**
**Gate 0B result: OUT OF SCOPE for the current LinkedIn-only objective (not a failed Gate 0A dependency).**
**Production registry integration: BLOCKED until Gate 0A, registry ownership/security/retention/HA and rollout gates are approved.**

## 2026-12-08 implementation addendum — provider provenance and AQI

### CAMS Global metadata capture implemented

The Open-Meteo Air Quality client now retrieves the provider-published CAMS Global metadata JSON once per client instance (not once per governorate). It validates the required fields, converts provider epoch timestamps to UTC, and records the metadata source and status. If the metadata endpoint is unavailable or malformed, source ingestion continues with explicit unavailable/null model metadata; the DWH model-run completeness gate must reject claims requiring that metadata.

A read-only live call from the project environment on 2026-12-08 returned:
- latest model initialization: 2026-12-08T00:00:00Z
- latest model availability: 2026-12-08T09:58:37Z
- native temporal resolution: 3600 seconds
- update interval: 43200 seconds
- provider data end time: 2026-12-13T01:00:00Z

Important limitation: the model metadata endpoint reports the latest published CAMS Global run. It is not an immutable run identifier bound to each individual forecast response. The code therefore records an explicit metadata_binding_status of latest_model_metadata_not_bound_to_individual_response. Do not use this metadata as proof of exact response-vintage lineage or forecast skill verification. Exact response-vintage evaluation still requires immutable snapshots and a provider-supported run/single-run retrieval path.

The normalizer projects metadata status, latest run times, native cadence, update interval, data end time, and binding status into the source metadata map. The provisional p2 conflict fingerprint now includes the provider run/cadence metadata fields, while excluding metadata observation time. This remains a conflict fingerprint, not an approved cross-batch identity contract.

### AQI persistence contract

The configured Air Quality request includes US AQI and pollutant-specific US AQI sub-indices. The normalizer preserves returned values in the measurement data map and versions AQI enrichment separately so existing hourly records can receive the enriched fields without collapsing into the legacy identity. A Spark regression now asserts that us_aqi and us_aqi_pm2_5 survive Bronze parsing into the Silver record data map.

Do not label US AQI as an Egyptian regulatory AQI. The metric namespace and dashboard labels must explicitly say US AQI.

### Validation after this implementation

- Open-Meteo client + provenance focused tests: **14 passed**.
- Full non-Spark suite: **353 passed, 9 skipped, 25 deselected**.
- Spark 3.5.7 suite: **23 passed, 2 skipped** (the two PostgreSQL registry integration tests require the disposable integration DSN; they were validated separately in the preceding acceptance pass).
- Ruff: PASS; compileall: PASS; both Compose configurations: PASS; YAML contract parse: PASS; git diff --check: PASS after whitespace correction.
- The pre-schema validator still returns PRE_SCHEMA_ARTIFACTS_VALID=YES and SCHEMA_FREEZE_GO=NO. It is intentionally not overridden.

### Revised Gate 0 disposition

- D2, D7, D9, D11 and D15 have technical evidence sufficient for owner review/closure within their stated scope.
- D6/D12 are partially resolved for the explicit CAMS Global air-quality domain; the latest model metadata and native cadence are captured, but not bound to each forecast response. Open-Meteo Weather Best Match still has no concrete model/run identity.
- D13 has request/normalizer/Silver parsing evidence; the US AQI semantics must be explicitly labeled and the final DWH consumer mapping remains to be frozen.
- D1 source-label conflict policy is technically implemented and validated after fixing an inverted regex; one real Cairo-vs-Alexandria conflict is now flagged. Owner policy confirmation remains.
- D3/D14 metadata snapshot builder exists, but persistent history storage, orchestration, owner and retention are not approved/implemented.
- D5 remains blocked for public redistribution: OpenAQ terms require users to comply with upstream provider terms and attribution, while the CAPMAS 2017 ArcGIS item has no explicit redistribution license in the available metadata.
- D8 fixed batch identity vector exists but exact owner sign-off remains.
- D10 cloud production boundary remains blocked pending subscription, region, budget, CIDR/VPN overlap, private DNS, managed identity, RBAC, retention and recovery decisions.
- Gold product contracts remain candidate drafts; legacy Gold remains unchanged.

## Owner scope decision — public LinkedIn portfolio showcase only (2026-12-08)

The project owner's stated publication target is a LinkedIn project showcase only. There is no stated intent to operate a public data service, publish a public API, redistribute raw source datasets, or offer commercial access.

This narrows the intended release scope to a portfolio communication artifact. It does not by itself grant rights to redistribute source data, derived datasets, provider payloads, screenshots containing restricted records, or third-party map layers.

### Permitted showcase boundary (subject to repository review)
- Project purpose, architecture, technology stack, engineering decisions and implementation narrative.
- Self-created diagrams and screenshots that contain no credentials, tokens, personal data, restricted source payloads or non-redistributable map/data layers.
- Synthetic examples clearly labelled synthetic.
- Aggregate performance/quality metrics only where their publication is permitted by the applicable source terms and they do not disclose restricted source data.

### Excluded from the LinkedIn artifact unless separately cleared
- Raw OpenAQ/Open-Meteo/CAPMAS payloads, bulk exports, parquet/CSV/JSON datasets and database dumps.
- API keys, .env values, connection strings, credentials, access tokens, private endpoints, internal IP/CIDR details.
- CAPMAS boundary files or screenshots/tiles derived from them where redistribution rights are not explicit.
- Claims that the platform is production deployed, regulator-approved, or provides Egyptian regulatory AQI.
- Exact forecast-vintage verification claims while per-response model-run binding is unavailable.

### Gate impact
- Portfolio publication scope is recorded as LINKEDIN_SHOWCASE_ONLY.
- This resolves the owner's intended publication channel/scope for the showcase, but does not constitute a legal license opinion.
- Gate 0A may be assessed for a restricted internal analytical contract independently of the LinkedIn post.
- Public GitHub repository publication is a separate decision and is not implied by a LinkedIn post.
- Gate 0B (public service/cloud production) is out of scope for the current publication objective; no production deployment is required to publish the project showcase.
- Before posting, perform a repository and artifact secret/data scan and review every image, chart and metric intended for the post.


## Owner decision — Gate 0A retained, Gate 0B excluded from current scope (2026-12-08)

The project owner explicitly approved the recommended scope:

- **Gate 0A (Data Contracts & Architecture): RETAINED.** Continue the contract review, resolve technical evidence gaps, and prepare the restricted internal analytical contracts for explicit owner sign-off. This approval is to continue Gate 0A work; it is **not** blanket approval of every individual contract, source policy, DWH schema freeze, or production registry integration.
- **Gate 0B (Azure Production Readiness): OUT OF SCOPE for the current LinkedIn-only portfolio objective.** Do not spend effort provisioning or preparing Azure production infrastructure unless the owner changes the project objective.
- **Production registry integration and production DWH schema freeze remain blocked** until their separate contract, ownership, security, retention, recovery and rollout approvals are complete.
- The LinkedIn showcase remains subject to the previously recorded repository/artifact secret, data-rights and content review.

This is a scope decision, not a claim that Gate 0A is closed or that production readiness has been achieved.


## Gate 0A execution update — read-only validation pass (2026-12-08)

### Completed in this pass
- Re-ran `scripts/verify_dwh_pre_schema_contracts.py`: YAML/JSON contract artifacts, 27-governorate crosswalk coverage, source registry, metric map, UM003 quarantine, source-type separation, AQI mapping, geography policy, manifest schema/sample and publication/partition rules all PASS. Result remains `PRE_SCHEMA_ARTIFACTS_VALID=YES`, `SCHEMA_FREEZE_GO=NO`.
- Re-ran `scripts/verify_dwh_geography.py`: all 27 CAPMAS_ADMIN1_2017 seed codes/names match the crosswalk; all three current OpenAQ locations resolve to exactly one polygon. Result `GEOGRAPHY_REFERENCE_VALID=YES`. Vintage and redistribution rights remain unresolved.
- Re-ran the live database separation audit: OLTP/OLAP identities and role isolation PASS; OLTP has 11 operational tables; OLAP has 37 analytical table relations and 15 analytics views; no cross-server FDW/dblink objects; least-privilege role checks PASS. Result `DATABASE_SEPARATION_VERIFIED`.
- Re-ran the live OLAP source registry audit: OpenAQ, Open-Meteo Air Quality and Open-Meteo Weather are present with expected source types and active flags. Result `LIVE_OLAP_SOURCE_REGISTRY=PASS`.
- `git diff --check` completed without whitespace errors (Git emitted only line-ending normalization warnings).

### Validation limitation discovered
- The OpenAQ schema compatibility script currently hardcodes `data/silver/openaq_measurements`. That path contains no Parquet files in this checkout, so the rerun stopped with `FileNotFoundError`. This is an audit-path/data-location mismatch, not evidence that source schemas are compatible or incompatible. The previously recorded 20,429-row/two-schema result is historical evidence and must be revalidated against the authoritative current Silver location before schema freeze.
- The current checkout contains extensive local Bronze, Quarantine and checkpoint data; no such data, checkpoints, databases, services or Azure resources were modified in this pass.

### Scope correction
- Azure subscription/network/Managed Identity readiness belongs to Gate 0B and is excluded from the current LinkedIn-only objective. It must not be used as a blocker for restricted local/internal Gate 0A contract review.
- Gate 0A remains open: boundary provenance/redistribution terms, OpenAQ source-label policy implementation and owner sign-off, provider/model provenance and cadence semantics, exact consumer contracts, and the current Silver source-schema compatibility evidence remain to be closed.
- No DWH SQL schema was applied or frozen. No production registry integration was enabled.


## Gate 0A follow-up — authoritative Silver availability and validator hardening (2026-12-08)

- Inspected the running Spark runtime's configured lake at `/opt/project-data/silver`: **0 active/non-prototype Silver Parquet files** were present. The only 38 Parquet files are isolated DWH prototype outputs under `silver/dwh_prototype/run_20261207_01` and `run_20261208_02`. They are not a substitute for the production/streaming OpenAQ Silver dataset and were not used for compatibility claims.
- Confirmed the earlier host-side failure was caused by the audit script's hard-coded local `data/silver/openaq_measurements` path. Updated `scripts/verify_dwh_source_schema_compatibility.py` to accept `--source-dir` or `EAQI_OPENAQ_SILVER_PATH`, return an explicit `NOT_RUN_SOURCE_PATH_MISSING` / `NOT_RUN_NO_ACTIVE_DATA` status instead of an unhandled exception, and only select optional `ingestion_date` / `batch_id` columns when present in the unified schema.
- The validator now correctly refuses to report compatibility without authoritative Parquet inputs. A successful runtime compatibility result is still pending; no prototype rows were substituted and no Silver data was created or modified.
- Corrected the pre-schema validator output so it describes the OpenAQ union policy as defined but runtime-unverified, and explicitly identifies active Silver physical-schema evidence as an open Gate 0A item. Azure Gate 0B is reported separately as out of scope for the LinkedIn objective.
- Re-ran pre-schema artifact validation: `PRE_SCHEMA_ARTIFACTS_VALID=YES`; `SCHEMA_FREEZE_GO=NO`.
- Re-ran geography validation: `GEOGRAPHY_REFERENCE_VALID=YES`, 27/27 reference codes/names match and all three current OpenAQ locations resolve to one polygon. The 2017 boundary vintage and redistribution rights remain unresolved.
- Full non-Spark unit suite: **353 passed, 9 skipped, 25 deselected**. The nine skips are gated PostgreSQL integration tests requiring the isolated test DSN. Ruff, compileall, Docker Compose config validation and `git diff --check` passed.
- No active service, streaming query, database, checkpoint, Bronze/Silver/Gold dataset, Azure resource or Git history was modified. Existing dirty Git changes were preserved.

### Remaining Gate 0A closure items
1. Restore/produce an authoritative OpenAQ Silver dataset through the normal approved ingestion path, then run the physical schema union/row-ID uniqueness audit against it; do not seed from prototype data.
2. Obtain owner approval for OpenAQ source-label conflict handling, fail-closed timestamp policy, canonical batch-ID test vector, low-volume partition exception, US AQI consumer semantics and metadata snapshot retention.
3. Resolve source-provider and CAPMAS boundary data rights/provenance for the intended internal use and any public showcase assets.
4. Freeze exact DWH consumer contracts only after the above evidence and approvals are recorded.

**Disposition: Gate 0A remains OPEN / READY FOR OWNER REVIEW. Gate 0B is OUT OF SCOPE. DWH schema freeze remains NO-GO.**


## Gate 0A follow-up — schema-audit regression coverage (2026-12-08)

- Added `testing/unit/dwh/test_source_schema_compatibility.py` with isolated temporary Parquet fixtures. The tests exercise missing source path, empty source directory, permissive union across physical schema variants, optional lineage columns present in only some files, duplicate record IDs and null record IDs.
- Targeted regression suite: **5 passed**. The fixtures are synthetic and exist only under pytest temporary directories; they are not presented as authoritative Silver evidence.
- Ruff check and compileall for the validator/test passed. Pre-schema artifact validator re-run: `PRE_SCHEMA_ARTIFACTS_VALID=YES`, `SCHEMA_FREEZE_GO=NO`.
- This closes a test-coverage gap in the audit utility only. It does not close the live physical-schema evidence item: authoritative active OpenAQ Silver Parquet remains unavailable (0 active/non-prototype files in the configured runtime lake).
- No source lake files, services, streaming queries, databases, checkpoints, Azure resources or Git history were modified.


## Gate 0A follow-up — controlled OpenAQ Silver evidence (2026-12-08)

- User authorized continued execution. To avoid reactivating the stopped legacy Silver Structured Streaming writer or touching its checkpoint, used the repository's bounded historical export + immutable Silver loader path instead. No Kafka publishing was enabled.
- Rebuilt the one-off ingestion image from the current repository code. Queried OpenAQ v3 for Egypt locations/sensors and the most recent seven-day window for PM2.5 history only. The API returned 4 locations; 4 PM2.5 sensors were seen, 2 inactive sensors were skipped outside the window, 1 sensor lacked complete history metadata and was skipped, and 1 active sensor returned 168 hourly records. Export run ref: `openaq_historical_backfill:315d39f5-c323-4ab2-a1c3-17d8af8636c3`.
- Dry-run of the offline Silver loader classified all **168/168 records as accepted**, with 0 exact duplicates, 0 conflicts and 0 invalid rows. Wrote an immutable batch to `/opt/project-data/silver/openaq_measurements/batch_id=gate0a_openaq_recent_7d_20261208_01`; the batch contains one Parquet file and 168 rows. Source data is historical OpenAQ content; it was not published to Kafka or any public destination.
- Physical schema audit against the actual Silver batch: `SOURCE_SCHEMA_COMPATIBILITY=PASS`; 168 rows read from 1 Parquet file; all record IDs non-null and unique; `event_time=timestamp[us]`; optional `ingestion_date` and `batch_id` are present. The audit did not rewrite the Parquet file.
- Canonical OpenAQ Silver projection: PASS for all 168 rows. All rows are PM2.5 from location 6528506 / sensor 17538372, covering 2026-12-01 10:00 UTC through 2026-12-08 09:00 UTC. The source governorate label is null for these rows; therefore this batch provides no empirical source-label-conflict cases and must not be represented as Egypt-wide coverage.
- Hardened the compatibility validator to accept both Parquet timestamp microsecond and nanosecond physical types. Regression suite now tests a mixed us/ns schema union as well as optional columns, missing/empty paths, duplicate IDs and null IDs: **5 passed**; Ruff passed.
- Updated the draft Silver contract to accept the two observed timestamp precisions and to mark the old 20,429-row count as historical pre-reset evidence, not a current acceptance target. Current row counts must be reconciled from Parquet footers.
- The physical audit is now proven for one actual historical Silver schema variant. Actual mixed streaming-vs-historical schema compatibility remains only partially evidenced until a current Spark Structured Streaming Silver batch is produced; the streaming service remains stopped and its checkpoint was not touched.
- No services were restarted, no active stream/checkpoint was modified, no database/Azure resource was changed, no files were deleted, and Git history/working-tree changes were preserved.

**Disposition:** OpenAQ historical Silver physical schema evidence: PASS (one actual variant). Cross-variant runtime evidence: PARTIAL / pending streaming output. Gate 0A remains OPEN; DWH schema freeze remains NO-GO; Gate 0B remains OUT OF SCOPE.


## Gate 0A follow-up — canonical OpenAQ provenance projection defect fixed (2026-12-08)

- Audited the actual 168-row historical Silver batch against the canonical read-time DWH projection and found a material field-mapping defect: the normalizer stores provider, owner and license details as JSON in `location_provider_json`, `location_owner_json`, and `location_licenses_json`, while the reader expected flattened keys. It also looked for `timezone` / `is_monitor` instead of the actual `location_timezone` / `location_is_monitor` keys. The projection therefore silently returned null provenance despite the source Silver retaining it.
- Fixed `ingestion/utils/openaq_silver_reader.py` to parse and validate the actual nested JSON metadata, derive provider/owner/license attribution, read the actual timezone/monitor/mobile keys, retain full provider/owner/license JSON snapshots, and project location/sensor names and sensor parameter metadata. Backward compatibility for older flattened fields is retained. Malformed nested JSON now fails closed instead of silently losing provenance.
- Expanded `testing/unit/ingestion/test_openaq_silver_reader.py` to cover the actual normalized nested metadata contract, complete provider/owner/license preservation, timezone and monitor/mobile fields, legacy flattened fallback, malformed JSON rejection, schema evolution, duplicate IDs and empty inputs. Targeted tests: **5 passed**.
- Re-ran the canonical projection against the real Silver batch: **168/168 rows projected** with provider AirGradient, owner Walkthru Earth, license CC BY 4.0, attribution Walkthru Earth, timezone Africa/Cairo, `is_monitor=false`, and `is_mobile=false`. Full JSON metadata is retained. The source governorate label is null for all 168 rows; no source-label conflict case is present in this sample.
- Full non-Spark unit suite after the fix: **360 passed, 9 skipped, 25 deselected, 1 warning**. Ruff, compileall, pre-schema artifact validation, Docker Compose config validation and `git diff --check` passed. Pre-schema result remains `PRE_SCHEMA_ARTIFACTS_VALID=YES`, `SCHEMA_FREEZE_GO=NO`.
- This closes the canonical reader's silent provider/owner/license/timezone/monitor metadata-loss defect. It does not approve source rights, the CAPMAS boundary release, source-label conflict policy, DWH contracts or production schema freeze.
- No source Parquet was rewritten, no services or streaming queries were restarted, no checkpoint/database/Azure resource was modified, no files were deleted, and Git history/working-tree changes were preserved.


## Gate 0A follow-up — source rights evidence review (2026-12-08)

- Reviewed current official OpenAQ Terms of Use, OpenAQ license resource documentation, OpenAQ location resource documentation, and the official CAPMAS 2017 ArcGIS layer metadata.
- OpenAQ requires registered/authorized API access and OpenAQ attribution; users must independently comply with underlying provider terms. OpenAQ states it aggregates data believed available for redistribution but disclaims assurance against third-party claims. License metadata is location-specific and includes redistribution/modification/attribution fields; do not infer one location's license for all sources.
- The actual 2026-12-08 batch metadata identifies location 6528506 as provider AirGradient, owner Walkthru Earth, CC BY 4.0, attribution Walkthru Earth, Africa/Cairo, non-reference monitor and non-mobile. This is API metadata, not a legal determination.
- CAPMAS 2017 ArcGIS layer metadata identifies CAPMAS as provider but has blank Description and Copyright Text and exposes no explicit redistribution license in the inspected metadata; last data edit is 2020-07-21. No public redistribution right is inferred.
- Created docs/architecture/dwh/SOURCE_DATA_RIGHTS_REVIEW_2026-12-08.md with official sources, evidence, limitations and LinkedIn publication controls. The current boundary snapshot remains restricted to internal engineering tests pending authoritative reuse terms. LinkedIn outputs should be self-authored diagrams/code and eligible aggregates only; no raw payloads, bulk data or CAPMAS geometry.
- Gate 0A source rights item remains open for authoritative CAPMAS terms and per-location source-license verification. This review is not legal advice, owner sign-off or public redistribution approval.


## Gate 0A follow-up — live OpenAQ license metadata (2026-12-08)

- Queried the official authenticated OpenAQ v3 license endpoint for license ID 41, referenced by the only location in the controlled Silver batch. Response: CC BY 4.0; attribution required; commercial use allowed; modification allowed; redistribution allowed; share-alike not required; source URL https://creativecommons.org/licenses/by/4.0/.
- The location license metadata reports an effective start date of 2023-07-15 and no end date, with attribution name Walkthru Earth. This evidence applies only to location 6528506 / sensor 17538372 in the 168-row sample; it is not a blanket license for all OpenAQ Egypt locations or all project datasets.
- Updated SOURCE_DATA_RIGHTS_REVIEW_2026-12-08.md with the live endpoint evidence. OpenAQ platform attribution remains required in addition to following the provider-specific license attribution. CAPMAS boundary rights remain unresolved.


## Refreshed Gate 0A decision status — after 2026-12-08 evidence updates

| Decision | Current technical disposition | Remaining approval / limitation |
|---|---|---|
| D1 source-label conflict | Fixed inverted regex false-negative; shared alias normalization now detects true mismatches. Spark regression probe PASS (8 cases); prototype flags location 352828 (ingestion-derived location-name hint Cairo vs polygon Alexandria), retains the original hint and sets conflict=true; reconciliation 35/35 PASS. | Owner confirms preserve-hint / polygon-conformed-key / explicit-conflict semantics; the hint is not a provider-supplied admin field. CAPMAS vintage/rights remain separate. Recent 168-row batch has no hint. |
| D2 UM003 | Remains raw/quarantine and excluded from conformed metrics. | Provider clarification required before mapping. |
| D3/D14 metadata | Canonical reader preserves provider/owner/license JSON and normalized fields. Live API snapshot probe passed for 4 locations + 12 sensors (16 unique IDs), with no inferred source-effective timestamps. | Persistent append-only history subject, operational owner and retention are not implemented/approved. |
| D5 rights | Live OpenAQ license IDs 33/41 fetched for all 4 current locations / 12 sensors. Live API says shareAlike=false for ID 41, consistent with CC BY 4.0 deed; OpenAQ docs example for ID 41 says true. OpenAQ attribution remains required. | Current inventory only; docs/API discrepancy requires OpenAQ clarification; CAPMAS 2017 layer still exposes no explicit redistribution license; no boundary geometry publication. Refresh if location set changes. |
| D6/D12 model provenance | CAMS Global metadata and cadence are captured as latest metadata, not bound to each forecast response. | Exact response-vintage/model-run verification remains unavailable; weather Best Match model identity remains nullable. |
| D7 time | OpenAQ rejects missing, naive or non-zero-offset event instants; Open-Meteo UTC response metadata is validated; Cairo is reporting-only via IANA timezone. | Owner accepts fail-closed behavior. |
| D8 batch identity | Executable canonical test vector passes. Expected batch ID: b1-8ae55d4ac48348fcaea93600; SHA-256: 8ae55d4ac48348fcaea93600f7528ccf530c28dfecaff0c578358699ec308ae9. | Owner signs the exact canonicalization/vector. Not wired to production publication. |
| D9 partitioning | UTC event year/month; low-volume exception is one compacted file per dataset/month; avoid high-cardinality partitions. | Owner accepts exception and future re-profiling trigger. |
| D10 Azure | OUT OF SCOPE for LinkedIn-only objective. | Reopen only if objective changes to hosted production. |
| D11 source registry | Three-source registry reconciled against live OLAP seed. | Re-audit only if source set changes. |
| D13 AQI | US AQI fields are preserved distinctly from pollutant mass concentrations; never label as Egyptian regulatory AQI. | Owner approves dashboard wording and consumer semantics. |
| D15 OpenAQ schema | Historical loader + isolated Spark Structured Streaming file-source output passed mixed physical schema union: 2 variants, 6 files, 173 rows; 5 rows persisted across 10 microbatches with an isolated checkpoint; canonical projection preserves provider/license provenance. | Real Kafka offsets into Bronze, production 48-hour watermark semantics, notifications and active checkpoint migration/cutover remain untested. |

**Current Gate 0A posture:** historical/streaming physical schema evidence is PASS in isolated probes; owner approvals and production Kafka/checkpoint rollout evidence remain open. Do not freeze DWH SQL or wire the registry into production until these gates are resolved. Gate 0B remains out of scope.


## Gate 0A follow-up — mixed historical/Spark writer schema union verified (2026-12-08)

- Created an isolated, guarded probe script: scripts/probe_silver_batch_writer.py. It can write only to dedicated staging/probe roots, imports the current Spark Silver parser and foreachBatch writer functions, and suppresses Kafka notifications.
- Exported a separate bounded eight-day OpenAQ PM2.5 window (192 rows) and selected two unique pre-window source records (2026-11-30 10:00Z and 11:00Z). Wrapped the real normalized records in a temporary Bronze Parquet envelope with synthetic Kafka offsets/timestamps; original source envelope and provider metadata were preserved.
- Ran Spark 3.5.7 local mode through the current parse_bronze_records + write_batch code: 2 input, 2 valid, 0 invalid, 0 quarantined. Output is isolated under /opt/project-data/silver_probe_20261208; no Kafka notification was published.
- Combined the two Spark writer Parquet outputs with the 168-row historical Silver batch in an isolated staging union fixture. Compatibility audit: **2 physical schema variants, 3 files, 170 rows, non-null/unique record IDs, permissive schema union PASS**; unified event_time timestamp[ns]; optional ingestion_date and batch_id projected correctly.
- Canonical OpenAQ projection passed for all 170 rows and preserved provider AirGradient, owner Walkthru Earth, CC BY 4.0, attribution Walkthru Earth, Africa/Cairo timezone and non-monitor/non-mobile flags.
- Created docs/reports/OPENAQ_SILVER_SCHEMA_UNION_PROBE_2026-12-08.md. This verifies historical-loader vs current Spark foreachBatch-writer physical compatibility. It does not exercise the long-lived Structured Streaming query, Kafka offset ingestion, watermark state across real micro-batches, or existing checkpoint migration. The legacy Silver service remains stopped and no existing checkpoint was touched.
- Updated pre-schema validator wording to reflect the mixed writer/historical evidence while retaining SCHEMA_FREEZE_GO=NO until owner decisions and active checkpointed-stream rollout evidence are complete.


## Later addendum — isolated Structured Streaming Silver probe (2026-12-08)

- Added a safe runtime override for Silver trigger cadence: SILVER_TRIGGER_INTERVAL defaults to the existing production value of 10 minutes; isolated probes can use a short trigger without editing source. Production default is unchanged.
- Added scripts/probe_silver_stream_isolated.py. It enforces dedicated staging/probe roots, uses an isolated checkpoint, suppresses Kafka notifications, and never targets the active Silver or checkpoint paths.
- Ran the actual create_stream Structured Streaming query on Spark 3.5.7 against five staged Bronze Parquet files. The source measurements and source envelopes were real OpenAQ normalized records; the temporary Bronze Kafka partition/offset/timestamp envelope was synthetic. Probe settings used a 2-second trigger and 0-second watermark solely to flush the bounded test window; production defaults remain unchanged.
- Result: **5 input rows, 5 persisted Silver rows, 5 Parquet files, 10 microbatches, 0 invalid/quarantined rows**. The query used a new isolated checkpoint at /opt/project-data/checkpoints_probe_stream_final_20261208 and was stopped gracefully.
- Combined the five Structured Streaming outputs with the 168-row historical Silver batch in a fresh staging union. Compatibility audit: **2 physical schema variants, 6 files, 173 rows**, all record IDs non-null/unique, unified timestamp[ns], optional historical fields handled, SOURCE_SCHEMA_COMPATIBILITY=PASS. Canonical projection passed for all 173 rows and retained provider/owner/license/attribution/timezone/monitor metadata.
- This now exercises the actual Spark Silver readStream file source, watermark/deduplication operator, foreachBatch callback and isolated checkpoint. It does not exercise real Kafka offsets into Bronze, the production 48-hour watermark behavior, production notification publishing, or migration/reuse of the active checkpoint. The long-lived Silver service remains stopped.
- Updated docs/reports/OPENAQ_SILVER_SCHEMA_UNION_PROBE_2026-12-08.md and the pre-schema validator wording. D15 physical compatibility is now PASS across historical and isolated Structured Streaming output; production Kafka/checkpoint cutover remains untested and schema freeze remains NO-GO.


## Gate 0A follow-up — current OpenAQ location/sensor metadata and both license IDs verified (2026-12-08)

- Ran a staging-only live metadata snapshot probe using OpenAQ v3: 4 locations, 12 sensors, 16 deterministic snapshots, 16 unique IDs. All snapshots preserve observed_at_utc and leave source-effective-from/to null rather than inferring them.
- Current location inventory: two AirNow locations (owner/attribution metadata Unknown Governmental Organization) and two AirGradient locations (owner/attribution Walkthru Earth). Location-scoped license IDs: 33 (US Public Domain) on the two AirNow locations and 41 (CC BY 4.0) on the two AirGradient locations.
- Queried both official OpenAQ license endpoints live. ID 33: attributionRequired=false, commercialUseAllowed=true, modificationAllowed=true, redistributionAllowed=true, shareAlikeRequired=false. ID 41: attributionRequired=true, commercialUseAllowed=true, modificationAllowed=true, redistributionAllowed=true, shareAlikeRequired=false. OpenAQ platform attribution remains required under its Terms of Use.
- Updated docs/architecture/dwh/SOURCE_DATA_RIGHTS_REVIEW_2026-12-08.md with both license IDs, current locations/owners/providers and date ranges. This improves source-specific evidence for the current four-location inventory but is not a legal determination and does not grant rights for future locations. CAPMAS 2017 boundary redistribution terms remain unresolved.
- The snapshot JSONL is stored only in Docker staging, not in the canonical Silver/Gold lake, database or repository. No persistent history/retention policy was introduced.


## Gate 0A follow-up — OpenAQ license documentation/API discrepancy captured (2026-12-08)

- Added scripts/probe_openaq_license_metadata.py and captured the raw authenticated API responses for license IDs 33 and 41 to local staging at /opt/project-data/staging/openaq_license_metadata_probe_20261208/licenses.jsonl.
- Live response at 2026-12-08T11:23:15Z: ID 33 US Public Domain has attribution=false, redistribution/modification/commercial=true, share_alike=false. ID 41 CC BY 4.0 has attribution=true, redistribution/modification/commercial=true, share_alike=false.
- Found a documentation inconsistency: the OpenAQ Licenses docs example for ID 41 shows shareAlikeRequired=true, but the live endpoint returns false. The official CC BY 4.0 deed lists attribution and no additional restrictions, not a ShareAlike condition. This aligns with the live response, but the docs example discrepancy is recorded and requires OpenAQ clarification before broad policy reliance.
- Updated the source rights review. Do not treat the license API flags alone as a legal determination; per OpenAQ Terms, provider terms and third-party claims remain the user's responsibility. CAPMAS boundary rights are still unresolved.


## Gate 0A follow-up — source-governorate conflict false-negative fixed (2026-12-08)

- Found a real defect in spark/dwh/openaq_observation.py: the Spark label normalizer used regex [A-Za-z0-9]+, replacing alphanumeric names with underscores instead of replacing separators. Alphabetic labels such as Cairo and Alexandria therefore collapsed to the same token and genuine source-vs-polygon conflicts could be missed.
- Fixed normalization to replace non-alphanumeric separators, trim boundary underscores, and apply one shared canonical alias map for Sharkia/Sharqia and North/South Sinia/Sinai. Null and whitespace-only source labels are treated as missing, not as conflicts.
- Added an eight-case Spark regression probe: Cairo vs Alexandria flags conflict; exact matches, punctuation/spacing variants, approved aliases, null and blank labels behave as expected. Containerized Spark 3.5.7 probe: SOURCE_LABEL_CONFLICT_PROBE=PASS.
- Rebuilt isolated DWH prototype run_20261208_03 from 1,476 Bronze rows: 1,285 accepted, 191 quarantined, 636 hourly fact rows. The corrected logic flags exactly one source-label conflict fact row and one monitoring-location dimension row. The real mismatch is OpenAQ location 352828: original source label Cairo, CAPMAS_ADMIN1_2017 point-in-polygon governorate Alexandria. Original source label is retained; the conformed governorate is Alexandria; conflict flag=true.
- Extended scripts/validate_dwh_prototype.py with three checks for conflict flag/normalized-label consistency, non-null flags, and both labels present. Prototype reconciliation now passes **35/35 checks**; conflict flag mismatches=0 and conflict rows missing labels=0.
- The Windows-host PySpark worker cannot reliably start in this environment; the Spark regression test is marked to run in the containerized Spark runtime on Windows. The container probe and full prototype reconciliation are the passing runtime evidence.
- This closes the technical false-negative in the prototype conflict detector. Owner approval of the conflict policy and CAPMAS boundary rights remain open; the 168-row recent historical Silver batch has null source labels and does not contain a conflict case.


## Final validation and image packaging — 2026-12-08

- Full non-Spark unit suite after the latest fixes: **360 passed, 9 skipped, 26 deselected, 1 warning** (joblib Windows core-count detection warning only).
- Ruff: PASS across all touched Python files. Compileall: PASS. Pre-schema validator: PRE_SCHEMA_ARTIFACTS_VALID=YES; SCHEMA_FREEZE_GO=NO. Docker Compose config: PASS. git diff --check: PASS (only existing line-ending normalization warnings).
- Rebuilt the local image tag egypt-air-quality-spark:local so the corrected governorate-label normalization and Silver trigger override are included in the image for the next controlled container recreation. No running container was recreated or restarted; the existing Spark master/worker containers continue running their prior image instance, and spark-silver remains stopped as before.
- Final Compose status inventory confirms no service was started, stopped, or restarted by these probes/builds. Existing databases, active checkpoints, canonical Bronze/Silver/Gold data and Azure resources were not modified by the isolated Spark probes. No files were deleted and no Git commit/history operation was performed.
