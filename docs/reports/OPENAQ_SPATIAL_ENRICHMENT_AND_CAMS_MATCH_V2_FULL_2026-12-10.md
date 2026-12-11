# OpenAQ v2 spatial enrichment and CAMS exploratory matching

Generated: 2026-12-09T22:27:02.335533+00:00

## Spatial QA
- Input observation variants: 20440
- Rows with validated governorate assignment: 14073
- New assignments from existing CAPMAS point-in-polygon evidence: 2199
- Rows held for spatial review: 6367
- Unresolved governorate rows: 6367
- PM2.5 rows spatially qualified: 13749

## CAMS EAC4 exploratory matching
- Timestamp-in-period matches: 9767
- Matched sensors: 1
- Interpretation remains station-point observation vs governorate-area-weighted modeled period mean; not ground truth, not point-to-grid collocation, and not point-in-time eligible.

## Guardrails
- Coordinate-axis swaps are not applied automatically.
- Unresolved or ambiguous spatial assignments remain unassigned.
- Source observations are unchanged; no ML training approval is granted.
