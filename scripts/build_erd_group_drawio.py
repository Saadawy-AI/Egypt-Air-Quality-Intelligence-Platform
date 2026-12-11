"""Build the OLTP-only operations ERD from 12_Infrastructure_DevOps/PostgreSQL/oltp/schema.sql."""

import html
import re
import xml.etree.ElementTree as ET
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SCHEMA = PROJECT / "12_Infrastructure_DevOps" / "PostgreSQL" / "oltp" / "schema.sql"
OUT = PROJECT / "docs" / "architecture" / "erd" / "OLTP_OPERATIONS_ERD.drawio"

sql = SCHEMA.read_text(encoding="utf-8")
tables = {}
relationships = []

for match in re.finditer(
    r"CREATE TABLE IF NOT EXISTS public\.(\w+)\s*\((.*?)\n\);",
    sql,
    re.S | re.I,
):
    table_name, body = match.groups()
    columns = []
    for raw in body.splitlines():
        line = raw.strip().rstrip(",")
        if (
            not line
            or line.startswith("--")
            or line.upper().startswith(("CHECK ", "CONSTRAINT "))
        ):
            continue
        parsed = re.match(r"([a-zA-Z_][a-zA-Z0-9_]*)\s+(.+)", line)
        if not parsed:
            continue
        name, definition = parsed.groups()
        if definition.upper().startswith(
            ("PRIMARY KEY", "FOREIGN KEY", "UNIQUE ", "CHECK ")
        ):
            continue
        key = (
            "PK"
            if "PRIMARY KEY" in definition.upper()
            else ("FK" if "REFERENCES public." in definition else "")
        )
        columns.append(
            {
                "name": name,
                "type": definition.split()[0],
                "key": key,
                "null": "NOT NULL" if "NOT NULL" in definition.upper() else "NULL",
            }
        )
        fk = re.search(r"REFERENCES public\.(\w+)\s*\((\w+)\)", definition, re.I)
        if fk:
            relationships.append((table_name, name, fk.group(1), fk.group(2)))
    tables[table_name] = columns

expected = {
    "platform_migrations",
    "anomaly_alerts",
    "service_registry",
    "service_status_events",
    "control_action_audit",
    "notification_recipients",
    "notification_preferences",
    "notification_events",
    "notification_deliveries",
    "notification_delivery_attempts",
}
if set(tables) != expected:
    raise SystemExit(
        f"OLTP ERD coverage mismatch: expected={sorted(expected)} actual={sorted(tables)}"
    )

groups = {
    "Ingestion & Reconciliation": ["platform_migrations"],
    "Platform Operations": [
        "service_registry",
        "service_status_events",
        "control_action_audit",
    ],
    "Alerts & Notifications": [
        "anomaly_alerts",
        "notification_recipients",
        "notification_preferences",
        "notification_events",
        "notification_deliveries",
        "notification_delivery_attempts",
    ],
}
colors = ["#2463A6", "#477B67", "#16858A"]

model = ET.Element(
    "mxGraphModel",
    {
        "dx": "1800",
        "dy": "1200",
        "grid": "1",
        "gridSize": "10",
        "guides": "1",
        "tooltips": "1",
        "connect": "1",
        "arrows": "1",
        "fold": "1",
        "page": "1",
        "pageScale": "1",
        "pageWidth": "2200",
        "pageHeight": "2400",
        "math": "0",
        "shadow": "0",
    },
)
root = ET.SubElement(model, "root")
ET.SubElement(root, "mxCell", {"id": "0"})
ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})
title = ET.SubElement(
    root,
    "mxCell",
    {
        "id": "title",
        "value": "EGYPT AIR QUALITY — OLTP OPERATIONS DATABASE",
        "style": "text;html=1;align=center;verticalAlign=middle;fontSize=24;fontStyle=1;fontColor=#173B63;",
        "vertex": "1",
        "parent": "1",
    },
)
ET.SubElement(
    title,
    "mxGeometry",
    {
        "x": "40",
        "y": "15",
        "width": "2050",
        "height": "55",
        "as": "geometry",
    },
)

positions = {}
y = 100
for group_index, (group_name, names) in enumerate(groups.items()):
    color = colors[group_index]
    x = 55 + group_index * 700
    group_y = y
    for index, name in enumerate(names):
        rows = [
            f'<tr><td colspan="4" style="background-color:{color};color:#ffffff;font-weight:bold;font-size:15px;padding:8px">{html.escape(name)}</td></tr>',
            '<tr style="background-color:#EAF0F7;font-weight:bold"><td>Column</td><td>Type</td><td>Key</td><td>NULL</td></tr>',
        ]
        for column in tables[name]:
            background = (
                "#EEF6FF"
                if column["key"] == "PK"
                else ("#F0F9F4" if column["key"] == "FK" else "#FFFFFF")
            )
            rows.append(
                f'<tr style="background-color:{background}"><td>{html.escape(column["name"])}</td>'
                f"<td>{html.escape(column['type'])}</td><td><b>{html.escape(column['key'])}</b></td>"
                f"<td>{column['null']}</td></tr>"
            )
        value = (
            '<table border="0" cellpadding="4" cellspacing="0" width="100%">'
            + "".join(rows)
            + "</table>"
        )
        height = 95 + len(tables[name]) * 25
        cell_id = f"table_{name}"
        cell = ET.SubElement(
            root,
            "mxCell",
            {
                "id": cell_id,
                "value": value,
                "style": f"swimlane;startSize=0;horizontal=1;html=1;whiteSpace=wrap;fillColor=#FFFFFF;strokeColor={color};strokeWidth=2;fontSize=13;align=left;verticalAlign=top;spacing=6;",
                "vertex": "1",
                "parent": "1",
            },
        )
        ET.SubElement(
            cell,
            "mxGeometry",
            {
                "x": str(x),
                "y": str(group_y),
                "width": "620",
                "height": str(height),
                "as": "geometry",
            },
        )
        positions[name] = cell_id
        group_y += height + 45

edge_count = 0
for source, source_column, target, target_column in relationships:
    if source not in positions or target not in positions:
        raise SystemExit(
            f"Unexpected OLTP relationship: {source}.{source_column} -> {target}.{target_column}"
        )
    edge_count += 1
    edge = ET.SubElement(
        root,
        "mxCell",
        {
            "id": f"fk_{edge_count}",
            "value": f"{source_column} → {target_column}",
            "style": "edgeStyle=orthogonalEdgeStyle;orthogonalLoop=1;jettySize=auto;rounded=1;html=1;strokeColor=#64748B;strokeWidth=2;endArrow=ERmany;startArrow=ERmandOne;labelBackgroundColor=#FFFFFF;fontSize=11;",
            "edge": "1",
            "parent": "1",
            "source": positions[source],
            "target": positions[target],
        },
    )
    ET.SubElement(edge, "mxGeometry", {"relative": "1", "as": "geometry"})

OUT.parent.mkdir(parents=True, exist_ok=True)
ET.ElementTree(model).write(OUT, encoding="utf-8", xml_declaration=True)
ET.parse(OUT)
print(
    f"VERIFIED {OUT.name}: {len(tables)} OLTP tables, {sum(map(len, tables.values()))} columns, {edge_count} FK relationships."
)
