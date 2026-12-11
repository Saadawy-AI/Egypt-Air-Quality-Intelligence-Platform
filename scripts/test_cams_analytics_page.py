import ast

p = "/app/pages/02_CAMS_EAC4_Reanalysis.py"
s = open(p, encoding="utf-8").read()
ast.parse(s)
print("AST_PASS", len(s.splitlines()))
from streamlit.testing.v1 import AppTest

at = AppTest.from_file(p, default_timeout=30).run()
print("APP_EXCEPTIONS", len(at.exception))
for e in at.exception:
    print("APP_ERROR", e.message)
print("METRICS", len(at.metric), "CHARTS", len(at.get("arrow_data_frame")))
