# Copernicus Atmosphere Monitoring Service (CAMS)

EAQI records distinct CAMS product families and access routes. They must not be treated as interchangeable:

- **CAMS Global Forecast:** forward-looking atmospheric-composition model output. The qualified direct gridded pilot and archived forecast-vintage research are separate from the hourly Open-Meteo Air Quality API route.
- **Open-Meteo Air Quality (domains=cams_global):** an API access route to the CAMS Global model family. It is grouped with direct CAMS Global Forecast under the same independence group; these are correlated access paths, not independent ensemble sources.
- **CAMS Global Analysis:** analysis product for diagnostics/comparison, not a forecast vintage.
- **CAMS EAC4:** retrospective global reanalysis. It is historical modeled context, not station ground truth and not a forecast available at a historical prediction origin.
- **CAMS EAC4 auxiliary single-level / aerosol / model-level fields:** research covariates only. Model-level gas mixing ratios are not surface concentrations without a validated physical transformation.

The published Open-Meteo CAMS Global specification is 0.4° grid, 3-hourly native resolution, five forecast days, and a 12-hour update cycle. Project-captured latest-model metadata has reported a conflicting hourly temporal-resolution value, but that metadata is not bound to each API response. EAQI therefore retains this discrepancy as unresolved and does not assert exact per-response native cadence.

The qualified 0.4° direct CAMS grid pilot covered 26 of the 27 target governorates; Damietta lacked an in-polygon grid-cell centre in that specific grid. This must not be generalized to the platform geography.

Catalog membership does not confer operational, predictor, or training-label eligibility. See the governed source catalog, multi-source PIT audit, and CAMS qualification report.
