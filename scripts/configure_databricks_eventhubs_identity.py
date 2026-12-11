"""Configure legacy streaming job manifests for Entra-backed Event Hubs access."""

import json
import os
from pathlib import Path

ROOT = (
    Path(__file__).resolve().parents[1]
    / "12_Infrastructure_DevOps"
    / "Databricks"
    / "jobs"
)
STREAMING_JOBS = (
    "bronze_stream.json",
    "silver_validation.json",
    "gold_aggregation.json",
)
NAMESPACE = os.getenv("EVENTHUBS_NAMESPACE", "eaqi-eventhubs-uaenorth-01").strip()
CREDENTIAL = os.getenv(
    "DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL", "eaqi-eventhubs"
).strip()
if not NAMESPACE or not CREDENTIAL:
    raise SystemExit(
        "EVENTHUBS_NAMESPACE and DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL must be non-empty"
    )
for filename in STREAMING_JOBS:
    path = ROOT / filename
    if not path.exists():
        continue
    payload = json.loads(path.read_text(encoding="utf-8"))
    cluster = payload["job_clusters"][0]["new_cluster"]
    cluster["spark_version"] = "16.4.x-scala2.12"
    env = cluster.setdefault("spark_env_vars", {})
    env["KAFKA_BROKER_KIND"] = "eventhubs"
    env["EVENTHUBS_NAMESPACE"] = NAMESPACE
    env["DATABRICKS_EVENTHUBS_SERVICE_CREDENTIAL"] = CREDENTIAL
    env.pop("EVENTHUBS_CONNECTION_STRING", None)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"CONFIGURED {filename}: Runtime 16.4 LTS + UC service credential {CREDENTIAL}"
    )
