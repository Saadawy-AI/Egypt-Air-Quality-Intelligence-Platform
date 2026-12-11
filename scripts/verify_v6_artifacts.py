import os
import runpy

os.environ["EAQI_MULTISOURCE_PANEL_OUTPUT"] = "data/processed/ml_multisource_v6"
runpy.run_path("scripts/verify_canonical_adapter_parquet.py", run_name="__main__")
