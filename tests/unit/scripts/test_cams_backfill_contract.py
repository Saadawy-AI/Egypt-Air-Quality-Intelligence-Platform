from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "backfill_cams_monthly_daily.py"


def _source() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_backfill_uses_repository_relative_root_and_configurable_geometry() -> None:
    source = _source()
    tree = ast.parse(source)
    root_assignment = next(
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "ROOT" for target in node.targets)
    )

    assert ast.unparse(root_assignment.value) == "Path(__file__).resolve().parents[1]"
    assert 'os.getenv("EAQI_CAPMAS_GEOJSON_PATH", "").strip()' in source
    assert "capmas_governorates_2017_validated.geojson" in source
    assert "D:\\\\Projects\\\\egypt_air_quality" not in source
    assert '"file": str(GEO.relative_to(ROOT)) if GEO.is_relative_to(ROOT) else str(GEO)' in source


def test_backfill_records_native_and_api_served_cams_cadence_separately() -> None:
    source = _source()
    tree = ast.parse(source)

    assert 'api_served_seconds = int(model_meta["temporal_resolution_seconds"])' in source
    assert "if api_served_seconds != 3600:" in source
    assert '"documented_native_temporal_resolution_seconds": 10800' in source
    assert '"api_served_temporal_resolution_seconds": api_served_seconds' in source
    assert "native_seconds" not in source
