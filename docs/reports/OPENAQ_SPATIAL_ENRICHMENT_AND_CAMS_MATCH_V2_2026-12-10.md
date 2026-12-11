# OpenAQ spatial enrichment and CAMS exploratory matching v2

Generated: 2026-12-10

## Spatial QA
- Source rows: 544; explicit governorate labels before QA: 27
- Rows with validated governorate after polygon/label agreement: 543
- New candidate assignments from CAPMAS point-in-polygon: 517
- Rows quarantined for coordinate/spatial conflict: 1
- A location whose direct coordinates fall in Alexandria but whose swapped coordinates fall in Cairo was excluded from enrichment; its original label was preserved only as source metadata, not trusted as a spatial assignment.

## CAMS exploratory match
- Exact UTC PM2.5 observations inside CAMS governorate-period intervals: 1
- Comparison remains station point observation vs governorate-area-weighted modeled reanalysis; not ground truth and not PIT eligible.

## Outputs
- observations_spatially_enriched_candidate.parquet
- openaq_cams_eac4_spatially_qualified_exploratory.parquet
- manifest.json
