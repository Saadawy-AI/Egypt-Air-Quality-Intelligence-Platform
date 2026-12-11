from pathlib import Path

path = Path("07_Machine_Learning/Evaluation/openaq_reference_view.py")
source = path.read_text(encoding="utf-8")
old = """        "has_historical_only_variants", "all_bronze_variants_in_historical",
        "has_partial_historical_value_set_conflict", "distinct_kafka_offsets", "kafka_offsets_json","""
new = """        "has_historical_only_variants", "all_bronze_variants_in_historical",
        "has_partial_historical_value_set_conflict",
        "distinct_kafka_partition_offset_positions", "kafka_partition_offsets_json","""
if old not in source:
    raise RuntimeError("Expected output-column block not found.")
path.write_text(source.replace(old, new, 1), encoding="utf-8")
print("Fixed Kafka partition-offset output columns.")
