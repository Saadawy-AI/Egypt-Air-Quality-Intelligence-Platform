from datetime import datetime, timezone
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ingestion.utils.openaq_silver_reader import read_openaq_silver_projection


def _write(
    path, *, include_legacy_fields, record_id="openaq:1:pm25:2026-12-01T00:00:00Z"
):
    fields = {
        "record_id": [record_id],
        "timestamp": ["2026-12-01T00:00:00Z"],
        "event_time": [datetime(2026, 12, 1, tzinfo=timezone.utc)],
        "data": [[("pollutant", "pm25"), ("value", "12.5"), ("unit", "µg/m³")]],
        "metadata": [
            [
                ("location_id", "10"),
                ("location_name", "Test Station"),
                ("locality", "Downtown"),
                ("sensor_id", "20"),
                ("sensor_name", "PM2.5 sensor"),
                ("sensor_parameter_display_name", "PM2.5"),
                ("sensor_parameter_units", "µg/m³"),
                ("location_timezone", "Africa/Cairo"),
                ("location_is_monitor", "false"),
                ("location_is_mobile", "false"),
                (
                    "location_provider_json",
                    json.dumps({"id": 66, "name": "AirGradient"}),
                ),
                (
                    "location_owner_json",
                    json.dumps({"id": 4136812, "name": "Walkthru Earth"}),
                ),
                (
                    "location_licenses_json",
                    json.dumps(
                        [
                            {
                                "id": 41,
                                "name": "CC BY 4.0",
                                "attribution": {"name": "Walkthru Earth", "url": None},
                            }
                        ]
                    ),
                ),
            ]
        ],
        "governorate": ["Cairo"],
        "latitude": [30.0],
        "longitude": [31.0],
    }
    schema = pa.schema(
        [
            pa.field("record_id", pa.string(), nullable=include_legacy_fields),
            pa.field("timestamp", pa.string()),
            pa.field(
                "event_time",
                pa.timestamp("us" if include_legacy_fields else "ns", tz="UTC"),
            ),
            pa.field("data", pa.map_(pa.string(), pa.string())),
            pa.field("metadata", pa.map_(pa.string(), pa.string())),
            pa.field("governorate", pa.string()),
            pa.field("latitude", pa.float64()),
            pa.field("longitude", pa.float64()),
        ]
    )
    if include_legacy_fields:
        fields["ingestion_date"] = [datetime(2026, 12, 1).date()]
        fields["batch_id"] = ["legacy-batch"]
        schema = schema.append(pa.field("ingestion_date", pa.date32()))
        schema = schema.append(pa.field("batch_id", pa.string()))
    pq.write_table(pa.Table.from_pydict(fields, schema=schema), path)


def test_projection_unifies_streaming_and_historical_schema_variants(tmp_path):
    streaming = tmp_path / "streaming.parquet"
    historical = tmp_path / "historical.parquet"
    _write(streaming, include_legacy_fields=False)
    _write(
        historical,
        include_legacy_fields=True,
        record_id="openaq:2:pm25:2026-12-01T01:00:00Z",
    )
    table = read_openaq_silver_projection([streaming, historical])
    assert table.num_rows == 2
    assert table.column("source_metric").to_pylist() == ["pm25", "pm25"]
    assert table.column("source_value").to_pylist() == [12.5, 12.5]
    assert table.column("source_location_id").to_pylist() == ["10", "10"]
    assert table.column("is_monitor").to_pylist() == [False, False]
    assert table.column("source_timezone").to_pylist() == [
        "Africa/Cairo",
        "Africa/Cairo",
    ]
    assert table.column("provider_name").to_pylist() == ["AirGradient", "AirGradient"]
    assert table.column("owner_name").to_pylist() == [
        "Walkthru Earth",
        "Walkthru Earth",
    ]
    assert table.column("license_name").to_pylist() == ["CC BY 4.0", "CC BY 4.0"]
    assert table.column("license_attribution").to_pylist() == [
        "Walkthru Earth",
        "Walkthru Earth",
    ]
    assert table.column("source_sensor_name").to_pylist() == [
        "PM2.5 sensor",
        "PM2.5 sensor",
    ]
    assert table.column("batch_id").to_pylist() == [None, "legacy-batch"]
    assert table.column("license_metadata_json").to_pylist()[0] == (
        '[{"attribution":{"name":"Walkthru Earth","url":null},"id":41,"name":"CC BY 4.0"}]'
    )


def test_projection_supports_legacy_flattened_provenance_fields(tmp_path):
    path = tmp_path / "legacy.parquet"
    _write(path, include_legacy_fields=False)
    table = pq.read_table(path)
    rows = table.to_pylist()
    metadata = dict(rows[0]["metadata"])
    metadata.update(
        {
            "provider_name": "Legacy Provider",
            "owner_name": "Legacy Owner",
            "timezone": "UTC",
            "is_monitor": "true",
            "license_name": "Legacy License",
            "license_attribution": "Legacy Attribution",
        }
    )
    metadata = [
        [
            (key, value)
            for key, value in metadata.items()
            if key
            not in {
                "location_provider_json",
                "location_owner_json",
                "location_licenses_json",
                "location_timezone",
                "location_is_monitor",
            }
        ]
    ]
    pq.write_table(
        table.set_column(
            table.schema.get_field_index("metadata"),
            "metadata",
            pa.array(metadata, type=pa.map_(pa.string(), pa.string())),
        ),
        path,
    )
    projected = read_openaq_silver_projection([path])
    assert projected.column("provider_name").to_pylist() == ["Legacy Provider"]
    assert projected.column("owner_name").to_pylist() == ["Legacy Owner"]
    assert projected.column("source_timezone").to_pylist() == ["UTC"]
    assert projected.column("is_monitor").to_pylist() == [True]
    assert projected.column("license_name").to_pylist() == ["Legacy License"]


def test_projection_rejects_malformed_location_provider_json(tmp_path):
    path = tmp_path / "bad-provider.parquet"
    _write(path, include_legacy_fields=False)
    table = pq.read_table(path)
    rows = table.to_pylist()
    metadata = dict(rows[0]["metadata"])
    metadata["location_provider_json"] = "{not-json"
    arr = pa.array(
        [[(key, value) for key, value in metadata.items()]],
        type=pa.map_(pa.string(), pa.string()),
    )
    pq.write_table(
        table.set_column(table.schema.get_field_index("metadata"), "metadata", arr),
        path,
    )
    with pytest.raises(ValueError, match="Invalid JSON.*location_provider_json"):
        read_openaq_silver_projection([path])


def test_projection_rejects_duplicate_record_ids_across_files(tmp_path):
    first = tmp_path / "first.parquet"
    second = tmp_path / "second.parquet"
    _write(first, include_legacy_fields=False)
    _write(second, include_legacy_fields=False)
    with pytest.raises(ValueError, match="Duplicate OpenAQ record_id"):
        read_openaq_silver_projection([first, second])


def test_projection_requires_input_files():
    with pytest.raises(ValueError, match="At least one"):
        read_openaq_silver_projection([])
