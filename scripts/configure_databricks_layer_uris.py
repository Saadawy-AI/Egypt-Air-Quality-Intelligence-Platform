"""Apply explicit per-layer ADLS roots to Databricks job definitions."""

import json
from pathlib import Path

ROOT = (
    Path(__file__).resolve().parents[1]
    / "12_Infrastructure_DevOps"
    / "Databricks"
    / "jobs"
)
STORAGE = "__STORAGE_ACCOUNT__"
BASE = f"abfss://{{filesystem}}@{STORAGE}.dfs.core.windows.net/eaqi"
UPDATES = {
    "bronze_stream.json": {
        "BRONZE_BASE_URI": BASE.format(filesystem="bronze"),
    },
    "silver_validation.json": {
        "BRONZE_BASE_URI": BASE.format(filesystem="bronze"),
        "SILVER_BASE_URI": BASE.format(filesystem="silver"),
        "QUARANTINE_BASE_URI": BASE.format(filesystem="silver") + "/quarantine",
    },
    "gold_aggregation.json": {
        "SILVER_BASE_URI": BASE.format(filesystem="silver"),
        "GOLD_BASE_URI": BASE.format(filesystem="gold"),
    },
}

for filename, values in UPDATES.items():
    path = ROOT / filename
    payload = json.loads(path.read_text(encoding="utf-8"))
    env = payload["job_clusters"][0]["new_cluster"]["spark_env_vars"]
    env.pop("LAKE_BASE_URI", None)
    env.update(values)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"UPDATED {filename}: {', '.join(values)}")
