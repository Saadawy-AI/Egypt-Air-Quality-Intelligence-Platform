from pathlib import Path

target = (
    Path(__file__).resolve().parents[1]
    / "scripts/audit_openaq_v8_capmas_point_in_polygon.py"
)
text = target.read_text(encoding="utf-8")
text = text.replace("import pandas as pd\n", "import pandas as pd  # noqa: E402\n", 1)
text = text.replace(
    "import pyarrow.parquet as pq\n", "import pyarrow.parquet as pq  # noqa: E402\n", 1
)
text = text.replace(
    "from ml.evaluation.openaq_spatial_qa import (\n",
    "from ml.evaluation.openaq_spatial_qa import (  # noqa: E402\n",
    1,
)
target.write_text(text, encoding="utf-8")
print("Marked intentional post-sys.path imports.")
