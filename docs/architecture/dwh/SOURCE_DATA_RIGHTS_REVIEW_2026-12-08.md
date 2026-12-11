# Source Data Rights and Provenance Review — 2026-12-08

## Status

**INTERNAL ENGINEERING REVIEW — NOT A LEGAL OPINION OR REDISTRIBUTION APPROVAL**

This review supports the current LinkedIn-only portfolio objective. It does not authorize publishing raw provider data, bulk datasets, source API payloads, boundary files, or derived geometry.

## 1. OpenAQ platform terms

Official source: https://docs.openaq.org/about/terms

The current OpenAQ Terms of Use state that:
- Programmatic access requires a registered API key/account and data must be accessed through authorized APIs, exports, or other sanctioned methods.
- OpenAQ requires attribution to OpenAQ when its services are used to access data.
- OpenAQ aggregates data that, to its knowledge, has been made available for redistribution, but explicitly gives no assurance against third-party claims.
- Users are responsible for reviewing and complying with the underlying data provider's terms; some sources require attribution or have bespoke terms.
- Users must avoid unreasonable load and unnecessary continuous requests.

Engineering implications:
- The project used the authenticated OpenAQ v3 API; the controlled 2026-12-08 backfill was a bounded seven-day PM2.5 request, not a bulk archive export.
- Preserve the OpenAQ source attribution and the per-location provider, owner, license, attribution, and license date range in Silver and downstream lineage.
- A location's license must not be generalized to all OpenAQ locations or all Egypt observations.
- Re-check the current terms before any public data artifact is posted.

## 2. Location-specific license evidence

Official API resources:
- Licenses: https://docs.openaq.org/resources/licenses
- Locations: https://docs.openaq.org/resources/locations
- API reference: https://api.openaq.org/docs

OpenAQ exposes license attributes such as commercial-use permission, attribution requirement, share-alike requirement, modification permission, redistribution permission, and source URL. Location records can carry provider, owner, coordinates, timezone, sensor, license, attribution, and license date-range metadata.

Current OpenAQ inventory fetched live on 2026-12-08:
- 4 Egypt locations and 12 location-scoped sensors were returned by the authenticated API.
- Providers: 2 AirNow locations and 2 AirGradient locations.
- Owners: 2 Unknown Governmental Organization records and 2 Walkthru Earth records.
- Location license IDs: two locations use ID 33 (US Public Domain); two use ID 41 (CC BY 4.0).
- Live license endpoint ID 33: attributionRequired=false, commercialUseAllowed=true, modificationAllowed=true, redistributionAllowed=true, shareAlikeRequired=false; source URL http://www.usa.gov/publicdomain/label/1.0/.
- Live license endpoint ID 41: attributionRequired=true, commercialUseAllowed=true, modificationAllowed=true, redistributionAllowed=true, shareAlikeRequired=false; source URL https://creativecommons.org/licenses/by/4.0/.
- **Metadata discrepancy:** the OpenAQ Licenses documentation example for ID 41 shows shareAlikeRequired=true, while the live authenticated endpoint response captured at 2026-12-08T11:23:15Z returns false. The official CC BY 4.0 deed lists Attribution and No additional restrictions, not a ShareAlike condition. The live response aligns with the license deed, but the documentation example is inconsistent; preserve the raw response and seek OpenAQ clarification before relying on this flag in a broader public data policy.
- ID 33 location license dateFrom: 2016-01-30; dateTo=null. ID 41 location license dateFrom: 2023-07-15; dateTo=null.
- AirNow locations (352828, 1621200) carry owner/attribution metadata "Unknown Governmental Organization"; AirGradient locations (6528506, 6552064) carry owner/attribution "Walkthru Earth".
- The controlled 168-row Silver batch contains only location 6528506 / sensor 17538372: AirGradient, Walkthru Earth, CC BY 4.0, Africa/Cairo, is_monitor=false, is_mobile=false.

A staging-only metadata snapshot probe built 16 deterministic snapshots (4 locations + 12 sensors), all with unique snapshot IDs and null source-effective instants. The live license endpoint responses are source-specific metadata, not legal determinations or guarantees against third-party claims. OpenAQ platform attribution remains required even where the underlying license does not require provider attribution. The full provider, owner, and license JSON is retained in the canonical read-time projection for the Silver batch; the 16-row metadata snapshot probe remains in local staging and is not a persistent production history store. Refresh location/license metadata before any future public output and do not generalize these current licenses to future locations.

## 3. CAPMAS governorate boundary reference

Official ArcGIS layer:
https://services3.arcgis.com/t6lYS2Pmd8iVx1fy/ArcGIS/rest/services/egy_bnd_admin1_govcapmas_2017/FeatureServer/0

The service identifies the layer as Egypt Admin Level 1 governorate boundaries provided by CAPMAS. The currently exposed layer metadata has blank Description and Copyright Text fields, exposes no explicit redistribution license in the inspected metadata, and reports the last data edit as 2020-07-21.

Consequences:
- The local 2017 boundary snapshot is suitable for the current controlled internal engineering tests and code/crosswalk validation only.
- The metadata inspected does not establish public redistribution rights or a public-domain status.
- Do not publish the raw GeoJSON, boundary geometries, map tiles, or derivative boundary layer on LinkedIn until authoritative reuse terms or written permission are established.
- The 2017 vintage must be stated; do not describe it as a current official boundary release.
- The project may describe the method at a high level (point-in-polygon using a CAPMAS 2017 reference) without distributing the boundary data.

## 4. LinkedIn publication controls

Permitted after repository/artifact scan:
- Self-authored architecture diagrams that do not reproduce restricted boundary geometry.
- Code excerpts written by the project author.
- Stack and engineering-method descriptions.
- Synthetic examples clearly labelled synthetic.
- Aggregate project validation counts that do not expose source payloads or imply national representativeness.

Do not publish:
- Raw OpenAQ or Open-Meteo payloads, JSONL exports, bulk Parquet files, database dumps, or complete source metadata snapshots.
- The CAPMAS GeoJSON or derivative polygon geometry before rights review.
- API keys, credentials, .env files, private endpoints, internal IP/CIDR details, or unreviewed operational logs.
- Claims that one location/sensor represents Egypt, that OpenAQ latest polling is complete historical coverage, or that US AQI is an Egyptian regulatory AQI.

## 5. Required follow-up

1. Capture the exact OpenAQ license endpoint response and source terms for each location/sensor included in a future public aggregate, with effective date ranges.
2. Confirm CAPMAS boundary reuse/redistribution terms from the data owner or an authoritative license statement before publishing geometry or derived maps.
3. Keep public showcase outputs aggregate-only and attributable; run secret and data scans immediately before posting.
4. Treat this review as a Gate 0A evidence artifact, not owner approval of a production or public data contract.
