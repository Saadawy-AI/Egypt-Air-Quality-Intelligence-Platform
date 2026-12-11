import pytest

from ingestion.utils.source_metadata_snapshot import (
    build_openaq_metadata_snapshots,
)


OBSERVED_AT = "2026-12-07T18:30:00Z"


def _location():
    return {
        "id": 352828,
        "name": "Station A",
        "locality": "Cairo",
        "timezone": "Africa/Cairo",
        "isMonitor": True,
        "isMobile": False,
        "provider": {"id": 2, "name": "Provider A"},
        "owner": {"id": 3, "name": "Owner A"},
        "licenses": [{"name": "US Public Domain", "attribution": "Attribution A"}],
        "coordinates": {"latitude": 30.0, "longitude": 31.0},
    }


def _sensors():
    return [
        {
            "id": 91,
            "name": "PM2.5 sensor",
            "parameter": {"id": 2, "name": "pm25", "units": "µg/m³"},
            "datetimeLast": {"utc": "2026-12-07T17:00:00Z"},
        }
    ]


def test_builds_location_and_location_scoped_sensor_snapshots():
    snapshots = build_openaq_metadata_snapshots(
        _location(), _sensors(), observed_at_utc=OBSERVED_AT
    )

    assert len(snapshots) == 2
    location, sensor = snapshots
    assert location["entity_type"] == "location"
    assert location["entity_natural_key"] == "openaq:location:352828"
    assert location["attributes"]["timezone"] == "Africa/Cairo"
    assert location["attributes"]["licenses"][0]["name"] == "US Public Domain"
    assert sensor["entity_type"] == "sensor"
    assert sensor["entity_natural_key"] == "openaq:location:352828:sensor:91"
    assert sensor["attributes"]["parameter"]["units"] == "µg/m³"
    assert location["observed_at_utc"] == OBSERVED_AT
    assert location["source_effective_from_utc"] is None
    assert location["source_effective_to_utc"] is None


def test_snapshot_identity_is_deterministic_and_independent_of_observation_time():
    first = build_openaq_metadata_snapshots(
        _location(), _sensors(), observed_at_utc=OBSERVED_AT
    )
    second = build_openaq_metadata_snapshots(
        _location(), _sensors(), observed_at_utc="2026-12-08T18:30:00Z"
    )

    assert first[0]["snapshot_id"] == second[0]["snapshot_id"]
    assert first[0]["snapshot_sha256"] == second[0]["snapshot_sha256"]
    assert first[0]["observed_at_utc"] != second[0]["observed_at_utc"]


def test_metadata_change_creates_a_new_content_snapshot():
    changed = _location()
    changed["owner"] = {"id": 4, "name": "New Owner"}

    original_snapshot = build_openaq_metadata_snapshots(
        _location(), _sensors(), observed_at_utc=OBSERVED_AT
    )[0]
    changed_snapshot = build_openaq_metadata_snapshots(
        changed, _sensors(), observed_at_utc=OBSERVED_AT
    )[0]

    assert original_snapshot["snapshot_id"] != changed_snapshot["snapshot_id"]
    assert original_snapshot["snapshot_sha256"] != changed_snapshot["snapshot_sha256"]


def test_sensor_identity_is_scoped_to_its_location():
    first = build_openaq_metadata_snapshots(
        _location(), _sensors(), observed_at_utc=OBSERVED_AT
    )[1]
    other_location = _location()
    other_location["id"] = 999
    second = build_openaq_metadata_snapshots(
        other_location, _sensors(), observed_at_utc=OBSERVED_AT
    )[1]

    assert first["entity_natural_key"] != second["entity_natural_key"]


@pytest.mark.parametrize(
    "observed_at",
    [
        "2026-12-07T18:30:00",
        "not-a-date",
        "",
        None,
        "2026-12-07T20:30:00+02:00",
    ],
)
def test_rejects_missing_naive_invalid_or_non_utc_observation_time(observed_at):
    with pytest.raises(ValueError):
        build_openaq_metadata_snapshots(
            _location(), _sensors(), observed_at_utc=observed_at
        )


def test_rejects_location_or_sensor_without_identity():
    with pytest.raises(ValueError):
        build_openaq_metadata_snapshots(
            {"name": "No ID"}, [], observed_at_utc=OBSERVED_AT
        )
    with pytest.raises(ValueError):
        build_openaq_metadata_snapshots(
            _location(), [{"name": "No ID"}], observed_at_utc=OBSERVED_AT
        )
