from streamlit.aqi import classify_project_aqi, classify_us_epa_aqi


def test_official_us_epa_aqi_bands():
    assert classify_us_epa_aqi(0) == "Good"
    assert classify_us_epa_aqi(50) == "Good"
    assert classify_us_epa_aqi(51) == "Moderate"
    assert classify_us_epa_aqi(100) == "Moderate"
    assert classify_us_epa_aqi(101) == "Unhealthy for Sensitive Groups"
    assert classify_us_epa_aqi(151) == "Unhealthy"
    assert classify_us_epa_aqi(201) == "Very Unhealthy"
    assert classify_us_epa_aqi(301) == "Hazardous"


def test_four_platform_display_groups():
    assert classify_project_aqi(50) == "Suitable"
    assert classify_project_aqi(51) == "Moderate"
    assert classify_project_aqi(100) == "Moderate"
    assert classify_project_aqi(101) == "Dangerous"
    assert classify_project_aqi(200) == "Dangerous"
    assert classify_project_aqi(201) == "Very Dangerous"


def test_invalid_aqi_is_not_silently_classified():
    assert classify_project_aqi(None) == "Unavailable"
    assert classify_project_aqi(-1) == "Unavailable"
    assert classify_project_aqi(float("nan")) == "Unavailable"
