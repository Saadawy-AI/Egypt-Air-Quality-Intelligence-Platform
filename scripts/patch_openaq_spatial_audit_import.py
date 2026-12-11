from pathlib import Path

target = (
    Path(__file__).resolve().parents[1]
    / "scripts/audit_openaq_v8_capmas_point_in_polygon.py"
)
text = target.read_text(encoding="utf-8")
old = "from pathlib import Path\n\nimport pandas as pd"
new = "from pathlib import Path\nimport sys\n\nROOT = Path(__file__).resolve().parents[1]\nif str(ROOT) not in sys.path:\n    sys.path.insert(0, str(ROOT))\n\nimport pandas as pd"
if old not in text:
    raise RuntimeError("Could not find import block for root path setup.")
text = text.replace(old, new, 1)
text = text.replace(
    "ROOT = Path(__file__).resolve().parents[1]\nRUN_REF =",
    "RUN_REF =",
    1,
)
target.write_text(text, encoding="utf-8")
print("Added project-root import path for standalone execution.")
