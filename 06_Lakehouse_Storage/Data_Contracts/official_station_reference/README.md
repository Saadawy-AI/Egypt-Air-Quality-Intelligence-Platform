# Official station reference data — empty intake templates

These files are header/template artifacts only. They contain **no monitoring records** and must not be treated as a sample or training data.

## Files

- `release_manifest.template.yaml`: release-level provenance, period, timestamp semantics, hashes, data dictionary, QA/calibration references and reuse permission.
- `station_inventory.template.csv`: one row per delivered station with WGS84 coordinates, governorate, station class, deployment interval, supported pollutants and method/instrument metadata.
- `measurements.template.csv`: one row per station-pollutant-averaging interval, preserving source record ID, UTC timestamp, native value/unit, quality status and source revision.

## Important rules

1. Obtain the provider's actual data dictionary before mapping its fields. Do not infer timestamp semantics, units, averaging windows, instrument methods or quality flags.
2. Do not fill null values with zero, interpolate missing intervals, collapse station events, or choose a duplicate revision automatically.
3. Preserve original provider files unchanged and calculate their SHA-256 hashes at receipt.
4. Preserve the source station inventory as delivered. The national station counts published by different official pages are claims to reconcile, not an assumed row count.
5. Keep permission pending until the data owner grants written research reuse approval.
6. The intake validator only establishes structural integrity. It does not certify calibration, QA, station representativeness, training eligibility or operational use.

## Validator

Canonical contract: `07_Machine_Learning/Datasets/contracts/official_reference_station_dataset_v1.yaml`

Pure validation module: `07_Machine_Learning/Evaluation/reference_station_dataset_contract.py`

Tests: `tests/unit/ml/test_reference_station_dataset_contract.py`

The actual provider field mapping and a file-level checksum/read runner should be completed only after a real sample export and its data dictionary are received.


## Authorization status update — user confirmation (10 Dec 2026)

The user has confirmed that written permission has already been obtained from CHMESR for the EAQI work, and that EEAA may rely on that CHMESR authorization. Treat this as the current project authorization basis. **A separate EEAA permission is not a remaining blocker and should not be requested again.**

This status is recorded from the user's direct confirmation in the project conversation. The authorization letter itself has not been attached or independently reviewed in this workspace. Therefore, before a specific official data release is loaded, the release manifest must reference the actual CHMESR authorization record and the data steward must map the permission's scope to the delivered datasets and intended activities. This is evidence binding, not a request for a second EEAA authorization.

The EEAA draft in `EEAA_CHMESR_FORMAL_DATA_REQUEST_DRAFT_2026-12-10.md` is superseded as a permission request. Do not send it to seek duplicate approval. EEAA may still be contacted for administrative coordination, authoritative inventory reconciliation or technical routing, without asking it to re-authorize the CHMESR permission.

**Project gate update:** CHMESR authorization / EEAA reliance — user-confirmed; separate EEAA authorization — not required. Data receipt, schema mapping, release-specific permission reference, QA/calibration review, station representativeness and model-cohort approval remain separate steps.
