from pathlib import Path
import shutil

ROOT = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
PAGE = ROOT / "streamlit" / "pages" / "02_CAMS_EAC4_Reanalysis.py"
GEO = (
    ROOT
    / "data"
    / "reference"
    / "geography"
    / "processed"
    / "capmas_governorates_2017_validated.geojson"
)
SHARED_GEO = ROOT / "data" / "analytics" / "capmas_governorates_2017_validated.geojson"

if not GEO.is_file():
    raise FileNotFoundError(GEO)
SHARED_GEO.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(GEO, SHARED_GEO)

source = PAGE.read_text(encoding="utf-8")
if "خريطة PM2.5 التفاعلية للمحافظات" in source:
    raise SystemExit("Map section already exists; refusing duplicate insertion.")
source = source.replace(
    "import pandas as pd\nimport streamlit as st\n",
    "import pandas as pd\nimport pydeck as pdk\nimport streamlit as st\n",
)
anchor = 'st.divider()\nst.subheader("تحليل محافظة محددة")'
block = r"""
st.divider()
st.subheader("خريطة PM2.5 التفاعلية للمحافظات")
st.caption("القيمة المعروضة متوسط قياسات CAMS EAC4 ذات الدقة الزمنية 3 ساعات، مجمعة على مستوى المحافظة.")

map_left, map_right = st.columns([1, 2])
map_dates = sorted(hourly["local_date"].dropna().astype(str).unique().tolist()) if "local_date" in hourly.columns else []
if not map_dates:
    st.warning("لا تتوفر تواريخ محلية في Hourly Gold لبناء الخريطة.")
else:
    with map_left:
        map_date = st.selectbox("تاريخ الخريطة", map_dates, index=len(map_dates) - 1, key="cams_map_date")
        period_labels = ["كل الفترات"]
        period_code_by_label = {}
        if "local_period_code" in hourly.columns:
            period_frame = hourly[["local_period_code"] + (["local_period_label"] if "local_period_label" in hourly.columns else [])].dropna().drop_duplicates()
            for _, row in period_frame.iterrows():
                code = str(row["local_period_code"])
                label = str(row["local_period_label"]) if "local_period_label" in row.index else code
                period_labels.append(label)
                period_code_by_label[label] = code
        map_period = st.selectbox("الفترة المحلية", period_labels, key="cams_map_period")

    map_rows = hourly[hourly["local_date"].astype(str) == str(map_date)].copy()
    if map_period != "كل الفترات" and period_code_by_label:
        map_rows = map_rows[map_rows["local_period_code"].astype(str) == period_code_by_label[map_period]]

    map_rows["governorate_code"] = map_rows["governorate_code"].astype(str).str.zfill(2)
    for col in ["pm25_ug_m3", "spatial_coverage_percent", "effective_grid_cells"]:
        if col in map_rows.columns:
            map_rows[col] = pd.to_numeric(map_rows[col], errors="coerce")
    agg_spec = {"pm25_ug_m3": ("pm25_ug_m3", "mean"), "observations": ("pm25_ug_m3", "count")}
    if "spatial_coverage_percent" in map_rows.columns:
        agg_spec["coverage_pct"] = ("spatial_coverage_percent", "mean")
    if "effective_grid_cells" in map_rows.columns:
        agg_spec["effective_cells"] = ("effective_grid_cells", "mean")
    map_summary = map_rows.groupby("governorate_code", as_index=False).agg(**agg_spec)

    geo_path = Path("/opt/eaqi-analytics/capmas_governorates_2017_validated.geojson")
    if not geo_path.is_file():
        st.error("ملف الحدود الجغرافية CAPMAS غير متاح داخل Streamlit analytics volume.")
    else:
        geo = json.loads(geo_path.read_text(encoding="utf-8"))
        values = map_summary["pm25_ug_m3"].dropna()
        if values.empty:
            st.warning("لا توجد قيم PM2.5 صالحة للفترة المحددة.")
        else:
            vmin, vmax = float(values.min()), float(values.max())
            def pm25_color(value):
                if value is None or pd.isna(value):
                    return [185, 190, 198, 150]
                # Continuous green -> yellow -> orange -> red -> purple ramp.
                stops = [(0.0, (35, 139, 69)), (0.25, (173, 221, 142)),
                         (0.50, (255, 230, 90)), (0.75, (244, 109, 67)),
                         (1.0, (150, 40, 120))]
                t = 0.5 if vmax <= vmin else max(0.0, min(1.0, (float(value) - vmin) / (vmax - vmin)))
                for idx in range(len(stops) - 1):
                    if stops[idx][0] <= t <= stops[idx + 1][0]:
                        t0, c0 = stops[idx]
                        t1, c1 = stops[idx + 1]
                        f = (t - t0) / (t1 - t0)
                        return [int(c0[j] + (c1[j] - c0[j]) * f) for j in range(3)] + [190]
                return [150, 40, 120, 190]

            map_lookup = {str(row["governorate_code"]): row for _, row in map_summary.iterrows()}
            geo_codes = set()
            for feature in geo.get("features", []):
                props = feature.setdefault("properties", {})
                code = str(props.get("governorate_code", "")).strip().zfill(2)
                geo_codes.add(code)
                record = map_lookup.get(code)
                if record is None:
                    props.update({"pm25_value": "No data", "coverage_pct": "—",
                                  "effective_cells": "—", "observations": 0,
                                  "quality_status": "NO_DATA", "fill_rgb": [185, 190, 198, 150]})
                else:
                    val = record.get("pm25_ug_m3")
                    props.update({
                        "pm25_value": round(float(val), 2) if pd.notna(val) else "No data",
                        "coverage_pct": round(float(record.get("coverage_pct", float("nan"))), 1)
                            if pd.notna(record.get("coverage_pct", float("nan"))) else "—",
                        "effective_cells": round(float(record.get("effective_cells", float("nan"))), 2)
                            if pd.notna(record.get("effective_cells", float("nan"))) else "—",
                        "observations": int(record.get("observations", 0)),
                        "quality_status": "COMPLETE" if int(record.get("observations", 0)) == (8 if map_period == "كل الفترات" else 3) else "PARTIAL",
                        "fill_rgb": pm25_color(val),
                    })

            missing_codes = sorted(set(map_lookup) - geo_codes)
            if missing_codes:
                st.error(f"تعذر ربط أكواد المحافظات التالية بحدود CAPMAS: {missing_codes}")
            else:
                expected_obs = 8 if map_period == "كل الفترات" else 3
                complete_count = int((map_summary["observations"] == expected_obs).sum())
                with map_right:
                    st.metric("المحافظات ذات البيانات", f"{map_summary['governorate_code'].nunique()} / 27")
                    st.metric("محافظات مكتملة زمنيًا", f"{complete_count} / 27")
                layer = pdk.Layer(
                    "GeoJsonLayer",
                    data=geo,
                    pickable=True,
                    stroked=True,
                    filled=True,
                    extruded=False,
                    get_fill_color="@@=properties.fill_rgb",
                    get_line_color=[65, 75, 85, 210],
                    line_width_min_pixels=1,
                    auto_highlight=True,
                )
                deck = pdk.Deck(
                    layers=[layer],
                    initial_view_state=pdk.ViewState(
                        latitude=26.8, longitude=29.8, zoom=4.4, pitch=0, bearing=0
                    ),
                    map_style=None,
                    tooltip={
                        "html": (
                            "<b>{governorate_name_en}</b><br/>"
                            "PM2.5: {pm25_value} µg/m³<br/>"
                            "Spatial coverage: {coverage_pct}%<br/>"
                            "Effective grid cells: {effective_cells}<br/>"
                            "Observations: {observations}<br/>"
                            "Temporal status: {quality_status}"
                        ),
                        "style": {"backgroundColor": "white", "color": "#202124"},
                    },
                )
                st.pydeck_chart(deck, width="stretch", height=560)
                st.caption(
                    f"المقياس اللوني نسبي إلى نطاق القيم في الاختيار الحالي: "
                    f"{vmin:.2f}–{vmax:.2f} µg/m³. الرمادي يعني عدم توفر قيمة صالحة."
                )
                st.caption(
                    "التغطية المكانية تصف دعم شبكة CAMS EAC4 الأصلية (0.75°) بعد التجميع المساحي؛ "
                    "ولا تعني دقة مكانية على مستوى الشارع أو قياسات أرضية."
                )

st.divider()
st.subheader("تحليل محافظة محددة")"""
if anchor not in source:
    raise SystemExit("Insertion anchor not found; page left unchanged.")
source = source.replace(anchor, block, 1)
PAGE.write_text(source, encoding="utf-8")
print("UPDATED", PAGE)
print("COPIED", SHARED_GEO, SHARED_GEO.stat().st_size)
print("MAP_SECTION_INSERTED", source.count("خريطة PM2.5 التفاعلية للمحافظات"))
