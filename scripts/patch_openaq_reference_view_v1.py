from pathlib import Path

p = Path("07_Machine_Learning/Evaluation/openaq_reference_view.py")
source = p.read_text(encoding="utf-8")

source = source.replace(
    '            "has_historical_only_variants": bool(hist_only),\n'
    '            "distinct_kafka_offsets": int(len(offsets)),',
    '            "has_historical_only_variants": bool(hist_only),\n'
    '            "all_bronze_variants_in_historical": bool(variants) and set(variants).issubset(hist_variants),\n'
    '            "has_partial_historical_value_set_conflict": bool(exact_intersection and hist_only),\n'
    '            "distinct_kafka_offsets": int(len(offsets)),',
)
source = source.replace(
    '            "has_historical_only_variants": False,\n'
    '            "distinct_kafka_offsets": int(pd.notna(row.get("kafka_offset"))),',
    '            "has_historical_only_variants": False,\n'
    '            "all_bronze_variants_in_historical": False,\n'
    '            "has_partial_historical_value_set_conflict": False,\n'
    '            "distinct_kafka_offsets": int(pd.notna(row.get("kafka_offset"))),',
)
source = source.replace(
    '        "has_historical_only_variants", "distinct_kafka_offsets", "kafka_offsets_json",',
    '        "has_historical_only_variants", "all_bronze_variants_in_historical",\n'
    '        "has_partial_historical_value_set_conflict", "distinct_kafka_offsets", "kafka_offsets_json",',
)
source = source.replace(
    "    summary = {\n"
    '        "status": "OPENAQ_STATION_REFERENCE_VIEW_BUILT",\n'
    '        "bronze_pm25_pm10_variable_rows": int(len(b)),\n'
    '        "reference_event_groups": int(len(view)),\n'
    '        "invalid_event_identity_rows": int(len(invalid)),\n'
    '        "bronze_duplicate_copy_rows_beyond_one_per_event_group": int(\n'
    "            max(0, len(b) - len(valid.groupby(key_columns, dropna=False)) - len(invalid))\n"
    "        ),",
    "    variant_keys = {\n"
    '        (str(row["station_key"]), str(row["location_key"]), str(row["pollutant_norm"]),\n'
    '         str(row["event_time_key"]), *_value_variant(row["value_standardized"], row["unit"]))\n'
    '        for row in valid.to_dict(orient="records")\n'
    "    }\n"
    "    summary = {\n"
    '        "status": "OPENAQ_STATION_REFERENCE_VIEW_BUILT",\n'
    '        "bronze_pm25_pm10_variable_rows": int(len(b)),\n'
    '        "reference_event_groups": int(len(view)),\n'
    '        "distinct_measurement_variant_grains": int(len(variant_keys) + len(invalid)),\n'
    '        "invalid_event_identity_rows": int(len(invalid)),\n'
    '        "bronze_duplicate_transport_copies_beyond_one_per_variant": int(\n'
    "            max(0, len(valid) - len(variant_keys))\n"
    "        ),",
)
source = source.replace(
    '        "event_groups_with_historical_only_variants": int(view["has_historical_only_variants"].sum()) if not view.empty else 0,',
    '        "event_groups_with_historical_only_variants": int(view["has_historical_only_variants"].sum()) if not view.empty else 0,\n'
    '        "event_groups_with_partial_historical_value_set_conflicts": int(view["has_partial_historical_value_set_conflict"].sum()) if not view.empty else 0,',
)
p.write_text(source, encoding="utf-8")
print("Patched reference-view variant-grain and partial-conflict accounting.")
