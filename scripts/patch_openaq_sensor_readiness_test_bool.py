from pathlib import Path

p = Path("testing/unit/ml/test_openaq_sensor_readiness.py")
s = p.read_text(encoding="utf-8").replace(
    'assert row["is_monitor"] is False', 'assert not bool(row["is_monitor"])'
)
p.write_text(s, encoding="utf-8")
print("Adjusted the test to accept NumPy boolean scalar types.")
