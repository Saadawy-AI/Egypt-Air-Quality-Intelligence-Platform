from pathlib import Path

path = Path("07_Machine_Learning/Evaluation/openaq_reference_view.py")
source = path.read_text(encoding="utf-8")
source = source.replace(
    "    historical_variants: dict[tuple[str, str, str], set[tuple[float | None, str]]] = defaultdict(set)\n"
    '    for row in s.loc[~s["identity_missing"]].to_dict(orient="records"):\n'
    '        key = (str(row["station_key"]), str(row["pollutant_norm"]), str(row["event_time_key"]))\n'
    '        historical_variants[key].add(_value_variant(row["value_standardized"], row["unit"]))',
    "    historical_variants: dict[tuple[str, str, str], set[tuple[float | None, str]]] = defaultdict(set)\n"
    "    historical_row_counts: dict[tuple[str, str, str], int] = defaultdict(int)\n"
    '    for row in s.loc[~s["identity_missing"]].to_dict(orient="records"):\n'
    '        key = (str(row["station_key"]), str(row["pollutant_norm"]), str(row["event_time_key"]))\n'
    '        historical_variants[key].add(_value_variant(row["value_standardized"], row["unit"]))\n'
    "        historical_row_counts[key] += 1",
)
old = """            "historical_station_rows": int(
                sum(
                    1 for row in s.to_dict(orient="records")
                    if str(row["station_key"]) == station_id
                    and str(row["pollutant_norm"]) == pollutant
                    and str(row["event_time_key"]) == event_time
                )
            ),"""
new = """            "historical_station_rows": int(historical_row_counts.get(hist_key, 0)),"""
if old not in source:
    raise RuntimeError("Historical row-count loop was not found for optimization.")
source = source.replace(old, new, 1)
path.write_text(source, encoding="utf-8")
print("Optimized historical event-grain lookup to one pass over the station panel.")
