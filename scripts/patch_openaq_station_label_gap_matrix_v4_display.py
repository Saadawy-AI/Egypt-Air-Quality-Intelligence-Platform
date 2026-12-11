from pathlib import Path

p = Path("scripts/build_openaq_station_label_gap_matrix_v4.py")
s = p.read_text(encoding="utf-8")
old = '''    for row in matrix:
        historical = (
            f"{row['historical_unique_timestamps']} timestamps; "
            f"max gap {row['historical_max_gap_hours']}h; "
            f"{row['historical_gaps_over_24h']} gaps >24h; "
            f"{row['historical_conflict_groups']} conflicts"
        )
        latest_value = row["catalogue_latest_event_utc"]
        latest = "No catalogue event timestamp" if pd.isna(latest_value) else str(latest_value)
        latest_age = row["catalogue_latest_event_age"] or "n/a"
        max_gap = row["historical_max_gap_hours"]
        max_gap_display = "not available" if pd.isna(max_gap) else f"{float(max_gap):.1f}h"'''
new = '''    for row in matrix:
        max_gap = row["historical_max_gap_hours"]
        max_gap_display = "not available" if pd.isna(max_gap) else f"{float(max_gap):.1f}h"
        historical = (
            f"{row['historical_unique_timestamps']} timestamps; "
            f"max gap {max_gap_display}; "
            f"{row['historical_gaps_over_24h']} gaps >24h; "
            f"{row['historical_conflict_groups']} conflicts"
        )
        latest_value = row["catalogue_latest_event_utc"]
        latest = "No catalogue event timestamp" if pd.isna(latest_value) else str(latest_value)
        latest_age = row["catalogue_latest_event_age"] or "n/a"'''
if old not in s:
    raise RuntimeError("Expected report row block not found")
p.write_text(s.replace(old, new, 1), encoding="utf-8")
print("Fixed no-measurement event display in v4 evidence-gap report.")
