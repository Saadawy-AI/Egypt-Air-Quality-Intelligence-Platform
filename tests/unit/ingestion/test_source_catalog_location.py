from pathlib import Path

from ingestion.sources import catalog as source_catalog


ROOT = Path(__file__).resolve().parents[3]


def test_source_catalog_implementation_resolves_to_canonical_registry_layer() -> None:
    expected = ROOT / "01_Data_Sources" / "Registry" / "catalog.py"
    assert Path(source_catalog.__file__).resolve() == expected.resolve()
