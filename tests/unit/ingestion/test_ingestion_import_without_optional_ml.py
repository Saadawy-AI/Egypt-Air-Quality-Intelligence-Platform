import subprocess
import sys


def test_ingestion_main_imports_without_optional_ml_package():
    code = """
import builtins

original_import = builtins.__import__

def reject_optional_ml(name, *args, **kwargs):
    if name == "ml" or name.startswith("ml."):
        raise ModuleNotFoundError("No module named 'ml'")
    return original_import(name, *args, **kwargs)

builtins.__import__ = reject_optional_ml

import ingestion.main

assert callable(ingestion.main.run_ingestion)
"""
    completed = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, (
        "ingestion.main must not require the optional ML package when "
        f"forecast-vintage archiving is disabled.\n{completed.stderr}"
    )
