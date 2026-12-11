"""Create ignored, independent credentials for the OLTP operations database."""

from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]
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
