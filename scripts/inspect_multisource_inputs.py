from pathlib import Path
import pandas as pd

R = Path(__file__).resolve().parents[1]
files = [
    "data/staging/research/cams_eac4_reanalysis_supervised_v1/paired_periods_all.parquet",
    "data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/research_feature_candidates.parquet",
    "data/staging/research/openaq_observations_v2/observations_pm25.parquet",
    "data/staging/research/openaq_spatially_enriched_v2/openaq_cams_eac4_spatially_qualified_exploratory.parquet",
    "data/staging/research/openaq_temporal_cross_source_v2/openaq_cams_eac4_governorate_period_matched.parquet",
    "data/staging/research/pm25_ml_feature_snapshot_v1_20261209/features.parquet",
]
for rel in files:
    p = R / rel
    if p.exists():
        d = pd.read_parquet(p)
        print("\nFILE", rel, "SHAPE", d.shape)
        print("COLUMNS", list(d.columns))
        print(d.head(2).to_string(index=False)[:3500])
    else:
        print("\nMISSING", rel)
