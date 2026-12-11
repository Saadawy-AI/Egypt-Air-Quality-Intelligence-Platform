"""Capture exact OpenAQ license endpoint responses for current location licenses."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from ingestion.openaq.client import OpenAQClient


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default="/opt/project-data/staging/openaq_license_metadata_probe_20261208/licenses.jsonl",
    )
    args = parser.parse_args()
    output = Path(args.output)
    if not str(output).startswith(
        "/opt/project-data/staging/openaq_license_metadata_probe_"
    ):
        raise ValueError(
            "License metadata output must stay under the staging probe prefix."
        )

    observed_at = (
        datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    )
    client = OpenAQClient()
    try:
        records = []
        for license_id in (33, 41):
            payload = client._get(f"/licenses/{license_id}")
            results = payload.get("results") or []
            if len(results) != 1 or int(results[0].get("id", -1)) != license_id:
                raise ValueError(
                    f"OpenAQ license endpoint returned unexpected result for ID {license_id}"
                )
            records.append(
                {
                    "source_code": "openaq",
                    "license_id": license_id,
                    "observed_at_utc": observed_at,
                    "response": payload,
                }
            )
    finally:
        client.session.close()

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, output)

    print(
        "OPENAQ_LICENSE_METADATA_PROBE=PASS "
        f"license_ids={[r['license_id'] for r in records]} "
        f"observed_at={observed_at} output={output}"
    )
    for record in records:
        result = record["response"]["results"][0]
        print(
            f"LICENSE id={result['id']} name={result['name']} "
            f"attribution={result.get('attributionRequired')} "
            f"redistribution={result.get('redistributionAllowed')} "
            f"modification={result.get('modificationAllowed')} "
            f"commercial={result.get('commercialUseAllowed')} "
            f"share_alike={result.get('shareAlikeRequired')} "
            f"source_url={result.get('sourceUrl')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
