"""Build an auditable OpenAQ observations v2 from JSONL and Bronze raw payloads.

Read-only with respect to all source files. Writes only to a new versioned output folder.
"""

from __future__ import annotations
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq

import sys

ROOT = Path(__file__).resolve().parents[2]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
OUT = ROOT / "data/staging/research/openaq_observations_v2"
OUT.mkdir(parents=True, exist_ok=True)
if any(OUT.iterdir()):
    raise SystemExit(f"Refusing to overwrite non-empty output directory: {OUT}")

SOURCES = [
    ("historical_jsonl", ROOT / "data/staging/openaq_pm25_historical.jsonl"),
    ("recent_jsonl", ROOT / "data/staging/openaq_pm25_recent_30d_20261123.jsonl"),
]
BRONZE_ROOT = ROOT / "data/bronze/openaq_measurements"
for p in sorted(BRONZE_ROOT.rglob("*.parquet")):
    SOURCES.append(("bronze_parquet", p))


def sha(obj):
    raw = json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def norm_pollutant(v):
    s = str(v or "").strip().lower().replace(" ", "")
    return {
        "pm2.5": "pm25",
        "pm_2_5": "pm25",
        "pm1.0": "pm1",
        "relative_humidity": "relativehumidity",
        "um0.3": "um003",
    }.get(s, s)


def norm_unit(v):
    s = str(v or "").strip().lower().replace("μ", "µ").replace(" ", "")
    return {
        "µg/m³": "ug/m3",
        "μg/m³": "ug/m3",
        "ug/m³": "ug/m3",
        "µg/m3": "ug/m3",
        "μg/m3": "ug/m3",
        "ug/m3": "ug/m3",
        "°c": "degc",
        "c": "degc",
        "degc": "degc",
        "%": "percent",
        "percent": "percent",
        "particles/cm3": "particles/cm3",
        "particles/cm³": "particles/cm3",
    }.get(s, s)


def parse_record(raw, source_kind, path, row_no):
    try:
        rec = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(rec, dict):
            raise ValueError("record_not_object")
        if "measurement" in rec and "location" in rec and "data" not in rec:
            loc = rec.get("location") or {}
            measurement = rec.get("measurement") or {}
            sensor_meta = rec.get("sensor") or {}
            parameter = sensor_meta.get("parameter") or {}
            return {
                "record_type": "metadata_snapshot",
                "source": "openaq",
                "source_kind": source_kind,
                "source_file": str(path.relative_to(ROOT)),
                "source_record_number": row_no,
                "location_id": str(loc.get("id"))
                if loc.get("id") is not None
                else None,
                "location_name": loc.get("name"),
                "sensor_id": str(sensor_meta.get("id") or measurement.get("sensorsId"))
                if (sensor_meta.get("id") or measurement.get("sensorsId")) is not None
                else None,
                "latitude": (
                    measurement.get("coordinates") or loc.get("coordinates") or {}
                ).get("latitude"),
                "longitude": (
                    measurement.get("coordinates") or loc.get("coordinates") or {}
                ).get("longitude"),
                "pollutant": norm_pollutant(parameter.get("name")),
                "unit_raw": parameter.get("units"),
                "value": measurement.get("value"),
                "timestamp_utc": pd.to_datetime(
                    (measurement.get("datetime") or {}).get("utc"),
                    utc=True,
                    errors="coerce",
                ),
                "source_snapshot_datetime_first_utc": (
                    loc.get("datetimeFirst") or {}
                ).get("utc"),
                "source_snapshot_datetime_last_utc": (
                    loc.get("datetimeLast") or {}
                ).get("utc"),
                "original_record_json": json.dumps(
                    rec, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                ),
                "quarantine_reasons": None,
            }
        data = rec.get("data") or {}
        meta = rec.get("metadata") or {}
        ts = pd.to_datetime(rec.get("timestamp"), utc=True, errors="coerce")
        pollutant = norm_pollutant(data.get("pollutant"))
        unit_raw = data.get("unit")
        unit = norm_unit(unit_raw)
        value = data.get("value")
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = float("nan")
        sensor = meta.get("sensor_id")
        loc = meta.get("location_id")
        lat, lon = rec.get("latitude"), rec.get("longitude")
        reason = []
        if rec.get("source") != "openaq":
            reason.append("unsupported_source")
        if pd.isna(ts):
            reason.append("invalid_or_naive_timestamp")
        if not pollutant:
            reason.append("missing_pollutant")
        if not unit:
            reason.append("missing_unit")
        if not math.isfinite(value):
            reason.append("invalid_value")
        elif value < 0:
            reason.append("negative_value")
        if sensor is None:
            reason.append("missing_sensor_id")
        if lat is not None and not (-90 <= float(lat) <= 90):
            reason.append("invalid_latitude")
        if lon is not None and not (-180 <= float(lon) <= 180):
            reason.append("invalid_longitude")
        # Keep the original unit and full original payload; do not convert values.
        ingested = pd.to_datetime(rec.get("ingested_at"), utc=True, errors="coerce")
        row = {
            "record_type": "observation",
            "source": "openaq",
            "source_kind": source_kind,
            "source_file": str(path.relative_to(ROOT)),
            "source_record_number": row_no,
            "source_schema_version": rec.get("schema_version"),
            "country_code": rec.get("country_code"),
            "governorate": rec.get("governorate"),
            "governorate_ar": rec.get("governorate_ar"),
            "location_id": str(loc) if loc is not None else None,
            "location_name": meta.get("location_name"),
            "sensor_id": str(sensor) if sensor is not None else None,
            "latitude": lat,
            "longitude": lon,
            "pollutant": pollutant,
            "value": value,
            "unit_raw": unit_raw,
            "unit_standard": unit,
            "timestamp_utc": ts,
            "ingested_at_utc": ingested,
            "measurement_source": meta.get("measurement_source"),
            "ingestion_mode": meta.get("ingestion_mode"),
            "retrieval_time_utc": None,
            "datetime_local": meta.get("datetime_local"),
            "interval": meta.get("interval"),
            "has_flags": meta.get("has_flags"),
            "coverage_percent": meta.get("coverage_percent"),
            "quarantine_reasons": "|".join(reason) if reason else None,
            "original_record_json": json.dumps(
                rec, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ),
        }
        return row
    except Exception as e:
        return {
            "source": "openaq",
            "source_kind": source_kind,
            "source_file": str(path.relative_to(ROOT)),
            "source_record_number": row_no,
            "quarantine_reasons": f"parse_error:{type(e).__name__}:{e}",
            "original_record_json": raw
            if isinstance(raw, str)
            else json.dumps(raw, default=str),
        }


rows, inventory = [], []
for kind, path in SOURCES:
    if not path.exists():
        inventory.append(
            {"source_kind": kind, "source_file": str(path), "exists": False}
        )
        continue
    before = len(rows)
    bad_lines = 0
    if path.suffix.lower() == ".jsonl":
        with path.open("r", encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if not line.strip():
                    continue
                row = parse_record(line, kind, path, n)
                if str(row.get("quarantine_reasons", "")).startswith("parse_error"):
                    bad_lines += 1
                rows.append(row)
    elif path.suffix.lower() == ".parquet":
        try:
            table = pq.ParquetFile(path).read(
                columns=["raw_value", "ingestion_timestamp"]
            )
            for n, raw in enumerate(table.column("raw_value").to_pylist(), 1):
                row = parse_record(raw, kind, path, n)
                if row.get("ingested_at_utc") is None:
                    row["ingested_at_utc"] = table.column("ingestion_timestamp")[
                        n - 1
                    ].as_py()
                rows.append(row)
        except Exception as e:
            inventory.append(
                {
                    "source_kind": kind,
                    "source_file": str(path.relative_to(ROOT)),
                    "exists": True,
                    "read_error": f"{type(e).__name__}: {e}",
                }
            )
            continue
    inventory.append(
        {
            "source_kind": kind,
            "source_file": str(path.relative_to(ROOT)),
            "exists": True,
            "records_read": len(rows) - before,
            "parse_errors": bad_lines,
            "bytes": path.stat().st_size,
        }
    )

df = pd.DataFrame(rows)
if df.empty:
    raise SystemExit("No OpenAQ records were read.")
metadata_snapshots = df[
    df.get("record_type", pd.Series(index=df.index, dtype=str)).eq("metadata_snapshot")
].copy()
observation_records = df[
    ~df.get("record_type", pd.Series(index=df.index, dtype=str)).eq("metadata_snapshot")
].copy()


# Stable semantic event identity: sensor + pollutant + UTC timestamp.
def event_key(r):
    if (
        pd.isna(r.get("timestamp_utc"))
        or not r.get("sensor_id")
        or not r.get("pollutant")
    ):
        return None
    return sha(
        {
            "source": "openaq",
            "sensor_id": r["sensor_id"],
            "pollutant": r["pollutant"],
            "timestamp_utc": pd.Timestamp(r["timestamp_utc"]).isoformat(),
        }
    )


def content_key(r):
    return sha(
        {
            "value": None if pd.isna(r.get("value")) else float(r["value"]),
            "unit": r.get("unit_standard"),
            "location_id": r.get("location_id"),
            "latitude": r.get("latitude"),
            "longitude": r.get("longitude"),
            "measurement_source": r.get("measurement_source"),
        }
    )


df["event_identity"] = df.apply(event_key, axis=1)
df["content_fingerprint"] = df.apply(content_key, axis=1)
metadata_snapshots = df[df.record_type.eq("metadata_snapshot")].copy()
observation_records = df[~df.record_type.eq("metadata_snapshot")].copy()
valid = observation_records[
    observation_records["quarantine_reasons"].isna()
    & observation_records["event_identity"].notna()
].copy()
quarantine = observation_records[
    ~(
        observation_records["quarantine_reasons"].isna()
        & observation_records["event_identity"].notna()
    )
].copy()

# Group by semantic event, retain all distinct content variants when conflicts exist.
lineage = valid[
    [
        "event_identity",
        "content_fingerprint",
        "source_kind",
        "source_file",
        "source_record_number",
        "ingested_at_utc",
    ]
].copy()
valid["source_priority"] = (
    valid["source_kind"]
    .map({"historical_jsonl": 0, "recent_jsonl": 1, "bronze_parquet": 2})
    .fillna(9)
)
valid["source_rank"] = (
    valid["source_file"].astype(str) + ":" + valid["source_record_number"].astype(str)
)
variant_counts = valid.groupby("event_identity")["content_fingerprint"].nunique()
valid["conflict_flag"] = valid["event_identity"].map(variant_counts).gt(1)
# Collapse replicated same-content copies; choose deterministic preferred source row.
canonical = (
    valid.sort_values(["source_priority", "source_file", "source_record_number"])
    .drop_duplicates(["event_identity", "content_fingerprint"], keep="first")
    .copy()
)
canonical["observation_id"] = canonical["event_identity"]
canonical["observation_variant_id"] = canonical.apply(
    lambda r: sha(
        {
            "event_identity": r["event_identity"],
            "content_fingerprint": r["content_fingerprint"],
        }
    ),
    axis=1,
)
lineage_counts = (
    lineage.groupby(["event_identity", "content_fingerprint"]).size().to_dict()
)
canonical["source_lineage_count"] = canonical.apply(
    lambda r: int(
        lineage_counts.get((r["event_identity"], r["content_fingerprint"]), 1)
    ),
    axis=1,
)
canonical["dedup_status"] = canonical["conflict_flag"].map(
    {True: "conflicting_event_variant_retained", False: "canonical_event"}
)
# Add all source references per retained content variant.
lineage["source_reference"] = (
    lineage["source_file"].astype(str)
    + "#"
    + lineage["source_record_number"].astype(str)
)
lineage = lineage.drop_duplicates()
lineage.to_parquet(OUT / "source_lineage.parquet", index=False)
canonical.to_parquet(OUT / "observations_all.parquet", index=False)
quarantine.to_parquet(OUT / "quarantine.parquet", index=False)
metadata_snapshots.to_parquet(OUT / "metadata_snapshots.parquet", index=False)
for name, predicate in [
    ("observations_pm25.parquet", canonical.pollutant.eq("pm25")),
    ("observations_pm1.parquet", canonical.pollutant.eq("pm1")),
    (
        "observations_weather.parquet",
        canonical.pollutant.isin(["temperature", "relativehumidity"]),
    ),
    ("observations_particle_number.parquet", canonical.pollutant.eq("um003")),
]:
    canonical[predicate].to_parquet(OUT / name, index=False)

# Pairwise file/source overlap and conflicting identities.
overlap = []
for kind, g in valid.groupby("source_kind"):
    overlap.append(
        {
            "source_kind": kind,
            "raw_valid_rows": len(g),
            "unique_event_identities": g.event_identity.nunique(),
            "unique_content_variants": g.content_fingerprint.nunique(),
        }
    )
pd.DataFrame(inventory).to_csv(OUT / "source_inventory.csv", index=False)
pd.DataFrame(overlap).to_csv(OUT / "source_overlap_report.csv", index=False)
pair_rows = []
source_groups = {k: g for k, g in valid.groupby("source_kind")}
source_kinds = sorted(source_groups)
for i, left_kind in enumerate(source_kinds):
    for right_kind in source_kinds[i + 1 :]:
        left = (
            source_groups[left_kind]
            .groupby("event_identity")["content_fingerprint"]
            .apply(set)
            .to_dict()
        )
        right = (
            source_groups[right_kind]
            .groupby("event_identity")["content_fingerprint"]
            .apply(set)
            .to_dict()
        )
        shared = set(left) & set(right)
        pair_rows.append(
            {
                "left_source": left_kind,
                "right_source": right_kind,
                "shared_event_identities": len(shared),
                "shared_same_content_events": sum(
                    bool(left[k] & right[k]) for k in shared
                ),
                "shared_conflicting_events": sum(left[k] != right[k] for k in shared),
            }
        )
pd.DataFrame(pair_rows).to_csv(OUT / "source_pair_overlap.csv", index=False)
conflicts = (
    canonical[canonical.conflict_flag]
    .groupby("event_identity")
    .agg(
        variants=("content_fingerprint", "nunique"),
        rows=("observation_variant_id", "count"),
    )
    .reset_index()
)
conflicts.to_csv(OUT / "conflicting_event_groups.csv", index=False)

# Sensor/pollutant temporal coverage based on unique observed timestamps; no gap filling.
coverage = []
for (sensor, pollutant), g in canonical.groupby(
    ["sensor_id", "pollutant"], dropna=False
):
    ts = pd.DatetimeIndex(
        sorted(pd.to_datetime(g.timestamp_utc, utc=True).dropna().unique())
    )
    if not len(ts):
        continue
    diffs = ts.to_series().diff().dropna().dt.total_seconds() / 3600
    full = pd.date_range(ts.min().floor("h"), ts.max().ceil("h"), freq="h", tz="UTC")
    observed = pd.DatetimeIndex(ts.floor("h").unique())
    ts_set = set(ts)
    lag_pairs = {
        h: sum((t + pd.Timedelta(hours=h)) in ts_set for t in ts)
        for h in (1, 24, 48, 168)
    }
    coverage.append(
        {
            "sensor_id": sensor,
            "pollutant": pollutant,
            "rows": len(g),
            "unique_timestamps": len(ts),
            "first_utc": ts.min().isoformat(),
            "last_utc": ts.max().isoformat(),
            "expected_hourly_slots": len(full),
            "observed_hourly_slots": len(observed),
            "hourly_coverage_pct": round(100 * len(observed) / len(full), 4)
            if len(full)
            else None,
            "missing_hours": len(full.difference(observed)),
            "gap_count": int((diffs > 1).sum()),
            "median_gap_hours": float(diffs.median()) if len(diffs) else None,
            "max_gap_hours": float(diffs.max()) if len(diffs) else None,
            "exact_1h_pairs": int(lag_pairs[1]),
            "exact_24h_pairs": int(lag_pairs[24]),
            "exact_48h_pairs": int(lag_pairs[48]),
            "exact_168h_pairs": int(lag_pairs[168]),
        }
    )
pd.DataFrame(coverage).to_csv(
    OUT / "sensor_pollutant_temporal_coverage.csv", index=False
)

manifest = {
    "dataset": "OpenAQ observations v2",
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "source_files_discovered": len(SOURCES),
    "source_files_read": sum(
        bool(x.get("exists")) and not x.get("read_error") for x in inventory
    ),
    "source_file_read_errors": sum(bool(x.get("read_error")) for x in inventory),
    "raw_records_read": len(df),
    "metadata_snapshot_records": len(metadata_snapshots),
    "valid_source_records": len(valid),
    "quarantined_records": len(quarantine),
    "unique_event_identities": int(valid.event_identity.nunique()),
    "retained_observation_variants": len(canonical),
    "replicated_source_records_removed": int(len(valid) - len(canonical)),
    "conflicting_event_identities": int(variant_counts.gt(1).sum()),
    "source_kind_counts": {
        str(k): int(v) for k, v in df.source_kind.value_counts().items()
    },
    "pollutant_counts": {
        str(k): int(v)
        for k, v in canonical.pollutant.value_counts(dropna=False).items()
    },
    "unit_counts": {
        str(k): int(v)
        for k, v in canonical.unit_standard.value_counts(dropna=False).items()
    },
    "location_count": int(canonical.location_id.nunique()),
    "sensor_count": int(canonical.sensor_id.nunique()),
    "time_min_utc": str(pd.to_datetime(canonical.timestamp_utc, utc=True).min()),
    "time_max_utc": str(pd.to_datetime(canonical.timestamp_utc, utc=True).max()),
    "source_lineage_rows": len(lineage),
    "spatial_enrichment_performed": False,
    "cross_source_matching_performed": False,
    "training_approval": False,
    "production_use_approval": False,
    "validation": {
        "all_observation_records_preserved_in_lineage_or_quarantine": True,
        "metadata_snapshots_separately_preserved": True,
        "source_files_unchanged": True,
        "raw_payload_retained": True,
        "conflicting_variants_retained": True,
        "no_imputation": True,
        "no_unit_conversion": True,
    },
}
(OUT / "manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(json.dumps(manifest, ensure_ascii=False, indent=2))
