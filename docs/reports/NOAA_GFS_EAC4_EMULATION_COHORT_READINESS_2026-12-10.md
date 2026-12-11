# NOAA GFS to CAMS EAC4 Emulation Cohort Readiness

Decision: READY_FOR_OWNER_APPROVAL_REVIEW

Snapshot: 76e967534c9224ec1f3f71100f165bf480e601ef0b87e501c55a6ce56030681e
Manifest SHA-256: 87964b1228b06abd5fad1526f7edd51f6869dae15809ac003f8c0b071051d97d
NCSS subsets: 4368
Forecast issue cycles: 104
Governorate feature rows: 58968
Training target rows: 117936
Split rows: {"test": 18144, "train": 81648, "validation": 18144}
Split issue cycles: {"test": 16, "train": 72, "validation": 16}
Spatial coverage: 1.000000 to 1.000000
Target semantics: CAMS EAC4 modeled reanalysis, not station observations.
PIT availability: not verified; operational eligibility remains false.

## Blockers

- None.

## Warnings

- None.

## Training boundary

The exact frozen cohort requires a separate owner approval for noaa_gfs_eac4_emulation_research. The existing EAC4 retrospective approval does not authorize this new feature cohort. This approval does not establish operational point-in-time eligibility.
