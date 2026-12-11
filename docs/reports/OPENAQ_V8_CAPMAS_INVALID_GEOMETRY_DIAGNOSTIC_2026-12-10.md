# Diagnostic-only CAPMAS Invalid Geometry Review — 2026-12-10

## Scope and safeguards

- Used Shapely make_valid in memory only to inspect two self-intersecting CAPMAS 2017 polygons.
- No repaired geometry was written back to the CAPMAS panel, v8 registry, or any source artifact.
- No station coordinate or governorate assignment was changed; no point-to-area join or label promotion was performed.
- A point-in-repaired-polygon result is a diagnostic clue, not an authoritative geometry correction.

## Invalid reference polygons

| Governorate | Original issue | Repaired geometry (diagnostic only) | Original point covered | Reversed point covered |
|---|---|---|---|---|
| Alexandria | Ring Self-intersection[29.620517869 31.0222217350001] | MultiPolygon / 2 polygon part(s) / valid=True | True | False |
| Damietta | Ring Self-intersection[31.7025248140001 31.4682903820001] | Polygon / 1 polygon part(s) / valid=True | False | False |

## Station coordinate comparison

| Location | Sensor | Rows | Source coordinate (lat, lon) | Original-order polygon matches | Reversed-order polygon matches |
|---|---|---:|---|---|---|
| 1621200 | 7041505 | 11,855 | 30.04147, 31.23289 | Cairo | Alexandria |
| 352828 | 2003558 | 6,367 | 31.23378, 30.04102 | Alexandria | Cairo |
| 6528506 | 17538372 | 1,894 | 30.099407670574287, 31.63850168272893 | Cairo | none |

## Interpretation

- For location 352828 / sensor 2003558, the reported coordinate in original order falls inside the diagnostic repaired Alexandria polygon, while the reversed order falls inside Cairo. This is strong evidence that the source location coordinate axes are reversed relative to the pipeline metadata for this sensor group.
- The affected historical panel contains 6,367 PM2.5 rows, including 6,366 with Cairo governorate text and one with that text missing. The independent CAPMAS point-in-polygon audit identified the same suspect coordinate pattern in the bounded live retrieval.
- Sensor 7041505 / location 1621200 falls in Cairo in original order; its reversed order falls in Alexandria. Sensor 17538372 / location 6528506 falls in Cairo in original order and has no match after reversal.
- The repair operation was only a diagnostic to inspect otherwise invalid reference polygons. It does not authorize changing source coordinates or treating the repaired geometry as an authoritative boundary.

## Decision

**Quarantine all 6,367 sensor 2003558 rows from spatial ML use until the provider coordinate order is confirmed. Do not automatically swap axes or modify CAPMAS geometry.**

Machine-readable output: data/processed/ml_multisource_v8/openaq_spatial_qa/capmas_invalid_geometry_diagnostic.json.
