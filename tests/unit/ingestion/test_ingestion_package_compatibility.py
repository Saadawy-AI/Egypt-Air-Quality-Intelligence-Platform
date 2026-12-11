from pathlib import Path

import ingestion.main
import ingestion.openaq.pipeline


def test_legacy_ingestion_imports_resolve_to_the_new_layer():
    repository_root = Path(__file__).resolve().parents[3]
    expected_package = (
        repository_root / "02_Data_Ingestion" / "Collectors" / "ingestion"
    ).resolve()

    assert Path(ingestion.main.__file__).resolve().is_relative_to(expected_package)
    assert (
        Path(ingestion.openaq.pipeline.__file__)
        .resolve()
        .is_relative_to(expected_package)
    )
