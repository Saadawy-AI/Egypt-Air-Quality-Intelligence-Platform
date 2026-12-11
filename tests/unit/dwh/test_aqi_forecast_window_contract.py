"""Regression guard for the AQI Gold 24h-history / 48h-forecast boundaries."""

import ast
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PUBLISHER_PATH = (
    ROOT / "04_Big_Data_Processing" / "Gold" / "AQI" / "publish_governorate_aqi_gold.py"
)
SOURCE = PUBLISHER_PATH.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)

NAMES = {
    "MAX_SOURCE_AGE_MINUTES",
    "SOURCE_WINDOW_HEADROOM_HOURS",
    "AQI_HISTORY_HOURS",
    "AQI_FORECAST_HOURS",
    "_aqi_event_window_bounds",
}
definitions = []
for node in TREE.body:
    if isinstance(node, ast.Assign):
        targets = {target.id for target in node.targets if isinstance(target, ast.Name)}
        if targets & NAMES:
            definitions.append(node)
    elif isinstance(node, ast.FunctionDef) and node.name in NAMES:
        definitions.append(node)

namespace = {"timedelta": timedelta}
exec(
    compile(ast.Module(body=definitions, type_ignores=[]), str(PUBLISHER_PATH), "exec"),
    namespace,
)


def test_aqi_gold_window_is_24_hours_of_history_and_48_hours_of_forecast():
    latest_common = datetime(2026, 12, 10, 1, 0, 0)

    history_start, forecast_end = namespace["_aqi_event_window_bounds"](latest_common)

    assert namespace["AQI_HISTORY_HOURS"] == 24
    assert namespace["AQI_FORECAST_HOURS"] == 48
    assert history_start == latest_common - timedelta(hours=24)
    assert forecast_end == latest_common + timedelta(hours=48)


def test_source_prefilter_includes_freshness_headroom_before_final_window_trim():
    assert namespace["MAX_SOURCE_AGE_MINUTES"] == 180
    assert namespace["SOURCE_WINDOW_HEADROOM_HOURS"] == 3
    assert "AQI_HISTORY_HOURS + SOURCE_WINDOW_HEADROOM_HOURS" in SOURCE
    assert "AQI_FORECAST_HOURS + SOURCE_WINDOW_HEADROOM_HOURS" in SOURCE


def test_publisher_enforces_complete_hourly_history_and_forecast():
    assert (
        '_assert_hourly_coverage(history, AQI_HISTORY_HOURS, "24-hour AQI history")'
        in SOURCE
    )
    assert (
        '_assert_hourly_coverage(forecast, AQI_FORECAST_HOURS, "48-hour AQI forecast")'
        in SOURCE
    )
