from pathlib import Path
import json

root = (
    Path(__file__).resolve().parents[1]
    / "12_Infrastructure_DevOps"
    / "Databricks"
    / "jobs"
)
for name in ("bronze_stream.json", "silver_validation.json", "gold_aggregation.json"):
    path = root / name
    raw = path.read_text(encoding="utf-8")
    raw = raw[: raw.rfind("}") + 1]
    payload = json.loads(raw)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"VALID {name}")
