"""Create ignored, independent credentials for the OLTP operations database."""

from pathlib import Path
import secrets

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
TARGET = ROOT / ".env.oltp"


def main() -> int:
    if TARGET.exists():
        print(".env.oltp already exists; leaving it unchanged.")
        return 0
    password = secrets.token_urlsafe(48)
    TARGET.write_text(
        "OPERATIONS_DB_PASSWORD=" + password + "\n" + "PGPASSWORD=" + password + "\n",
        encoding="utf-8",
    )
    print(
        "Created ignored .env.oltp with an independent operations_app password. Values were not displayed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
