> **SUPERSEDED — 2026-12-08:** This is a historical audit/runbook for the former PostgreSQL OLAP architecture. PostgreSQL OLAP has been removed. The active DWH is Databricks Serverless + PySpark + Delta Lake on ADLS Gen2 + Unity Catalog. See README.md and docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md.

# Fresh OLTP / OLAP Bootstrap and DWH Start Readiness

Date: 2026-12-07
Status: **Fresh local OLTP and OLAP databases bootstrapped and runtime-validated. DWH schema freeze remains blocked.**

## 1. Fresh database deployment

Started only `docker-compose.fresh-databases.yml` using two newly created named volumes:

- `eaqi_oltp_fresh_data`
- `eaqi_olap_fresh_data`

Each database has its own Docker internal network:

- `eaqi_oltp_fresh_private`
- `eaqi_olap_fresh_private`

Neither PostgreSQL service publishes a host port. The two fresh networks are separate. No OLTP-to-OLAP network path is configured.

### OLTP

- Service: `postgres-oltp-fresh`
- Database: `egypt_air_operations`
- Owner/application role: `operations_app`
- Runtime status: healthy
- Public base tables: 11
- Scope: operational batch state, service registry/status, control actions, anomaly alerts and notifications.

### OLAP

- Service: `postgres-olap-fresh`
- Database: `egypt_air_warehouse`
- Owner/application role: `warehouse_app`
- Runtime status: healthy
- Logical base tables: 31
- Partition child relations: 6
- Analytics views: 15
- Seeded reference rows:
  - Governorates: 27
  - Metrics: 23
  - Calendar dates: 5,113
  - Time-of-day values: 24

The fresh OLAP schema is a PostgreSQL analytical serving warehouse. It is not the ADLS Gen2 Silver DWH; Bronze/Silver/Gold remain separate lake products.

## 2. Runtime validation

- Both fresh PostgreSQL services reached healthy status.
- Both databases and their application roles were queried successfully.
- OLTP public schema inventory returned 11 base tables.
- OLAP inventory returned the expected schema families: core, weather, ml, forecasting, and analytics views.
- OLAP integrity runtime checks passed:
  - source-type composite foreign key
  - invalid governorate foreign key
  - AQI metric/category validation
  - sensor/location/source consistency
  - location SCD2 overlap protection
  - governorate SCD2 overlap protection
- OLAP timezone runtime checks passed:
  - Cairo DST spring transition
  - repeated local hour during DST fall transition
  - rejection of unsupported non-hour-aligned UTC timestamp
  - forecast local-date derivation across DST
- Runtime test scripts rolled back their test transactions.

## 3. Existing environment preserved

The previous `postgres` and `postgres-olap` containers remain running and untouched. No old database was dropped, migrated, or modified. No existing Docker volume, checkpoint, Bronze data, or source data was deleted.

No backup was created. No Git commit, push, reset, or checkout was performed. No Azure resources, Azure databases, or ADLS data were changed.

The fresh databases are not yet connected to the application containers. This is intentional: no cutover from legacy application endpoints has been performed.

## 4. DWH readiness

The fresh OLAP serving database now exists and is runtime-validated. Local Spark is available for development and testing. However, the canonical dimensional Silver DWH on ADLS Gen2 is not yet implemented.

The following are still blockers to a production schema freeze:

1. Owner approval of source attribution, boundary vintage, and redistribution/licensing terms.
2. UM003 remains quarantined until its physical meaning and unit are verified.
3. OpenAQ provider/location/sensor metadata history contract requires owner approval, destination, retention policy, and end-to-end integration.
4. Open-Meteo model/run provenance and cadence/interpolation semantics remain unresolved where the API does not expose authoritative values.
5. Deterministic batch identity canonicalization still requires owner sign-off.
6. Gold ML/Analytics and provider-forecast vintage contracts remain drafts.
7. Azure Databricks workspace, Unity Catalog credentials, ADLS RBAC, private networking, and artifact deployment are not deployed or live-verified.

Therefore `SCHEMA_FREEZE_GO=NO` remains mandatory. Do not publish canonical Silver/Gold DWH batches or claim production DWH readiness yet.

## 5. What can start now

- Develop and test isolated Spark transformation prototypes against approved source contracts.
- Review and refine OLTP and OLAP schemas without connecting them to legacy services.
- Build contract tests and DWH validation code in local development.
- Complete owner decisions and cloud prerequisites before freezing schemas and enabling production publication.

## 6. Cutover boundary

Application cutover, legacy database retirement, Azure deployment, and production DWH publication are separate gated activities. They have not been performed by this bootstrap.

### Runtime ownership update (2026-12-09)
The fresh OLTP service remains isolated and uses its original eaqi_oltp_fresh_data volume. It was adopted into the canonical egypt-air-quality Compose project as the opt-in postgres-oltp-fresh profile. No volume was deleted or reinitialized.
