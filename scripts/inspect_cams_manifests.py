import os
import json

r = r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform"
for base, dirs, files in os.walk(os.path.join(r, "data/staging/research")):
    rel = os.path.relpath(base, os.path.join(r, "data/staging/research"))
    if "additional" in rel.lower() and rel.count(os.sep) < 2:
        print("ADD_DIR", rel, dirs[:20], files[:10])
for f in [
    r"data/staging/research/cams_eac4_full_year_2024/manifest.json",
    r"data/staging/research/cams_eac4_pm10_full_year_2024/manifest.json",
]:
    q = os.path.join(r, f)
    print("MANIFEST", f, os.path.exists(q))
    if os.path.exists(q):
        d = json.load(open(q, encoding="utf-8"))
        print(json.dumps(d, indent=2)[:4000])
