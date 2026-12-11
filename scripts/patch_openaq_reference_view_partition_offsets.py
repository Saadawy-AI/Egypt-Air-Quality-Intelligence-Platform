from pathlib import Path

p = Path("07_Machine_Learning/Evaluation/openaq_reference_view.py")
source = p.read_text(encoding="utf-8")
source = source.replace(
    "        offsets = sorted({\n"
    "            int(value)\n"
    '            for value in group.get("kafka_offset", pd.Series(dtype=object)).tolist()\n'
    "            if value is not None and not pd.isna(value)\n"
    "        })",
    '        partition_values = group.get("kafka_partition", pd.Series([None] * len(group))).tolist()\n'
    '        offset_values = group.get("kafka_offset", pd.Series([None] * len(group))).tolist()\n'
    "        kafka_positions = sorted({\n"
    "            (int(partition), int(offset))\n"
    "            for partition, offset in zip(partition_values, offset_values)\n"
    "            if partition is not None and offset is not None\n"
    "            and not pd.isna(partition) and not pd.isna(offset)\n"
    "        })",
)
source = source.replace(
    '            "distinct_kafka_offsets": int(len(offsets)),\n'
    '            "kafka_offsets_json": json.dumps(offsets),',
    '            "distinct_kafka_partition_offset_positions": int(len(kafka_positions)),\n'
    '            "kafka_partition_offsets_json": json.dumps([\n'
    '                {"partition": partition, "offset": offset}\n'
    "                for partition, offset in kafka_positions\n"
    "            ]),",
)
source = source.replace(
    '            "distinct_kafka_offsets": int(pd.notna(row.get("kafka_offset"))),\n'
    '            "kafka_offsets_json": json.dumps(\n'
    '                [int(row["kafka_offset"])] if pd.notna(row.get("kafka_offset")) else []\n'
    "            ),",
    '            "distinct_kafka_partition_offset_positions": int(\n'
    '                pd.notna(row.get("kafka_partition")) and pd.notna(row.get("kafka_offset"))\n'
    "            ),\n"
    '            "kafka_partition_offsets_json": json.dumps(\n'
    '                [{"partition": int(row["kafka_partition"]), "offset": int(row["kafka_offset"])}]\n'
    '                if pd.notna(row.get("kafka_partition")) and pd.notna(row.get("kafka_offset")) else []\n'
    "            ),",
)
source = source.replace(
    '        "distinct_kafka_offsets", "kafka_offsets_json",',
    '        "distinct_kafka_partition_offset_positions", "kafka_partition_offsets_json",',
)
p.write_text(source, encoding="utf-8")
print("Replaced non-global Kafka offsets with partition-offset identity pairs.")
