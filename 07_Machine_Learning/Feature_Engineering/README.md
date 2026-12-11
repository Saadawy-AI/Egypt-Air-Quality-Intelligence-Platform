# Feature Engineering

This layer owns point-in-time feature alignment and feature construction code.

## Canonical implementations

- multisource_asof_join.py: source-vintage-aware as-of joins and temporal alignment.
- build_eac4_research_feature_candidate.py: constructs a retrospective, lagged CAMS EAC4 feature candidate.

## Import compatibility

New code should import from ml.feature_engineering.*. The former ml.evaluation.* module paths remain thin compatibility aliases so existing scripts, tests and scheduled code do not break during the transition.

## Research and release boundary

The EAC4 feature candidate remains research-only. Its manifest explicitly marks point-in-time availability as unverified and operational forecast eligibility as false. Moving its code into this layer does not qualify the dataset, approve training, or authorize production inference.
