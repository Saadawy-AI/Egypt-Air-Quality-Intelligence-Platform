"""Structural AQI snapshot checks; series size must follow the data, not a magic count."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PAGE_PATH = ROOT / "09_Consumption" / "Streamlit" / "pages" / "01_Live_AQI_Monitoring.py"
TREE = ast.parse(PAGE_PATH.read_text(encoding="utf-8"))

DEFINITION_NAMES = {
    "CURRENT_REQUIRED_COLUMNS",
    "SERIES_REQUIRED_COLUMNS",
    "_validate_snapshot_rows",
}
definitions = []
for node in TREE.body:
    if isinstance(node, ast.Assign):
        names = {target.id for target in node.targets if isinstance(target, ast.Name)}
        if names & DEFINITION_NAMES:
            definitions.append(node)
    elif isinstance(node, ast.FunctionDef) and node.name in DEFINITION_NAMES:
        definitions.append(node)

namespace = {}
exec(
    compile(ast.Module(body=definitions, type_ignores=[]), str(PAGE_PATH), "exec"),
    namespace,
)
validate_snapshot_rows = namespace["_validate_snapshot_rows"]
current_columns = namespace["CURRENT_REQUIRED_COLUMNS"]
series_columns = namespace["SERIES_REQUIRED_COLUMNS"]


def _snapshot_rows(series_count):
    current = []
    for index in range(27):
        row = {column: None for column in current_columns}
        row["governorate_code"] = f"{index + 1:02d}"
        current.append(row)

    series = []
    for index in range(series_count):
        governorate_index = index % 27
        hour_index = index // 27
        row = {column: None for column in series_columns}
        row["governorate_code"] = f"{governorate_index + 1:02d}"
        row["event_time_utc"] = f"hour-{hour_index:04d}"
        series.append(row)
    return current, series


@pytest.mark.parametrize("series_count", [1485, 1917, 1944, 2160])
def test_snapshot_accepts_data_dependent_series_row_counts(series_count):
    current, series = _snapshot_rows(series_count)

    validate_snapshot_rows(current, series)


def test_snapshot_rejects_duplicate_current_governorates():
    current, series = _snapshot_rows(1917)
    current[-1]["governorate_code"] = current[0]["governorate_code"]

    with pytest.raises(ValueError, match="duplicate governorates"):
        validate_snapshot_rows(current, series)


def test_snapshot_rejects_duplicate_governorate_hour_grains():
    current, series = _snapshot_rows(1917)
    series[-1] = dict(series[0])

    with pytest.raises(ValueError, match="duplicate governorate-hour"):
        validate_snapshot_rows(current, series)


def test_snapshot_rejects_missing_required_columns():
    current, series = _snapshot_rows(1917)
    del current[0]["category_code"]

    with pytest.raises(ValueError, match="missing columns"):
        validate_snapshot_rows(current, series)


def test_snapshot_requires_all_27_governorates_in_hourly_series():
    current, series = _snapshot_rows(1917)
    series = [row for row in series if row["governorate_code"] != "27"]

    with pytest.raises(ValueError, match="cover all 27 governorates"):
        validate_snapshot_rows(current, series)
