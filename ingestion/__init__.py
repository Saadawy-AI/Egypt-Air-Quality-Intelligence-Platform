from pathlib import Path

# Temporary compatibility package: keep legacy imports stable during the staged migration.
__path__ = [
    str(
        Path(__file__).resolve().parents[1]
        / "02_Data_Ingestion"
        / "Collectors"
        / "ingestion"
    )
]
