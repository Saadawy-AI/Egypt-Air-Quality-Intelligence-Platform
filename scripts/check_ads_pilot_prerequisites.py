import os
import pathlib
import shutil
import subprocess

keys = [
    "AZURE_TENANT_ID",
    "AZURE_CLIENT_ID",
    "AZURE_CLIENT_SECRET",
    "AZURE_STORAGE_ACCOUNT",
    "AZURE_STORAGE_CONNECTION_STRING",
    "CAMS_API_KEY",
    "CDSAPI_URL",
    "CDSAPI_KEY",
]
print("ENV PRESENCE ONLY")
for key in keys:
    print(f"{key}={'SET' if os.getenv(key) else 'NOT_SET'}")

env_file = pathlib.Path(".env")
print("LOCAL ENV KEY NAMES ONLY")
if env_file.exists():
    for line in env_file.read_text(errors="ignore").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key = line.split("=", 1)[0].strip()
        if any(
            token in key.upper()
            for token in ("AZURE", "CAMS", "CDS", "ADS", "STORAGE", "DATABRICKS")
        ):
            print(key)
else:
    print("NO_LOCAL_ENV_FILE")

print("AZ CLI:", "INSTALLED" if shutil.which("az") else "NOT_INSTALLED")
print("RELEVANT FILES")
for folder in ("scripts", "docs", "infra"):
    root = pathlib.Path(folder)
    if root.exists():
        for path in root.rglob("*"):
            if path.is_file() and any(
                t in path.name.lower() for t in ("cams", "ads", "eac4")
            ):
                print(path)

print("GIT STATUS")
subprocess.run(["git", "status", "--short"], check=False)
