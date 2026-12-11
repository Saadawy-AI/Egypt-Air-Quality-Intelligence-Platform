"""Databricks Serverless entrypoint for the Silver AvailableNow pipeline."""

import os
import sys

SPARK_ROOT = "/Workspace/Shared/eaqi/spark"
if SPARK_ROOT not in sys.path:
    sys.path.insert(0, SPARK_ROOT)

os.environ.update(
    {
        "BRONZE_BASE_URI": "abfss://bronze@egypthairqualitylake.dfs.core.windows.net/eaqi",
        "SILVER_BASE_URI": "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi",
        "QUARANTINE_BASE_URI": "abfss://silver@egypthairqualitylake.dfs.core.windows.net/eaqi/quarantine",
        "CHECKPOINT_BASE_URI": "abfss://checkpoints@egypthairqualitylake.dfs.core.windows.net/eaqi",
        "SILVER_TRIGGER_MODE": "available_now",
        "SILVER_PUBLISH_NOTIFICATIONS": "false",
        "SILVER_WATERMARK_DELAY": "48 hours",
    }
)

# Spark Serverless runs on Spark Connect; use the notebook filesystem API.
from storage import configure_dbutils  # noqa: E402

configure_dbutils(dbutils)

from silver.ingestion import main  # noqa: E402

main()
