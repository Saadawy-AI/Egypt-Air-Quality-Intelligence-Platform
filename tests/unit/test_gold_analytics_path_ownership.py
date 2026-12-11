from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_gold_publishers_live_in_big_data_gold_layer():
    assert (
        ROOT / "04_Big_Data_Processing/Gold/AQI/publish_governorate_aqi_gold.py"
    ).is_file()
    assert (
        ROOT / "04_Big_Data_Processing/Gold/Monthly/publish_governorate_monthly_gold.py"
    ).is_file()
    assert not (ROOT / "scripts/publish_governorate_aqi_gold.py").exists()
    assert not (ROOT / "scripts/publish_governorate_monthly_gold.py").exists()


def test_aqi_and_aggregation_exports_live_in_analytics_layer():
    assert (
        ROOT / "08_Analytics/AQI_Analytics/export_governorate_aqi_snapshot.py"
    ).is_file()
    assert (
        ROOT / "08_Analytics/Aggregations/export_governorate_ranking_snapshot.py"
    ).is_file()
    assert (
        ROOT / "08_Analytics/Aggregations/export_cams_eac4_gold_snapshot.py"
    ).is_file()
    assert (ROOT / "08_Analytics/Aggregations/run_cams_analytics.py").is_file()


def test_cams_analytics_legacy_launcher_targets_canonical_implementation():
    launcher = (ROOT / "scripts/run_cams_analytics.py").read_text(encoding="utf-8")
    assert "08_Analytics" in launcher
    assert "runpy.run_path" in launcher
