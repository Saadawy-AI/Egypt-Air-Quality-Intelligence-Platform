"""Audit live OpenAQ v7 observations for station-label readiness and duplicates.

This is an offline audit of already ingested local artifacts. It performs no API
requests, Kafka writes, model fitting, or source promotion.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
RUN_REF = "openaq_live_20261210T140401Z_0c86160c"
RUN_DIR = ROOT / "data/staging/openaq_live_ingestion" / RUN_REF
INPUT_JSON = RUN_DIR / "normalized_records.json"
PANEL_PATH = (
    ROOT / "data/processed/ml_multisource_v7/openaq_measurements_bronze.parquet"
)
HISTORICAL_PANEL_PATH = (
    ROOT / "data/processed/ml_multisource_v7/openaq_station_pm25.parquet"
)
OUT_DIR = ROOT / "data/processed/ml_multisource_v7/openaq_station_readiness_audit"
REPORT_PATH = ROOT / "docs/reports/OPENAQ_V7_STATION_READINESS_AUDIT_2026-12-10.md"


def parse_utc(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        result = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if result.tzinfo is None or result.utcoffset() is None:
        return None
    return result.astimezone(timezone.utc)


def freshness_band(age_hours: float | None) -> str:
    if age_hours is None:
        return "unknown"
    if age_hours <= 24:
        return "valid_time_within_24h_of_retrieval"
    if age_hours <= 24 * 30:
        return "valid_time_1_to_30_days_before_retrieval"
    return "valid_time_over_30_days_before_retrieval"


def response_lineage(metadata: dict) -> tuple[bool, str, int, int]:
    raw = metadata.get("source_response_lineage_json")
    try:
        lineage = json.loads(raw) if isinstance(raw, str) else {}
    except json.JSONDecodeError:
        lineage = {}
    if not isinstance(lineage, dict):
        lineage = {}
    measurement = lineage.get("measurement_response")
    sensors = lineage.get("sensor_metadata_responses")
    locations = lineage.get("location_metadata_responses")
    descriptors = [measurement] if isinstance(measurement, dict) else []
    descriptors.extend(sensors if isinstance(sensors, list) else [])
    descriptors.extend(locations if isinstance(locations, list) else [])
    complete = bool(descriptors) and all(
        isinstance(item, dict)
        and item.get("binding_status") == "bound_to_exact_http_response"
        and isinstance(item.get("response_body_sha256"), str)
        and len(item["response_body_sha256"]) == 64
        and parse_utc(item.get("response_received_at_utc")) is not None
        for item in descriptors
    )
    return (
        complete,
        str(measurement.get("response_body_sha256"))
        if isinstance(measurement, dict)
        else "",
        len(sensors) if isinstance(sensors, list) else 0,
        len(locations) if isinstance(locations, list) else 0,
    )


def json_name(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return raw
    return value.get("name") if isinstance(value, dict) else raw


def main() -> None:
    payload = json.loads(INPUT_JSON.read_text(encoding="utf-8"))
    records = payload.get("records")
    if not isinstance(records, list):
        raise RuntimeError("Live OpenAQ run artifact has no records list.")

    bronze = pq.read_table(PANEL_PATH).to_pandas()
    historical = pq.read_table(HISTORICAL_PANEL_PATH).to_pandas()
    historical = historical.loc[
        historical["pollutant_code"].astype(str).str.upper().eq("PM25")
    ].copy()
    historical["valid_time_utc"] = pd.to_datetime(
        historical["valid_time_utc"], utc=True, errors="coerce"
    )
    historical_keys = set()
    for row in historical.itertuples(index=False):
        timestamp = (
            row.valid_time_utc.isoformat() if pd.notna(row.valid_time_utc) else None
        )
        historical_keys.add(
            (
                str(row.station_id),
                timestamp,
                float(row.value_standardized),
                str(row.unit).strip().lower(),
            )
        )

    rows = []
    for record in records:
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        metadata = (
            record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
        )
        valid = parse_utc(record.get("timestamp"))
        retrieved = parse_utc(
            metadata.get("retrieved_at_utc")
            or metadata.get("http_response_received_at_utc")
        )
        age_hours = (
            (retrieved - valid).total_seconds() / 3600 if valid and retrieved else None
        )
        complete, measurement_hash, sensor_count, location_count = response_lineage(
            metadata
        )
        pollutant = (
            str(
                data.get("pollutant")
                or metadata.get("sensor_parameter_display_name")
                or ""
            )
            .upper()
            .replace(".", "")
            .replace(" ", "")
        )
        if pollutant in {"PM2.5", "PM25", "PM2_5"}:
            pollutant = "PM25"
        station_id = str(metadata.get("sensor_id") or "")
        unit = str(data.get("unit") or metadata.get("sensor_parameter_units") or "")
        value = float(data["value"]) if data.get("value") is not None else None
        hist_key = (
            (
                station_id,
                valid.isoformat() if valid else None,
                value,
                unit.strip().lower(),
            )
            if value is not None
            else None
        )
        historical_match = bool(hist_key and hist_key in historical_keys)
        rows.append(
            {
                "run_ref": RUN_REF,
                "location_id": str(metadata.get("location_id") or ""),
                "location_name": metadata.get("location_name"),
                "sensor_id": station_id,
                "sensor_name": metadata.get("sensor_name"),
                "provider": metadata.get("provider"),
                "location_provider": json_name(metadata.get("location_provider_json")),
                "location_owner": json_name(metadata.get("location_owner_json")),
                "location_is_monitor": metadata.get("location_is_monitor"),
                "location_is_mobile": metadata.get("location_is_mobile"),
                "governorate": record.get("governorate"),
                "latitude": record.get("latitude"),
                "longitude": record.get("longitude"),
                "pollutant_code": pollutant,
                "value": value,
                "unit": unit,
                "valid_time_utc": valid.isoformat() if valid else None,
                "retrieved_at_utc": retrieved.isoformat() if retrieved else None,
                "observation_age_hours_at_retrieval": round(age_hours, 3)
                if age_hours is not None
                else None,
                "freshness_band": freshness_band(age_hours),
                "averaging_period": metadata.get("interval"),
                "coverage_percent": metadata.get("coverage_percent"),
                "has_flags": metadata.get("has_flags"),
                "measurement_response_sha256": measurement_hash,
                "sensor_catalogue_response_count": sensor_count,
                "location_catalogue_response_count": location_count,
                "exact_response_lineage_complete": complete,
                "provider_availability_verified": False,
                "historical_pm25_exact_match": historical_match
                if pollutant == "PM25"
                else None,
                "candidate_decision": (
                    "EXCLUDE_NON_PM_TARGET"
                    if pollutant not in {"PM25", "PM10"}
                    else "EXCLUDE_STALE_LATEST_MEASUREMENT"
                    if age_hours is not None and age_hours > 24 * 30
                    else "HOLD_LOW_COST_OR_UNAPPROVED_STATION_QA"
                    if metadata.get("location_is_monitor") is False
                    else "REFERENCE_CANDIDATE_ONLY_PENDING_SENSOR_QA"
                ),
            }
        )

    out = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / "live_openaq_measurements.csv"
    out.to_csv(csv_path, index=False)

    pm25 = out.loc[out["pollutant_code"].eq("PM25")].copy()
    recent_pm25 = pm25.loc[
        pm25["observation_age_hours_at_retrieval"].notna()
        & pm25["observation_age_hours_at_retrieval"].le(24)
    ]
    counts = {
        "live_records": len(out),
        "pm25_records": len(pm25),
        "pm10_records": int(out["pollutant_code"].eq("PM10").sum()),
        "pm1_records": int(out["pollutant_code"].eq("PM1").sum()),
        "other_non_pm_target_records": int(
            (~out["pollutant_code"].isin(["PM25", "PM10", "PM1"])).sum()
        ),
        "complete_exact_response_lineage_records": int(
            out["exact_response_lineage_complete"].sum()
        ),
        "records_with_valid_retrieval_age": int(
            out["observation_age_hours_at_retrieval"].notna().sum()
        ),
        "pm25_within_24h": len(recent_pm25),
        "pm25_over_30d_old": int(
            (pm25["observation_age_hours_at_retrieval"] > 24 * 30).sum()
        ),
        "pm25_exact_matches_existing_historical_station_panel": int(
            pm25["historical_pm25_exact_match"].sum()
        ),
        "distinct_pm25_sensors": int(pm25["sensor_id"].nunique()),
        "distinct_governorates": int(out["governorate"].nunique()),
        "monitor_flag_true": int(out["location_is_monitor"].eq(True).sum()),
        "monitor_flag_false": int(out["location_is_monitor"].eq(False).sum()),
        "provider_availability_verified": 0,
        "pm10_ground_station_labels": 0,
    }
    (OUT_DIR / "audit_summary.json").write_text(
        json.dumps(counts, indent=2), encoding="utf-8"
    )

    lines = [
        "# OpenAQ v7 Live Station Readiness Audit — 2026-12-10",
        "",
        "## Scope",
        "",
        "- Offline audit of the single approved live OpenAQ run and v7 panel.",
        "- No API requests, Kafka writes, data merges, labels promoted, or model training.",
        "- Freshness bands are descriptive comparisons of event valid time with exact HTTP retrieval time; they are not sensor QA acceptance thresholds.",
        "",
        "## Results",
        "",
    ]
    lines.extend(f"- {key}: {value:,}" for key, value in counts.items())
    lines += [
        "",
        "## Record-level results",
        "",
        "| Sensor | Location | Pollutant | Value | Valid time (UTC) | Age (h) | Monitor | Unit | Decision |",
        "|---|---|---|---:|---|---:|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['sensor_id']} | {row['location_id']} | {row['pollutant_code']} "
            f"| {row['value']} | {row['valid_time_utc']} | "
            f"{row['observation_age_hours_at_retrieval']} | {row['location_is_monitor']} "
            f"| {row['unit']} | {row['candidate_decision']} |"
        )
    lines += [
        "",
        "## Assessment",
        "",
        "- The live API response returned a mix of pollutant and non-pollutant sensors; only PM2.5/PM10 rows are candidates for particulate labels. PM1, temperature, relative humidity, and particle-count observations are not substituted for PM2.5/PM10.",
        "- The latest PM2.5 reading may be considered a reference candidate only after sensor QA and spatial/temporal support review. A non-monitor location flag or low-cost sensor ownership/provider context prevents automatic promotion to regulatory-grade truth.",
        "- The two PM2.5 measurements returned from other location/sensor IDs are historical latest values by event time despite being retrieved now; retrieval recency does not make the observations current.",
        "- No PM10 observation was present in this bounded response. No evidence supports national PM10 station validation.",
        "- Exact API response retrieval lineage is present for all seven records, but provider publication/availability is unverified. This is acceptable evidence for provenance, not for point-in-time operational predictor eligibility.",
        "- Exact duplicate comparison is performed against the existing OpenAQ PM2.5 station panel; matches must not be added again to the training labels.",
        "",
        "## Decision",
        "",
        "**No new OpenAQ row is promoted to an ML label by this audit.** Keep all records as source references. Continue station QA only for the recent PM2.5 candidate; keep stale event-time records excluded from current validation, and retain all point measurements as station-level rather than governorate-area labels.",
        "",
        f"Detailed CSV: {csv_path.relative_to(ROOT).as_posix()}.",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "OPENAQ_V7_STATION_READINESS_AUDIT_COMPLETE",
                "counts": counts,
                "csv": str(csv_path),
                "summary": str(OUT_DIR / "audit_summary.json"),
                "report": str(REPORT_PATH),
                "bronze_panel_rows": len(bronze),
                "historical_station_panel_rows": len(historical),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
