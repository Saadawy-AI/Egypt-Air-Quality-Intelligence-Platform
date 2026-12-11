# OpenAQ V2 Research Iteration Archive

This folder preserves intermediate and final OpenAQ V2 research exports used during the 10 December 2026 source-lineage, metadata, temporal, and spatial qualification work.

## Contents

- `openaq_observations_v2_initial_20261210/`: initial normalized observation and lineage build.
- `openaq_observations_v2_pre_lag_fix_20261210/`: pre-fix comparison snapshot.
- `openaq_observations_v2_pre_metadata_fix_20261210/`: pre-metadata-correction comparison snapshot.
- `openaq_spatially_enriched_v2_full/`: spatially enriched candidate and CAMS EAC4 exploratory match.
- `openaq_temporal_cross_source_v2/`: temporal cross-source matching and sensor coverage outputs.

Each iteration includes a `manifest.json` describing its artifact set. These manifests are suitable for version control; the large Parquet/CSV exports are intentionally retained on the local research workstation and ignored by Git to avoid turning the source repository into a binary data store. They are not deleted by repository cleanup.

The source code, validation logic, and dated QA evidence are maintained in `ml/evaluation/`, `scripts/`, `testing/unit/`, and `docs/reports/`.
