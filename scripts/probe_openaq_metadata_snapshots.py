"""Capture a bounded OpenAQ location/sensor metadata snapshot probe.

Writes only to an explicit staging path. It does not publish to Kafka or
persist metadata into the canonical lake/database.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from ingestion.openaq.client import OpenAQClient
from ingestion.utils.source_metadata_snapshot import build_openaq_metadata_snapshots


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default="/opt/project-data/staging/openaq_metadata_snapshots_probe_20261208.jsonl",
    )
    args = parser.parse_args()
    output = Path(args.output)
    if not str(output).startswith(
        "/opt/project-data/staging/openaq_metadata_snapshots_probe_"
    ):
        raise ValueError(
            "Metadata snapshot probe output must stay under the staging probe prefix."
        )

    observed_at = (
        datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    )
    client = OpenAQClient()
    try:
        locations = client.get_all_egypt_locations()
        snapshots = []
        for location in locations:
            location_id = location.get("id")
            if location_id is None:
                raise ValueError("OpenAQ location response omitted its ID.")
            sensors = client.get_sensors(location_id)
            snapshots.extend(
                build_openaq_metadata_snapshots(
                    location,
                    sensors,
                    observed_at_utc=observed_at,
                )
            )
    finally:
        client.session.close()

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for snapshot in snapshots:
            handle.write(
                json.dumps(snapshot, ensure_ascii=False, sort_keys=True) + "\n"
            )
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, output)

    location_count = sum(item["entity_type"] == "location" for item in snapshots)
    sensor_count = sum(item["entity_type"] == "sensor" for item in snapshots)
    unique_ids = {item["snapshot_id"] for item in snapshots}
    if len(unique_ids) != len(snapshots):
        raise RuntimeError("Metadata snapshot builder emitted duplicate snapshot IDs.")
    if any(
        item["source_effective_from_utc"] is not None
        or item["source_effective_to_utc"] is not None
        for item in snapshots
    ):
        raise RuntimeError("Snapshot builder must not infer source-effective dates.")

    print(
        "OPENAQ_METADATA_SNAPSHOT_PROBE=PASS "
        f"locations={location_count} sensors={sensor_count} "
        f"snapshots={len(snapshots)} unique_ids={len(unique_ids)} "
        f"observed_at={observed_at} output={output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
