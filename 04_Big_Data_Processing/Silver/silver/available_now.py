"""Databricks Serverless entrypoint for the Silver AvailableNow pipeline."""

import os
import sys

SPARK_ROOT = "/Workspace/Shared/eaqi/spark"
SHARED_ROOT = os.path.dirname(SPARK_ROOT)
for _path in (SHARED_ROOT, SPARK_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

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
from spark.storage import configure_dbutils  # noqa: E402

configure_dbutils(dbutils)

from .ingestion import main  # noqa: E402

main()
