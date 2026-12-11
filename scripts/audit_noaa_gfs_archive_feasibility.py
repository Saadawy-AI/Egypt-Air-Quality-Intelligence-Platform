"""Read-only probe of NOAA ARL READY GFS archive object availability and size.

This does not download archive objects or create a training dataset.
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

BUCKET = "https://noaa-oar-arl-hysplit-pds.s3.amazonaws.com/"
NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
DEFAULT_DATES = ("20240115", "20251231")


def list_archive_object(date: str) -> dict:
    if len(date) != 8 or not date.isdigit():
        raise ValueError(f"Expected YYYYMMDD date, got {date!r}")
    prefix = f"gfs0p25/{date[:4]}/{date[4:6]}/{date}_gfs0p25"
    query = urllib.parse.urlencode(
        {"list-type": "2", "prefix": prefix, "max-keys": "5"}
    )
    request = urllib.request.Request(BUCKET + "?" + query)
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = response.read()
    root = ET.fromstring(payload)
    objects = []
    for item in root.findall("s3:Contents", NS):
        key = item.findtext("s3:Key", default="", namespaces=NS)
        size = int(item.findtext("s3:Size", default="0", namespaces=NS))
        objects.append({"key": key, "size_bytes": size})
    return {"date": date, "prefix": prefix, "objects": objects}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dates", nargs="+", default=list(DEFAULT_DATES))
    parser.add_argument(
        "--output",
        default="docs/reports/NOAA_GFS_ARL_ARCHIVE_PROBE_2026-12-10.json",
    )
    args = parser.parse_args()

    results = [list_archive_object(date) for date in args.dates]
    output = {
        "audit": "noaa_gfs_arl_archive_feasibility",
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": BUCKET,
        "read_only": True,
        "downloaded_archive_bytes": 0,
        "results": results,
        "interpretation": {
            "archive_objects_found": sum(len(x["objects"]) for x in results),
            "format_status": "ARL packed format; not accepted as direct GRIB2 input",
            "decision": "NOT_QUALIFIED_FOR_DIRECT_GRIB2_COHORT_INGESTION",
        },
    }
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(output, indent=2, sort_keys=True))
    print(f"Wrote {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
