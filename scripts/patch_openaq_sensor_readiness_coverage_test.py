from pathlib import Path

p = Path("testing/unit/ml/test_openaq_sensor_readiness.py")
s = p.read_text(encoding="utf-8")
s = s.replace(
    '"coverage": {"expectedInterval": "01:00:00"},',
    '"coverage": {"expectedInterval": "01:00:00", "expectedCount": 1, "observedCount": 2185, "percentCoverage": 218500.0},',
    1,
)
s = s.replace(
    '    assert row["inventory_latest_event_age_hours"] == 0.846\n',
    '    assert row["inventory_latest_event_age_hours"] == 0.846\n'
    '    assert row["catalogue_percent_coverage_raw"] == 218500.0\n'
    '    assert bool(row["catalogue_percent_coverage_over_100"])\n',
    1,
)
p.write_text(s, encoding="utf-8")
print("Added regression coverage for untrusted raw coverage metadata.")
