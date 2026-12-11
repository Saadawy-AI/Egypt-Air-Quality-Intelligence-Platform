from pathlib import Path

src = Path(__file__).with_name("annual_cams_eac4_additional_2025.py")
s = src.read_text(encoding="utf-8")
s = s.replace(
    'def main():\n if len(sys.argv)!=3 or sys.argv[1]!="2025" or sys.argv[2] not in ("single","gases"):\n  print("Usage: annual_cams_eac4_additional_2025.py 2025 single|gases"); return 2\n group=sys.argv[2]; variables=SINGLE if group=="single" else GASES\n out=ROOT/"data"/"staging"/"research"/f"cams_eac4_additional_{group}_annual_2025"',
    'def main():\n if len(sys.argv)!=3 or sys.argv[1] not in ("2024","2025") or sys.argv[2] not in ("single","gases"):\n  print("Usage: annual_cams_eac4_additional_year.py 2024|2025 single|gases"); return 2\n year=int(sys.argv[1]); group=sys.argv[2]; variables=SINGLE if group=="single" else GASES\n out=ROOT/"data"/"staging"/"research"/f"cams_eac4_additional_{group}_annual_{year}"',
)
s = s.replace(
    'f"cams_eac4_{group}_2025_annual.zip"', 'f"cams_eac4_{group}_{year}_annual.zip"'
)
s = s.replace(
    'f"cams_eac4_{group}_2025_annual.nc"', 'f"cams_eac4_{group}_{year}_annual.nc"'
)
s = s.replace('"2025-01-01/2025-12-31"', 'f"{year}-01-01/{year}-12-31"')
s = s.replace('"2025-01-01","2025-12-31"', 'f"{year}-01-01",f"{year}-12-31"')
s = s.replace(
    "if ts.has_duplicates or len(ts)!=2920 or len(expected.difference(ts)) or len(ts.difference(expected)):",
    "if ts.has_duplicates or len(ts)!=len(expected) or len(expected.difference(ts)) or len(ts.difference(expected)):",
)
s = s.replace(
    '"ANNUAL_REQUEST_START","2025",group', '"ANNUAL_REQUEST_START",year,group'
)
s = s.replace(
    '"ANNUAL_REQUEST_SUCCESS",2025,group', '"ANNUAL_REQUEST_SUCCESS",year,group'
)
s = s.replace('"year":2025', '"year":year')
s = s.replace(
    '"expected_timestamp_count":2920', '"expected_timestamp_count":len(expected)'
)
Path(__file__).with_name("annual_cams_eac4_additional_year.py").write_text(
    s, encoding="utf-8"
)
print("CREATED annual_cams_eac4_additional_year.py")
