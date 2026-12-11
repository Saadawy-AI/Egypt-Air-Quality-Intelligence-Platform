# Official station data delivery contract — implementation note

**Date:** 2026-12-10
**Status:** Implemented locally; no official dataset received or ingested.

## Objective

Prepare a fail-closed intake path for a future CHMESR/EEAA station-level PM2.5/PM10 delivery. The contract is designed before receipt of the provider's real schema, so it is a proposed canonical landing contract—not a claim about CHMESR's actual file format.

## Implemented

- `ml/contracts/official_reference_station_dataset_v1.yaml`: release, file, station-inventory and measurement contract.
- `ml/evaluation/reference_station_dataset_contract.py`: pure validation functions for release manifests, station inventory and measurements.
- `testing/unit/ml/test_reference_station_dataset_contract.py`: targeted tests covering unique station IDs, WGS84 coordinates, station deployment windows, timezone-aware timestamps, pollutant codes, units, averaging periods, duplicate/conflicting events, permissions and QA-package references.
- Structural integrity and research qualification are separate outputs. A package may pass technical intake while remaining blocked from research use.
- Advertised national station-count claims (116/120/121) are retained as assertions and never used to infer that the delivered inventory is complete.

## Critical controls

1. Preserve native station-point observations, source IDs, valid timestamps, averaging periods, original units and quality flags.
2. No implicit unit conversion, interpolation, gap filling, duplicate selection or station-to-governorate conversion.
3. Every event must point to a known station and fall within its recorded deployment interval.
4. Reconcile duplicate event identities and revisions before intake passes.
5. Research review readiness requires permission, QA, calibration and data-dictionary references.
6. The validator always returns `eligible_for_training=false`, `eligible_for_operational_use=false` and `eligible_for_governorate_area_labels=false`. Passing this intake contract is not approval to fit or deploy a model.

## Provider mapping still required

When the data custodian supplies a sample export and data dictionary, map its actual field names, timestamp semantics, quality flags, averaging metadata, units, station IDs and revision fields to this contract. Do not guess these mappings in advance. Station-specific QA/calibration and spatial representativeness then remain subject to the existing independent station-label gate and a separate model-cohort approval.

## Verification plan

Run:

```powershell
.venv\\Scripts\\python.exe -m pytest testing\\unit\\ml\\test_reference_station_dataset_contract.py -q
.venv\\Scripts\\ruff.exe check ml\\evaluation\\reference_station_dataset_contract.py testing\\unit\\ml\\test_reference_station_dataset_contract.py
```

No external request, API call, Cloud operation, Databricks run, training, Git commit or push is part of this implementation.


## Verification results (10 Dec 2026)

- Targeted contract tests: **12 passed**.
- Targeted Ruff: passed.
- Python compileall: passed.
- Full unit suite after adding the contract: **555 passed, 13 skipped, 1 non-blocking Joblib core-detection warning**.
- `git diff --check`: passed; only pre-existing CRLF normalization warnings were emitted for legacy files.
- No actual CHMESR/EEAA dataset was available to run through this intake contract. Tests use synthetic fixtures strictly for validator behavior and are not real monitoring observations.

## Artifacts

- `ml/contracts/official_reference_station_dataset_v1.yaml`
- `ml/evaluation/reference_station_dataset_contract.py`
- `testing/unit/ml/test_reference_station_dataset_contract.py`
- `ml/evaluation/README.md` updated with execution guidance.

All edits remain local and uncommitted. No request was sent, no provider data was downloaded, and no cloud or model-training operation was performed.

## Empty provider-delivery templates added

Created header-only intake templates under `data/templates/official_station_reference/`:
- `release_manifest.template.yaml`
- `station_inventory.template.csv`
- `measurements.template.csv`
- `README.md`

They contain no real or synthetic monitoring records. They require the actual provider dictionary to map timestamp semantics, unit labels, averaging windows, QA flags and station IDs. The README explicitly prevents treating these empty files as training data.


## Authorization status update — user confirmation (10 Dec 2026)

The user has confirmed that written permission has already been obtained from CHMESR for the EAQI work, and that EEAA may rely on that CHMESR authorization. Treat this as the current project authorization basis. **A separate EEAA permission is not a remaining blocker and should not be requested again.**

This status is recorded from the user's direct confirmation in the project conversation. The authorization letter itself has not been attached or independently reviewed in this workspace. Therefore, before a specific official data release is loaded, the release manifest must reference the actual CHMESR authorization record and the data steward must map the permission's scope to the delivered datasets and intended activities. This is evidence binding, not a request for a second EEAA authorization.

The EEAA draft in `EEAA_CHMESR_FORMAL_DATA_REQUEST_DRAFT_2026-12-10.md` is superseded as a permission request. Do not send it to seek duplicate approval. EEAA may still be contacted for administrative coordination, authoritative inventory reconciliation or technical routing, without asking it to re-authorize the CHMESR permission.

**Project gate update:** CHMESR authorization / EEAA reliance — user-confirmed; separate EEAA authorization — not required. Data receipt, schema mapping, release-specific permission reference, QA/calibration review, station representativeness and model-cohort approval remain separate steps.
