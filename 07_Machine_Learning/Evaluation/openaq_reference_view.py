"""Build a lossless, versioned OpenAQ station-reference view from Bronze rows.

This module never deletes source records, resolves conflicting values, promotes
labels, or establishes point-in-time provider availability.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Any

import pandas as pd


BRONZE_REQUIRED = {
    "station_id",
    "location_id",
    "pollutant_code",
    "valid_time_utc",
    "value_standardized",
    "unit",
}
STATION_REQUIRED = {
    "station_id",
    "pollutant_code",
    "valid_time_utc",
    "value_standardized",
    "unit",
}


def normalize_pollutant(value: Any) -> str | None:
    """Return canonical PM target codes; ignore non-PM sensor variables."""
    raw = str(value or "").strip().upper().replace(" ", "")
    aliases = {
        "PM25": "PM25",
        "PM2.5": "PM25",
        "PM2_5": "PM25",
        "PM10": "PM10",
    }
    return aliases.get(raw)


def normalize_unit(value: Any) -> str:
    """Normalize spelling aliases only; never convert physical units."""
    raw = str(value or "").strip().casefold().replace("μ", "µ")
    normalized = raw.replace(" ", "").replace("³", "3")
    aliases = {
        "µg/m3": "ug/m3",
        "μg/m3": "ug/m3",
        "ug/m3": "ug/m3",
        "µgm-3": "ug/m3",
        "ugm-3": "ug/m3",
    }
    return aliases.get(normalized, normalized)


def _utc_key(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    parsed = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.isoformat()


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return False
    return str(value).strip().casefold() in {"true", "1", "yes"}


def _unique_sorted(values) -> list[str]:
    cleaned = {
        str(value) for value in values if value is not None and not pd.isna(value)
    }
    return sorted(cleaned)


def _value_variant(value: Any, unit: Any) -> tuple[float | None, str]:
    parsed = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    number = None if pd.isna(parsed) else round(float(parsed), 8)
    return number, normalize_unit(unit)


def _variant_label(variant: tuple[float | None, str]) -> dict[str, Any]:
    return {"value": variant[0], "unit": variant[1]}


def _stable_group_id(key: tuple[str, str, str, str]) -> str:
    payload = json.dumps(key, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_openaq_reference_view(
    bronze: pd.DataFrame,
    historical_station: pd.DataFrame,
    spatial_evidence: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Group repeated sensor-time PM2.5/PM10 copies without losing provenance.

    Group grain is station x location x pollutant x valid time. Every distinct
    value/unit variant remains present in JSON columns. Historical-panel
    comparison is exact on station, pollutant, UTC event time, numeric value,
    and normalized equivalent unit spelling.
    """
    missing_bronze = sorted(BRONZE_REQUIRED - set(bronze.columns))
    missing_station = sorted(STATION_REQUIRED - set(historical_station.columns))
    if missing_bronze:
        raise ValueError(f"Bronze panel missing required columns: {missing_bronze}")
    if missing_station:
        raise ValueError(
            f"Historical station panel missing required columns: {missing_station}"
        )

    b = bronze.copy()
    s = historical_station.copy()
    b["pollutant_norm"] = b["pollutant_code"].map(normalize_pollutant)
    s["pollutant_norm"] = s["pollutant_code"].map(normalize_pollutant)
    b = b.loc[b["pollutant_norm"].notna()].copy()
    s = s.loc[s["pollutant_norm"].notna()].copy()

    b["station_key"] = b["station_id"].astype("string").fillna("")
    b["location_key"] = b["location_id"].astype("string").fillna("")
    b["event_time_key"] = b["valid_time_utc"].map(_utc_key)
    s["station_key"] = s["station_id"].astype("string").fillna("")
    s["location_key"] = (
        s["location_id"].astype("string").fillna("")
        if "location_id" in s.columns
        else ""
    )
    s["event_time_key"] = s["valid_time_utc"].map(_utc_key)

    # Invalid event-time/identity rows cannot be safely grouped. Keep them as
    # explicit unresolved reference rows instead of silently dropping them.
    b["identity_missing"] = (
        b["station_key"].eq("")
        | b["event_time_key"].isna()
        | b["pollutant_norm"].isna()
    )
    s["identity_missing"] = (
        s["station_key"].eq("")
        | s["event_time_key"].isna()
        | s["pollutant_norm"].isna()
    )

    historical_variants: dict[tuple[str, str, str], set[tuple[float | None, str]]] = (
        defaultdict(set)
    )
    historical_row_counts: dict[tuple[str, str, str], int] = defaultdict(int)
    for row in s.loc[~s["identity_missing"]].to_dict(orient="records"):
        key = (
            str(row["station_key"]),
            str(row["pollutant_norm"]),
            str(row["event_time_key"]),
        )
        historical_variants[key].add(
            _value_variant(row["value_standardized"], row["unit"])
        )
        historical_row_counts[key] += 1

    spatial_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    if spatial_evidence is not None and not spatial_evidence.empty:
        required_spatial = {
            "station_id",
            "location_id",
            "original_axis_match_status",
            "original_axis_name_agreement",
            "axis_order_diagnostic",
            "invalid_geometry_bbox_overlap",
            "original_axis_capmas_governorates",
            "spatial_decision",
        }
        missing_spatial = sorted(required_spatial - set(spatial_evidence.columns))
        if missing_spatial:
            raise ValueError(
                f"Spatial QA artifact missing required columns: {missing_spatial}"
            )
        for item in spatial_evidence.to_dict(orient="records"):
            spatial_key = (str(item["station_id"]), str(item["location_id"]))
            if spatial_key in spatial_lookup:
                raise ValueError(
                    f"Duplicate station/location in spatial QA artifact: {spatial_key}"
                )
            spatial_lookup[spatial_key] = item

    key_columns = ["station_key", "location_key", "pollutant_norm", "event_time_key"]
    output_rows: list[dict[str, Any]] = []
    valid = b.loc[~b["identity_missing"]]
    invalid = b.loc[b["identity_missing"]]

    for key_values, group in valid.groupby(key_columns, dropna=False, sort=True):
        station_id, location_id, pollutant, event_time = map(str, key_values)
        variants = sorted(
            {
                _value_variant(row["value_standardized"], row["unit"])
                for row in group.to_dict(orient="records")
            },
            key=lambda item: (item[1], float("-inf") if item[0] is None else item[0]),
        )
        hist_key = (station_id, pollutant, event_time)
        hist_variants = historical_variants.get(hist_key, set())
        hist_only = sorted(
            hist_variants - set(variants),
            key=lambda item: (item[1], float("-inf") if item[0] is None else item[0]),
        )
        exact_intersection = set(variants) & hist_variants
        coordinate_statuses = _unique_sorted(
            group.get("location_coordinate_qa_status", pd.Series(dtype=object)).tolist()
        )
        spatial_item = spatial_lookup.get((station_id, location_id))
        spatial_axis_diagnostic = (
            str(spatial_item.get("axis_order_diagnostic", "")) if spatial_item else ""
        )
        axis_swap = any(
            _as_bool(value)
            for value in group.get(
                "location_coordinate_axis_swap_suspected",
                pd.Series([False] * len(group)),
            ).tolist()
        ) or any(
            "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP" in value
            for value in coordinate_statuses
        )
        axis_swap = (
            axis_swap
            or "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP" in spatial_axis_diagnostic
        )
        capmas_match_status = (
            str(spatial_item.get("original_axis_match_status"))
            if spatial_item
            else "NO_SPATIAL_EVIDENCE"
        )
        capmas_name_agreement = _as_bool(
            spatial_item.get("original_axis_name_agreement") if spatial_item else False
        )
        capmas_invalid_bbox_overlap = _as_bool(
            spatial_item.get("invalid_geometry_bbox_overlap") if spatial_item else True
        )
        capmas_spatial_pass = (
            capmas_match_status == "UNIQUE_POINT_IN_POLYGON_MATCH"
            and capmas_name_agreement
            and not capmas_invalid_bbox_overlap
            and not axis_swap
        )
        lineage_complete_rows = sum(
            _as_bool(value)
            for value in group.get(
                "lineage_complete", pd.Series([False] * len(group))
            ).tolist()
        )
        retrieval_rows = sum(
            value is not None and not pd.isna(value)
            for value in group.get(
                "retrieved_at_utc", pd.Series([None] * len(group))
            ).tolist()
        )
        availability_rows = sum(
            _as_bool(value)
            for value in group.get(
                "availability_verified", pd.Series([False] * len(group))
            ).tolist()
        )
        response_hashes = _unique_sorted(
            group.get("raw_sha256", pd.Series(dtype=object)).tolist()
        )
        source_ids = _unique_sorted(
            group.get("source_record_id", pd.Series(dtype=object)).tolist()
        )
        partition_values = group.get(
            "kafka_partition", pd.Series([None] * len(group))
        ).tolist()
        offset_values = group.get(
            "kafka_offset", pd.Series([None] * len(group))
        ).tolist()
        kafka_positions = sorted(
            {
                (int(partition), int(offset))
                for partition, offset in zip(partition_values, offset_values)
                if partition is not None
                and offset is not None
                and not pd.isna(partition)
                and not pd.isna(offset)
            }
        )
        # A verified original-axis CAPMAS polygon match supersedes a missing
        # free-text governorate label in the centroid-only ingestion screen.
        coordinate_blocked = axis_swap or not capmas_spatial_pass
        has_conflict = len(variants) > 1 or len(hist_only) > 0
        if has_conflict:
            decision = "QUARANTINE_STATION_TIME_VALUE_CONFLICT"
        elif axis_swap:
            decision = "HOLD_COORDINATE_AXIS_REVIEW"
        elif coordinate_blocked:
            decision = "HOLD_SPATIAL_QUALIFICATION"
        else:
            decision = "REFERENCE_ONLY_SENSOR_QA_AND_LABEL_APPROVAL_PENDING"

        output_rows.append(
            {
                "reference_group_id": _stable_group_id(
                    (station_id, location_id, pollutant, event_time)
                ),
                "station_id": station_id,
                "location_id": location_id,
                "pollutant_code": pollutant,
                "valid_time_utc": event_time,
                "bronze_variable_rows": int(len(group)),
                "distinct_value_unit_variants": int(len(variants)),
                "value_variants_json": json.dumps(
                    [_variant_label(item) for item in variants],
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                "has_bronze_internal_conflict": bool(len(variants) > 1),
                "historical_station_rows": int(historical_row_counts.get(hist_key, 0)),
                "historical_distinct_value_unit_variants": int(len(hist_variants)),
                "historical_variants_json": json.dumps(
                    [
                        _variant_label(item)
                        for item in sorted(
                            hist_variants,
                            key=lambda x: (
                                x[1],
                                float("-inf") if x[0] is None else x[0],
                            ),
                        )
                    ],
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                "historical_only_variants_json": json.dumps(
                    [_variant_label(item) for item in hist_only],
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                "has_exact_historical_variant_match": bool(exact_intersection),
                "has_historical_only_variants": bool(hist_only),
                "all_bronze_variants_in_historical": bool(variants)
                and set(variants).issubset(hist_variants),
                "has_partial_historical_value_set_conflict": bool(
                    exact_intersection and hist_only
                ),
                "distinct_kafka_partition_offset_positions": int(len(kafka_positions)),
                "kafka_partition_offsets_json": json.dumps(
                    [
                        {"partition": partition, "offset": offset}
                        for partition, offset in kafka_positions
                    ]
                ),
                "distinct_source_record_ids": int(len(source_ids)),
                "source_record_ids_json": json.dumps(source_ids),
                "distinct_raw_response_hashes": int(len(response_hashes)),
                "raw_response_sha256s_json": json.dumps(response_hashes),
                "lineage_complete_rows": int(lineage_complete_rows),
                "retrieval_timestamp_rows": int(retrieval_rows),
                "provider_availability_verified_rows": int(availability_rows),
                "coordinate_qa_statuses_json": json.dumps(coordinate_statuses),
                "coordinate_axis_swap_suspected": bool(axis_swap),
                "capmas_spatial_evidence_available": bool(spatial_item),
                "capmas_original_axis_match_status": capmas_match_status,
                "capmas_original_axis_name_agreement": bool(capmas_name_agreement),
                "capmas_original_axis_governorates": (
                    str(spatial_item.get("original_axis_capmas_governorates"))
                    if spatial_item
                    else None
                ),
                "capmas_axis_order_diagnostic": spatial_axis_diagnostic or None,
                "capmas_spatial_decision": (
                    str(spatial_item.get("spatial_decision"))
                    if spatial_item
                    else "NO_SPATIAL_EVIDENCE"
                ),
                "decision": decision,
                "candidate_label_eligible": False,
                "operational_pit_eligible": False,
            }
        )

    # Keep malformed identity rows in a separate explicit quarantine set.
    invalid_rows = []
    for row in invalid.to_dict(orient="records"):
        invalid_rows.append(
            {
                "reference_group_id": None,
                "station_id": str(row.get("station_id") or ""),
                "location_id": str(row.get("location_id") or ""),
                "pollutant_code": row.get("pollutant_norm"),
                "valid_time_utc": _utc_key(row.get("valid_time_utc")),
                "bronze_variable_rows": 1,
                "distinct_value_unit_variants": 1,
                "value_variants_json": json.dumps(
                    [
                        _variant_label(
                            _value_variant(
                                row.get("value_standardized"), row.get("unit")
                            )
                        )
                    ]
                ),
                "has_bronze_internal_conflict": False,
                "historical_station_rows": 0,
                "historical_distinct_value_unit_variants": 0,
                "historical_variants_json": "[]",
                "historical_only_variants_json": "[]",
                "has_exact_historical_variant_match": False,
                "has_historical_only_variants": False,
                "all_bronze_variants_in_historical": False,
                "has_partial_historical_value_set_conflict": False,
                "distinct_kafka_partition_offset_positions": int(
                    pd.notna(row.get("kafka_partition"))
                    and pd.notna(row.get("kafka_offset"))
                ),
                "kafka_partition_offsets_json": json.dumps(
                    [
                        {
                            "partition": int(row["kafka_partition"]),
                            "offset": int(row["kafka_offset"]),
                        }
                    ]
                    if pd.notna(row.get("kafka_partition"))
                    and pd.notna(row.get("kafka_offset"))
                    else []
                ),
                "distinct_source_record_ids": int(bool(row.get("source_record_id"))),
                "source_record_ids_json": json.dumps(
                    [str(row["source_record_id"])]
                    if row.get("source_record_id")
                    else []
                ),
                "distinct_raw_response_hashes": int(bool(row.get("raw_sha256"))),
                "raw_response_sha256s_json": json.dumps(
                    [str(row["raw_sha256"])] if row.get("raw_sha256") else []
                ),
                "lineage_complete_rows": int(_as_bool(row.get("lineage_complete"))),
                "retrieval_timestamp_rows": int(pd.notna(row.get("retrieved_at_utc"))),
                "provider_availability_verified_rows": int(
                    _as_bool(row.get("availability_verified"))
                ),
                "coordinate_qa_statuses_json": json.dumps(
                    [str(row["location_coordinate_qa_status"])]
                    if row.get("location_coordinate_qa_status")
                    else []
                ),
                "coordinate_axis_swap_suspected": _as_bool(
                    row.get("location_coordinate_axis_swap_suspected")
                ),
                "capmas_spatial_evidence_available": False,
                "capmas_original_axis_match_status": "NO_SPATIAL_EVIDENCE",
                "capmas_original_axis_name_agreement": False,
                "capmas_original_axis_governorates": None,
                "capmas_axis_order_diagnostic": None,
                "capmas_spatial_decision": "NO_SPATIAL_EVIDENCE",
                "decision": "QUARANTINE_INVALID_EVENT_IDENTITY",
                "candidate_label_eligible": False,
                "operational_pit_eligible": False,
            }
        )
    output_rows.extend(invalid_rows)

    columns = [
        "reference_group_id",
        "station_id",
        "location_id",
        "pollutant_code",
        "valid_time_utc",
        "bronze_variable_rows",
        "distinct_value_unit_variants",
        "value_variants_json",
        "has_bronze_internal_conflict",
        "historical_station_rows",
        "historical_distinct_value_unit_variants",
        "historical_variants_json",
        "historical_only_variants_json",
        "has_exact_historical_variant_match",
        "has_historical_only_variants",
        "all_bronze_variants_in_historical",
        "has_partial_historical_value_set_conflict",
        "distinct_kafka_partition_offset_positions",
        "kafka_partition_offsets_json",
        "distinct_source_record_ids",
        "source_record_ids_json",
        "distinct_raw_response_hashes",
        "raw_response_sha256s_json",
        "lineage_complete_rows",
        "retrieval_timestamp_rows",
        "provider_availability_verified_rows",
        "coordinate_qa_statuses_json",
        "coordinate_axis_swap_suspected",
        "capmas_spatial_evidence_available",
        "capmas_original_axis_match_status",
        "capmas_original_axis_name_agreement",
        "capmas_original_axis_governorates",
        "capmas_axis_order_diagnostic",
        "capmas_spatial_decision",
        "decision",
        "candidate_label_eligible",
        "operational_pit_eligible",
    ]
    view = pd.DataFrame(output_rows, columns=columns)
    if not view.empty:
        view = view.sort_values(
            ["station_id", "valid_time_utc", "pollutant_code"],
            kind="stable",
            na_position="last",
        ).reset_index(drop=True)

    variant_keys = {
        (
            str(row["station_key"]),
            str(row["location_key"]),
            str(row["pollutant_norm"]),
            str(row["event_time_key"]),
            *_value_variant(row["value_standardized"], row["unit"]),
        )
        for row in valid.to_dict(orient="records")
    }
    summary = {
        "status": "OPENAQ_STATION_REFERENCE_VIEW_BUILT",
        "bronze_pm25_pm10_variable_rows": int(len(b)),
        "reference_event_groups": int(len(view)),
        "distinct_station_ids": int(view["station_id"].nunique())
        if not view.empty
        else 0,
        "distinct_location_ids": int(view["location_id"].nunique())
        if not view.empty
        else 0,
        "distinct_measurement_variant_grains": int(len(variant_keys) + len(invalid)),
        "invalid_event_identity_rows": int(len(invalid)),
        "bronze_duplicate_transport_copies_beyond_one_per_variant": int(
            max(0, len(valid) - len(variant_keys))
        ),
        "event_groups_with_bronze_value_conflicts": int(
            view["has_bronze_internal_conflict"].sum()
        )
        if not view.empty
        else 0,
        "event_groups_with_historical_only_variants": int(
            view["has_historical_only_variants"].sum()
        )
        if not view.empty
        else 0,
        "event_groups_with_partial_historical_value_set_conflicts": int(
            view["has_partial_historical_value_set_conflict"].sum()
        )
        if not view.empty
        else 0,
        "event_groups_with_axis_swap_flags": int(
            view["coordinate_axis_swap_suspected"].sum()
        )
        if not view.empty
        else 0,
        "event_groups_with_spatial_evidence": int(
            view["capmas_spatial_evidence_available"].sum() if not view.empty else 0
        ),
        "event_groups_with_verified_original_axis_capmas_match": int(
            (
                view["capmas_original_axis_match_status"].eq(
                    "UNIQUE_POINT_IN_POLYGON_MATCH"
                )
                & view["capmas_original_axis_name_agreement"]
                & ~view["coordinate_axis_swap_suspected"]
            ).sum()
            if not view.empty
            else 0
        ),
        "event_groups_with_original_axis_capmas_spatial_block": int(
            (
                view["capmas_original_axis_match_status"].ne(
                    "UNIQUE_POINT_IN_POLYGON_MATCH"
                )
                | ~view["capmas_original_axis_name_agreement"]
                | view["coordinate_axis_swap_suspected"]
            ).sum()
            if not view.empty
            else 0
        ),
        "event_groups_with_response_lineage": int(
            view["lineage_complete_rows"].gt(0).sum()
        )
        if not view.empty
        else 0,
        "event_groups_with_provider_availability_verified": int(
            view["provider_availability_verified_rows"].gt(0).sum()
        )
        if not view.empty
        else 0,
        "candidate_labels_promoted": 0,
        "operational_pit_eligible_groups": 0,
        "source_panel_mutated": False,
        "source_rows_deleted": 0,
        "conflicts_resolved": 0,
    }
    return view, summary
