from pathlib import Path

p = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\.env")
if not p.exists():
    print("ENV_FILE_NOT_FOUND")
else:
    keys = []
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k = s.split("=", 1)[0].strip()
        if any(
            t in k.lower()
            for t in ("ads", "cams", "copernicus", "cds", "keyvault", "vault")
        ):
            keys.append(k)
    print({"env_file_exists": True, "matching_variable_names_only": sorted(set(keys))})
