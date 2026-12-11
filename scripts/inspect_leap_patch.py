import os

q = r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\data\staging\research\cams_eac4_2024_leap_day_patch_20240229"
for root, ds, fs in os.walk(q):
    print(root, [(f, os.path.getsize(os.path.join(root, f))) for f in fs])
