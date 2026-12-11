import os
from pathlib import Path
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
    root = Path(__file__).resolve().parents[3]
    package_roots = [
        root / "02_Data_Ingestion" / "Collectors",
        root / "02_Data_Ingestion" / "Source_Adapters",
        root / "03_Data_Transport",
        root / "01_Data_Sources",
    ]
    environment = os.environ.copy()
    existing = environment.get("PYTHONPATH")
    paths = [str(path) for path in package_roots]
    if existing:
        paths.append(existing)
    environment["PYTHONPATH"] = os.pathsep.join(paths)

    completed = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
        env=environment,
        cwd=root,
    )

    assert completed.returncode == 0, (
        "ingestion.main must not require the optional ML package when "
        f"forecast-vintage archiving is disabled.\n{completed.stderr}"
    )
