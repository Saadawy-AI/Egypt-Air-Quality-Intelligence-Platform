import ast
from streamlit.testing.v1 import AppTest

for p in [
    "/app/pages/02_CAMS_EAC4_Reanalysis.py",
    "/app/pages/03_Cross_Source_Analytics.py",
]:
    ast.parse(open(p, encoding="utf-8").read())
    at = AppTest.from_file(p, default_timeout=45).run()
    print(p, "EXCEPTIONS", len(at.exception))
    for e in at.exception:
        print("ERROR", e.message)
