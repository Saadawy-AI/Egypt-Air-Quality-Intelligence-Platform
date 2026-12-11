import html
import xml.etree.ElementTree as ET
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
BASE = PROJECT / "docs" / "architecture" / "erd"
OUT = BASE / "Egypt_Air_Quality_Complete_ERD.drawio"
NS = "{http://www.w3.org/2000/svg}"
files = sorted(BASE.glob("0[1-5]_*.svg"))
tables = []
relationships = []
for group, svg in enumerate(files, 1):
    root_svg = ET.parse(svg).getroot()
    for node in root_svg.iter(NS + "g"):
        rects = [x for x in list(node) if x.tag == NS + "rect"]
        texts = [(x.text or "").strip() for x in list(node) if x.tag == NS + "text"]
        if not rects or len(texts) < 8 or rects[0].attrib.get("fill") != "#FFFFFF":
            continue
        title = texts[0]
        if title in ("COLUMN", "POSTGRESQL TYPE", "KEY", "NULL"):
            continue
        try:
            idx = texts.index("COLUMN")
        except ValueError:
            continue
        vals = texts[idx + 4 :]
        cols = []
        for j in range(0, len(vals) - 3, 4):
            name, typ, key, null = vals[j : j + 4]
            if name and typ and key and null:
                cols.append({"name": name, "type": typ, "key": key, "null": null})
        if cols:
            tables.append({"table": title, "group": group, "columns": cols})
    all_text = [(x.text or "").strip() for x in root_svg.iter(NS + "text")]
    if "DECLARED FOREIGN-KEY RELATIONSHIPS" in all_text:
        idx = all_text.index("DECLARED FOREIGN-KEY RELATIONSHIPS")
        for item in all_text[idx + 1 :]:
            if " → " in item and "." in item:
                a, b = [v.strip() for v in item.split("→", 1)]
                if a.count(".") == 1 and b.count(".") == 1:
                    relationships.append((a, b))

if (
    len(tables) != 21
    or sum(len(t["columns"]) for t in tables) != 226
    or len(relationships) != 23
):
    raise RuntimeError(
        f"Unexpected source coverage: tables={len(tables)}, columns={sum(len(t['columns']) for t in tables)}, FKs={len(relationships)}"
    )

colors = {1: "#2463A6", 2: "#7655A6", 3: "#C0782D", 4: "#477B67", 5: "#16858A"}
names = {
    1: "Core Dimensions & Measurements",
    2: "ML Model Governance",
    3: "Forecasting, Risk & Anomalies",
    4: "Platform Operations & Data Pipeline",
    5: "Notification Management",
}
root = ET.Element(
    "mxGraphModel",
    {
        "dx": "2400",
        "dy": "1600",
        "grid": "1",
        "gridSize": "10",
        "guides": "1",
        "tooltips": "1",
        "connect": "1",
        "arrows": "1",
        "fold": "1",
        "page": "1",
        "pageScale": "1",
        "pageWidth": "3300",
        "pageHeight": "3000",
        "math": "0",
        "shadow": "0",
    },
)
rt = ET.SubElement(root, "root")
ET.SubElement(rt, "mxCell", {"id": "0"})
ET.SubElement(rt, "mxCell", {"id": "1", "parent": "0"})
title = ET.SubElement(
    rt,
    "mxCell",
    {
        "id": "title",
        "value": "EGYPT AIR QUALITY INTELLIGENCE PLATFORM — COMPLETE DATABASE ERD",
        "style": "text;html=1;align=center;verticalAlign=middle;fontSize=26;fontStyle=1;fontColor=#173B63;",
        "vertex": "1",
        "parent": "1",
    },
)
ET.SubElement(
    title,
    "mxGeometry",
    {"x": "50", "y": "10", "width": "3150", "height": "55", "as": "geometry"},
)
positions = {}
group_y = {g: 105 for g in range(1, 6)}
for i, t in enumerate(tables, 1):
    g = t["group"]
    x = 55 + (g - 1) * 645
    y = group_y[g]
    color = colors[g]
    rows = [
        f'<tr><td colspan="4" style="background-color:{color};color:#ffffff;font-weight:bold;font-size:16px;padding:8px">{html.escape(t["table"])}<br/><span style="font-size:10px">GROUP {g}: {html.escape(names[g])}</span></td></tr>',
        '<tr style="background-color:#EAF0F7;font-weight:bold"><td>Column</td><td>PostgreSQL Type</td><td>Key</td><td>NULL</td></tr>',
    ]
    for c in t["columns"]:
        k = c["key"]
        bg = "#EEF6FF" if "PK" in k else ("#F0F9F4" if "FK" in k else "#FFFFFF")
        rows.append(
            f'<tr style="background-color:{bg}"><td>{html.escape(c["name"])}</td><td>{html.escape(c["type"])}</td><td><b>{html.escape(k)}</b></td><td>{html.escape(c["null"])}</td></tr>'
        )
    value = (
        '<table border="0" cellpadding="4" cellspacing="0" width="100%">'
        + "".join(rows)
        + "</table>"
    )
    height = 112 + len(t["columns"]) * 27
    cell = ET.SubElement(
        rt,
        "mxCell",
        {
            "id": "t" + str(i),
            "value": value,
            "style": f"swimlane;startSize=0;horizontal=1;html=1;whiteSpace=wrap;fillColor=#FFFFFF;swimlaneFillColor=#FFFFFF;strokeColor={color};strokeWidth=2;fontSize=13;align=left;verticalAlign=top;spacing=6;",
            "vertex": "1",
            "parent": "1",
        },
    )
    ET.SubElement(
        cell,
        "mxGeometry",
        {
            "x": str(x),
            "y": str(y),
            "width": "570",
            "height": str(height),
            "as": "geometry",
        },
    )
    positions[t["table"]] = "t" + str(i)
    group_y[g] += height + 75
for i, (src, dst) in enumerate(relationships, 1):
    st, sc = src.split(".", 1)
    tt, tc = dst.split(".", 1)
    if st not in positions or tt not in positions:
        continue
    edge = ET.SubElement(
        rt,
        "mxCell",
        {
            "id": "e" + str(i),
            "value": sc,
            "style": "edgeStyle=orthogonalEdgeStyle;orthogonalLoop=1;jettySize=auto;rounded=1;html=1;strokeColor=#64748B;strokeWidth=2;endArrow=ERmany;startArrow=ERmandOne;labelBackgroundColor=#FFFFFF;fontSize=11;",
            "edge": "1",
            "parent": "1",
            "source": positions[st],
            "target": positions[tt],
        },
    )
    ET.SubElement(edge, "mxGeometry", {"relative": "1", "as": "geometry"})
ET.ElementTree(root).write(OUT, encoding="utf-8", xml_declaration=True)
ET.parse(OUT)
print(f"Created {OUT}")
print(
    f"TABLES={len(tables)} COLUMNS={sum(len(t['columns']) for t in tables)} FOREIGN_KEYS={len(relationships)}"
)
print("All source files are read from this project folder; no Downloads dependency.")
