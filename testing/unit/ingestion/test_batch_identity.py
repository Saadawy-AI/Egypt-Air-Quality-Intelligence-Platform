import hashlib

import pytest

from ingestion.utils.batch_identity import (
    canonical_batch_identity_json,
    canonicalize_batch_identity,
    compute_batch_id,
)


VECTOR = {
    "dataset": "facts/fact_air_quality_observation_hourly",
    "schema_version": 1,
    "source_code": "openaq",
    "sorted_source_batch_refs": [
        {"source_batch_id": "openaq-2026-12-07-b", "topic": None},
        {"source_batch_id": "openaq-2026-12-07-a", "topic": None},
    ],
    "source_payload_sha256": "a" * 64,
    "transform_version": "silver-dwh-0.2.1",
}
EXPECTED_CANONICAL_JSON = (
    '{"dataset":"facts/fact_air_quality_observation_hourly",'
    '"schema_version":1,'
    '"sorted_source_batch_refs":['
    '{"source_batch_id":"openaq-2026-12-07-a","topic":null},'
    '{"source_batch_id":"openaq-2026-12-07-b","topic":null}],'
    '"source_code":"openaq",'
    '"source_payload_sha256":"' + ("a" * 64) + '",'
    '"transform_version":"silver-dwh-0.2.1"}'
)
EXPECTED_SHA256 = "8ae55d4ac48348fcaea93600f7528ccf530c28dfecaff0c578358699ec308ae9"
EXPECTED_BATCH_ID = "b1-8ae55d4ac48348fcaea93600"


def test_batch_identity_matches_published_canonical_test_vector():
    canonical = canonical_batch_identity_json(VECTOR)
    assert canonical == EXPECTED_CANONICAL_JSON
    assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() == EXPECTED_SHA256
    assert compute_batch_id(VECTOR) == EXPECTED_BATCH_ID


def test_batch_identity_reference_order_is_canonicalized():
    reordered = dict(VECTOR)
    reordered["sorted_source_batch_refs"] = list(
        reversed(VECTOR["sorted_source_batch_refs"])
    )

    assert canonical_batch_identity_json(VECTOR) == canonical_batch_identity_json(
        reordered
    )
    assert compute_batch_id(VECTOR) == compute_batch_id(reordered)


def test_batch_identity_mapping_key_order_is_canonicalized():
    reversed_mapping = dict(reversed(list(VECTOR.items())))
    assert canonical_batch_identity_json(VECTOR) == canonical_batch_identity_json(
        reversed_mapping
    )


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("source_payload_sha256", "b" * 64),
        ("transform_version", "silver-dwh-0.2.2"),
        ("schema_version", 2),
        ("dataset", "facts/fact_weather_model_hourly"),
        ("source_code", "open_meteo_weather"),
    ],
)
def test_batch_identity_changes_when_identity_field_changes(field, replacement):
    changed = dict(VECTOR)
    changed[field] = replacement
    assert compute_batch_id(VECTOR) != compute_batch_id(changed)


def test_batch_identity_changes_when_source_batch_reference_changes():
    changed = dict(VECTOR)
    changed["sorted_source_batch_refs"] = [
        {"source_batch_id": "openaq-2026-12-07-c", "topic": None},
        VECTOR["sorted_source_batch_refs"][0],
    ]
    assert compute_batch_id(VECTOR) != compute_batch_id(changed)


def test_batch_id_format_is_fixed():
    assert compute_batch_id(VECTOR).startswith("b1-")
    assert len(compute_batch_id(VECTOR)) == 27


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": True},
        {"schema_version": 0},
        {"source_payload_sha256": "not-a-sha"},
        {"sorted_source_batch_refs": "not-a-list"},
        {"dataset": ""},
    ],
)
def test_batch_identity_rejects_invalid_contract_values(changes):
    invalid = dict(VECTOR)
    invalid.update(changes)
    with pytest.raises((TypeError, ValueError)):
        canonicalize_batch_identity(invalid)


def test_batch_identity_rejects_missing_or_unexpected_fields():
    missing = dict(VECTOR)
    missing.pop("source_code")
    extra = {**VECTOR, "unexpected": "not part of contract"}

    with pytest.raises(ValueError, match="fields mismatch"):
        canonicalize_batch_identity(missing)
    with pytest.raises(ValueError, match="fields mismatch"):
        canonicalize_batch_identity(extra)


def test_published_json_vector_matches_executable_contract():
    import json
    from pathlib import Path

    repository_root = Path(__file__).resolve().parents[3]
    vector_path = (
        repository_root
        / "docs"
        / "architecture"
        / "dwh"
        / "contracts"
        / "batch_identity_test_vectors_v0.1.json"
    )
    published = json.loads(vector_path.read_text(encoding="utf-8"))

    assert published["input"] == VECTOR
    assert published["canonical_json"] == canonical_batch_identity_json(VECTOR)
    assert (
        published["sha256"]
        == hashlib.sha256(
            canonical_batch_identity_json(VECTOR).encode("utf-8")
        ).hexdigest()
    )
    assert published["batch_id"] == compute_batch_id(VECTOR)
