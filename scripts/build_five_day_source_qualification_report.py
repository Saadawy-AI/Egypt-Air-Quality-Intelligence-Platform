from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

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
CAMSDIR = (
    ROOT / "data/staging/research/cams_global_forecast_source_qualification_20261201_v1"
)
AQDIR = (
    ROOT / "data/staging/research/open_meteo_air_quality_source_qualification_20261210"
)
WTHDIR = ROOT / "data/staging/research/open_meteo_weather_source_qualification_20261210"
OPENAQ_LEDGER = ROOT / "docs/reports/OPENAQ_SENSOR_READINESS_LEDGER_V2_2026-12-10.md"
STATION_CONTRACT = (
    ROOT / "docs/reports/OFFICIAL_STATION_DATA_INTAKE_CONTRACT_2026-12-10.md"
)
PIT_AUDIT = ROOT / "docs/reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V9_2026-12-10.md"
OUT_JSON = ROOT / "docs/reports/EAQI_FIVE_DAY_SOURCE_QUALIFICATION_2026-12-10.json"
OUT_MD = ROOT / "docs/reports/EAQI_FIVE_DAY_SOURCE_QUALIFICATION_2026-12-10.md"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify_file(path: Path, expected: str) -> bool:
    return path.is_file() and sha256(path) == expected


def main() -> None:
    cams = read_json(CAMSDIR / "qualification_manifest.json")
    aq = read_json(AQDIR / "open_meteo_air_quality_qualification.json")
    wth = read_json(WTHDIR / "open_meteo_weather_qualification.json")
    aq_periods = read_json(AQDIR / "open_meteo_air_quality_period_coverage.json")
    wth_periods = read_json(WTHDIR / "open_meteo_weather_period_coverage.json")

    cams_integrity = []
    for item in cams["artifacts"]:
        for filename_key, hash_key in (
            ("zip_file", "zip_sha256"),
            ("netcdf_file", "netcdf_sha256"),
        ):
            path = CAMSDIR / item[filename_key]
            cams_integrity.append(
                {
                    "file": item[filename_key],
                    "expected_sha256": item[hash_key],
                    "actual_sha256": sha256(path) if path.is_file() else None,
                    "verified": verify_file(path, item[hash_key]),
                    "bytes": path.stat().st_size if path.is_file() else None,
                }
            )

    aq_response_path = AQDIR / "open_meteo_air_quality_7day_response.json"
    wth_response_path = WTHDIR / "open_meteo_weather_7day_response.json"
    aq_integrity = verify_file(aq_response_path, aq["raw_response_sha256"])
    wth_integrity = verify_file(wth_response_path, wth["response_sha256"])
    if not all(item["verified"] for item in cams_integrity):
        raise RuntimeError("CAMS raw forecast artifacts failed SHA-256 verification")
    if not aq_integrity or not wth_integrity:
        raise RuntimeError("An Open-Meteo raw response failed SHA-256 verification")
    if cams["governorates_covered"] != 26 or cams["governorates_excluded"] != [
        "Damietta"
    ]:
        raise RuntimeError(
            "CAMS spatial scope differs from user-approved 26-governorate scope"
        )

    cams_runs = []
    for run in cams["runs"]:
        cams_runs.append(
            {
                "cycle_utc": run["cycle_utc"],
                "forecast_reference_time_utc": run["forecast_reference_time_utc"],
                "lead_hours_count": run["forecast_lead_count"],
                "valid_time_start_utc": run["valid_time_start_utc"],
                "valid_time_end_utc": run["valid_time_end_utc"],
                "grid_shape_lat_lon": run["grid_shape_lat_lon"],
                "pm2p5_stats": run["variable_stats"]["pm2p5"],
                "pm10_stats": run["variable_stats"]["pm10"],
                "complete_future_cairo_dates": run["complete_future_local_date_count"],
            }
        )

    aq_daily = []
    for day in aq_periods["days"]:
        aq_daily.append(
            {
                "date_cairo": day["date_cairo"],
                "pm25_complete_governorates_by_period": {
                    p: day["periods"][p]["governorates_complete"]["pm2_5"]
                    for p in ("morning", "midday", "evening_night")
                },
                "pm10_complete_governorates_by_period": {
                    p: day["periods"][p]["governorates_complete"]["pm10"]
                    for p in ("morning", "midday", "evening_night")
                },
                "full_day_pm25_complete": day["full_date_complete"]["pm2_5"],
                "full_day_pm10_complete": day["full_date_complete"]["pm10"],
            }
        )
    aq_full_days = [
        day["date_cairo"]
        for day in aq_periods["days"]
        if day["full_date_complete"]["pm2_5"] and day["full_date_complete"]["pm10"]
    ]

    wth_daily = [
        {
            "date_cairo": day["date_cairo"],
            "full_day_complete_by_variable": day["full_date_complete"],
        }
        for day in wth_periods["days"]
    ]
    wth_full_days_by_var = {
        variable: [
            day["date_cairo"]
            for day in wth_periods["days"]
            if day["full_date_complete"][variable]
        ]
        for variable in wth_periods["days"][0]["full_date_complete"]
    }

    metadata = aq["provider_model_metadata_observed"]["metadata"]

    def epoch_iso(key):
        value = metadata.get(key)
        return (
            datetime.fromtimestamp(value, timezone.utc).isoformat()
            if isinstance(value, (int, float))
            else None
        )

    for required_path in (OPENAQ_LEDGER, STATION_CONTRACT, PIT_AUDIT):
        if not required_path.is_file():
            raise RuntimeError(f"Required prior source audit missing: {required_path}")

    result = {
        "audit_name": "EAQI Five-Day Source Qualification",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": {
            "country": "Egypt",
            "governorates_in_product_scope": 26,
            "excluded_governorates": ["Damietta"],
            "exclusion_basis": "No CAMS Global 0.4-degree grid-cell centre lies inside the CAPMAS 2017 Damietta polygon.",
            "spatial_substitution": False,
            "periods_cairo": {
                "morning": "06:00-12:00",
                "midday": "12:00-18:00",
                "evening_night": "18:00-06:00 next day",
            },
            "future_calendar_days_requested": 5,
        },
        "cams_global_ads": {
            "status": "FORECAST_SOURCE_STRUCTURALLY_QUALIFIED_26_GOVERNORATES",
            "dataset": cams["dataset"],
            "target_semantics": "forecast_pollutant_output",
            "ground_truth": False,
            "governorates_covered": 26,
            "governorates_total": 27,
            "governorates_excluded": ["Damietta"],
            "grid_resolution_degrees": cams["grid_resolution_degrees"],
            "forecast_horizon_hours": 120,
            "forecast_surface_frequency": "hourly",
            "runs": cams_runs,
            "availability_evidence": cams["availability_evidence"],
            "artifacts": cams_integrity,
            "manifest_sha256": sha256(CAMSDIR / "qualification_manifest.json"),
            "retrieved_at_utc": cams["retrieved_at_utc"],
            "operational_pit_eligible": False,
            "blocking_reasons": [
                "The tested ADS retrieval is an archived historical run, not proof of availability at its original forecast origin.",
                "The documented 00/12 UTC availability schedule is not an exact response-bound publication timestamp.",
                "CAMS pollutant values are model forecast output, not independent station observations.",
            ],
        },
        "open_meteo_air_quality": {
            "status": "CURRENT_RESPONSE_QUALIFIED_FOR_PARTIAL_HORIZON",
            "source_domain_requested": "cams_global",
            "http_status": aq["http_status"],
            "retrieved_at_utc": aq["response_received_at_utc"],
            "governorates": aq["governorate_count"],
            "pollutants": ["pm2_5", "pm10"],
            "time_axis_hours": 168,
            "valid_forecast_hours_per_pollutant_and_governorate": 121,
            "valid_lead_range_hours": [0, 120],
            "complete_future_cairo_dates": aq_full_days,
            "complete_future_cairo_date_count": len(aq_full_days),
            "period_coverage_by_day": aq_daily,
            "raw_response_bytes": aq["raw_response_bytes"],
            "raw_response_sha256": aq["raw_response_sha256"],
            "raw_response_sha256_verified": aq_integrity,
            "provider_model_metadata_status": aq["provider_model_metadata_status"],
            "latest_run_initialisation_reported_utc": epoch_iso(
                "last_run_initialisation_time"
            ),
            "latest_run_availability_reported_utc": epoch_iso(
                "last_run_availability_time"
            ),
            "metadata_binding_status": aq["provider_model_metadata_observed"][
                "binding_status"
            ],
            "operational_pit_eligible": False,
            "limitations": [
                "The API returned 168 timestamps, but valid PM values exist for only 121 hourly leads (0..120).",
                "The separate latest-model metadata endpoint is not bound to the exact air-quality response.",
                "Only three of the five requested future Cairo dates have all three periods complete in this captured response.",
                "The API payload is a CAMS Global forecast mirror, not an independent pollution model or station observation.",
            ],
        },
        "open_meteo_weather": {
            "status": "CURRENT_WEATHER_PREDICTOR_COVERAGE_QUALIFIED",
            "http_status": wth["http_status"],
            "retrieved_at_utc": wth["response_received_at_utc"],
            "governorates": wth["governorate_count"],
            "variables": wth["request"]["hourly"].split(","),
            "time_axis_hours": 168,
            "all_168_hours_complete_for_all_variables_and_governorates": True,
            "complete_future_cairo_dates_by_variable": wth_full_days_by_var,
            "period_coverage_by_day": wth_daily,
            "raw_response_sha256": wth["response_sha256"],
            "raw_response_sha256_verified": wth_integrity,
            "target_semantics": "forecast_weather_output",
            "pollution_label_eligible": False,
            "operational_pit_eligible": False,
            "limitations": [
                "Complete weather coverage does not extend or fill the PM2.5/PM10 forecast horizon.",
                "The response does not include a provider-bound model run ID or provider availability timestamp.",
            ],
        },
        "openaq_station_observations": {
            "status": "REFERENCE_ONLY_NO_TRAINING_LABELS_APPROVED",
            "evidence_report": "docs/reports/OPENAQ_SENSOR_READINESS_LEDGER_V2_2026-12-10.md",
            "locations": 4,
            "sensors": 12,
            "pm25_sensors": 4,
            "pm10_sensors": 0,
            "pm25_sensors_with_observations": 3,
            "sensor_quality_approved": 0,
            "calibration_evidence_present": 0,
            "independent_owner_approval": 0,
            "provider_availability_verified": 0,
            "candidate_labels_promoted": 0,
            "national_governorate_support": False,
            "blocking_reasons": [
                "No PM10 sensors in the audited inventory.",
                "No PM sensor passed QA/calibration/owner approval.",
                "Station-point measurements concentrated around Cairo cannot be promoted silently to governorate-area truth.",
            ],
        },
        "chmesr_eeaa_station_data": {
            "status": "AUTHORIZATION_USER_CONFIRMED_DATA_NOT_RECEIVED",
            "evidence_report": "docs/reports/OFFICIAL_STATION_DATA_INTAKE_CONTRACT_2026-12-10.md",
            "written_chmesr_permission": "user_confirmed",
            "separate_eeaa_permission": "not_required_under_user_confirmed_chmesr_authorization_basis",
            "raw_station_dataset_received": False,
            "provider_data_dictionary_received": False,
            "qa_calibration_package_reviewed": False,
            "eligible_training_labels": False,
            "eligible_operational_labels": False,
        },
        "cams_eac4_reanalysis": {
            "status": "HISTORICAL_REANALYSIS_RESEARCH_ONLY",
            "operational_forecast_predictor_eligible": False,
            "ground_truth": False,
            "policy": "Keep separate from CAMS Global forecast vintages.",
        },
        "nasa_geos_cf": {
            "status": "EXTERNAL_CANDIDATE_NOT_DOWNLOADED_OR_TESTED",
            "documented_pollutants": ["PM2.5", "PM10"],
            "forecast_horizon_days": 5,
            "research_product": True,
            "horizon_extends_cams_global": False,
            "potential_role": "Independent model-output comparator, not station truth.",
            "source_url": "https://gmao.gsfc.nasa.gov/gmao-products/geos-cf/faq_geos-cf/",
        },
        "overall_decision": {
            "source_qualification_step": "COMPLETED_WITH_FINDINGS",
            "cams_global_26_governorate_scope": "ACCEPTED_FOR_RESEARCH_AND_FORECAST_INPUT_EVALUATION",
            "weather_source": "ACCEPTED_AS_OPTIONAL_PREDICTOR_CANDIDATE",
            "five_complete_future_cairo_dates_of_pm25_pm10": "NOT_SUPPORTED_BY_CURRENT_QUALIFIED_RESPONSES",
            "maximum_complete_future_cairo_dates_in_current_live_sample": len(
                aq_full_days
            ),
            "station_supervised_training_readiness": False,
            "historical_pit_training_readiness": False,
            "operational_release_readiness": False,
            "no_imputation_or_spatial_substitution": True,
            "no_training_or_deployment": True,
        },
        "source_evidence_files": {
            "cams_manifest": str(
                (CAMSDIR / "qualification_manifest.json").relative_to(ROOT)
            ),
            "open_meteo_air_quality_raw": str(aq_response_path.relative_to(ROOT)),
            "open_meteo_air_quality_audit": str(
                (AQDIR / "open_meteo_air_quality_qualification.json").relative_to(ROOT)
            ),
            "open_meteo_air_quality_periods": str(
                (AQDIR / "open_meteo_air_quality_period_coverage.json").relative_to(
                    ROOT
                )
            ),
            "open_meteo_weather_raw": str(wth_response_path.relative_to(ROOT)),
            "open_meteo_weather_audit": str(
                (WTHDIR / "open_meteo_weather_qualification.json").relative_to(ROOT)
            ),
            "open_meteo_weather_periods": str(
                (WTHDIR / "open_meteo_weather_period_coverage.json").relative_to(ROOT)
            ),
            "openaq_ledger": str(OPENAQ_LEDGER.relative_to(ROOT)),
            "official_station_intake_contract": str(STATION_CONTRACT.relative_to(ROOT)),
            "multi_source_pit_audit": str(PIT_AUDIT.relative_to(ROOT)),
        },
    }

    OUT_JSON.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    lines = [
        "# EAQI Five-Day Source Qualification — 10 December 2026",
        "",
        f"- Generated (UTC): {result['generated_at_utc']}",
        "- Scope: 26 governorates; Damietta excluded under the user's explicit approval and the CAMS spatial-support audit.",
        "- Requested product: PM2.5 + PM10, three Cairo-local periods, five complete future dates.",
        "",
        "## Executive decision",
        "",
        "**CAMS Global is structurally qualified as a 26-governorate forecast-output source, but the current PM forecasts do not supply five complete future Cairo dates.** The live Open-Meteo CAMS Global response supports three complete future dates in this snapshot. Weather variables cover all five dates but cannot substitute for missing particulate forecasts.",
        "",
        "No independent national PM2.5/PM10 station-label dataset is currently qualified. Supervised production training and operational release therefore remain blocked.",
        "",
        "## 1. CAMS Global — direct ADS archive",
        "",
        f"- Dataset: {cams['dataset']}",
        "- Coverage: 26/27 CAPMAS governorates; Damietta excluded because the 0.4-degree grid has no cell centre inside its polygon.",
        "- Grid resolution: 0.4 degrees; forecast surface fields are hourly; the tested lead range is 0–120 hours.",
        "- Both pollutants were present for 121 hourly leads in each tested 00/12 UTC run, with no missing or negative PM values in the downloaded region.",
        "- Native PM unit: kg m^-3; converted statistical display: µg/m³ using factor 10^9.",
        "",
        "| Cycle | Initialization UTC | Lead count | PM2.5 finite values | PM10 finite values | Complete future Cairo dates |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for run in cams_runs:
        lines.append(
            f"| {run['cycle_utc']} | {run['forecast_reference_time_utc']} | {run['lead_hours_count']} | "
            f"{run['pm2p5_stats']['finite_values']:,} | {run['pm10_stats']['finite_values']:,} | "
            f"{run['complete_future_cairo_dates']} |"
        )
    lines += [
        "",
        "Both downloaded NetCDF files and their ZIP archives passed SHA-256 verification. This was an archived historical run dated 1 December 2026; its later retrieval time does not prove when that run was originally published.",
        "",
        "ECMWF documents 5-day global forecasts issued at 00 and 12 UTC, hourly surface forecast fields, and nominal availability guarantees of 10:00 UTC and 22:00 UTC respectively. ADS is a non-time-critical service, so the documented schedule is not treated as exact response-bound publication evidence. citeturn768811view0",
        "",
        "## 2. Open-Meteo Air Quality — current CAMS Global response",
        "",
        f"- HTTP status: {aq['http_status']}; retrieved at {aq['response_received_at_utc']}.",
        f"- Coverage: {aq['governorate_count']}/26; PM2.5 and PM10 each have 121 valid hourly values for each governorate (leads 0–120).",
        "- The API returned a 168-hour time axis, but the last 47 particulate hourly slots were null.",
        f"- Complete future Cairo dates under the three-period contract: {', '.join(aq_full_days)} ({len(aq_full_days)}/5).",
        f"- Raw response SHA-256: {aq['raw_response_sha256']} (verified).",
        "",
        "| Cairo date | PM2.5 morning | midday | evening/night | PM10 morning | midday | evening/night |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for day in aq_daily:
        p25 = day["pm25_complete_governorates_by_period"]
        p10 = day["pm10_complete_governorates_by_period"]
        lines.append(
            f"| {day['date_cairo']} | {p25['morning']}/26 | {p25['midday']}/26 | {p25['evening_night']}/26 | "
            f"{p10['morning']}/26 | {p10['midday']}/26 | {p10['evening_night']}/26 |"
        )
    lines += [
        "",
        "The separate CAMS latest-model metadata endpoint reported an initialization at 00:00 UTC and availability at 09:41:24 UTC, but that metadata response is not bound to the exact air-quality payload. It cannot certify the run identity of that exact response. Open-Meteo documents a five-day CAMS Global source; a seven-day API time axis must not be mistaken for seven days of valid PM forecasts. citeturn784026search0",
        "",
        "## 3. Open-Meteo Weather — optional predictors",
        "",
        f"- HTTP status: {wth['http_status']}; retrieved at {wth['response_received_at_utc']}.",
        f"- Coverage: {wth['governorate_count']}/26; all 168 hours are complete for all six requested weather variables in every governorate.",
        "- All five future Cairo dates, 11–15 December 2026, have complete morning, midday and evening/night weather features.",
        f"- Raw response SHA-256: {wth['response_sha256']} (verified).",
        "- Weather is a predictor candidate only. Complete weather data do not extend the PM2.5/PM10 target horizon.",
        "",
        "## 4. Independent measured station sources",
        "",
        "- OpenAQ inventory: 4 locations, 12 sensors, 4 PM2.5 sensors, 0 PM10 sensors. Three PM2.5 sensors had observations, but zero sensors passed sensor-quality, calibration, independent owner-approval and provider-availability gates. These are station-point observations concentrated around Cairo, not national governorate-area labels.",
        "- CHMESR/EEAA: CHMESR written permission is recorded as user-confirmed; a separate EEAA permission is not treated as required under that basis. However, no official station dataset or provider data dictionary has been received in the project. The intake contract and empty templates are ready, but no official PM2.5/PM10 training labels are currently eligible.",
        "- Existing multi-source PIT audit: 19 panels audited and 0 PIT-ready rows. CAMS Global historical panels, Open-Meteo historical Bronze, OpenAQ station observations and EAC4 remain blocked for historical as-of training under current evidence.",
        "",
        "## 5. Other candidate source",
        "",
        "- NASA GEOS-CF documents near-surface PM2.5 and PM10 and a five-day forecast. NASA describes it as a research product and says forecasts are usually available around eight hours after the daily 09 UTC cycle. It does not extend the horizon beyond CAMS Global and has not yet been downloaded or tested for Egypt. citeturn627226view0",
        "- CAMS EAC4 remains retrospective reanalysis, not a forward forecast or station truth.",
        "",
        "## 6. Final decisions and next gate",
        "",
        "| Source | Qualification | Allowed role now |",
        "|---|---|---|",
        "| CAMS Global direct ADS | Structurally qualified, 26 governorates, 0–120 h | Forecast-output research/input candidate |",
        "| Open-Meteo AQ (cams_global) | Live response qualified for 3 complete future dates | Current CAMS forecast mirror; not an independent model or station truth |",
        "| Open-Meteo Weather | 5 complete Cairo dates verified | Optional forecast predictors only |",
        "| OpenAQ station PM2.5 | Not approved | Reference/diagnostics only after QA |",
        "| CHMESR/EEAA | Permission user-confirmed; data not received | Intended independent labels after actual release and QA |",
        "| CAMS EAC4 | Research reanalysis only | Historical analysis only |",
        "| NASA GEOS-CF | Candidate not tested in Egypt | Possible independent model comparator; same 5-day horizon |",
        "",
        "**Step 1 is complete with a material horizon gap.** The 26-governorate scope is accepted and Damietta is excluded without spatial substitution. The live PM forecast response supplies only three complete future Cairo dates with the required overnight period. A five-day weather forecast cannot fill the missing PM forecast horizon.",
        "",
        "To preserve five complete future dates, the project needs a particulate forecast source with a longer usable horizon than the currently tested five-day models, or a formally changed product requirement. Separately, supervised training against measured air quality remains blocked until the real CHMESR/EEAA station delivery, data dictionary and QA/calibration evidence are qualified.",
        "",
        "No values were imputed, no outside-polygon cells were substituted, no model was trained, and no cloud job, deployment, registry write, Git commit or push was performed.",
        "",
        "## Evidence folders",
        "",
        f"- CAMS Global: {CAMSDIR.relative_to(ROOT)}",
        f"- Open-Meteo Air Quality: {AQDIR.relative_to(ROOT)}",
        f"- Open-Meteo Weather: {WTHDIR.relative_to(ROOT)}",
        f"- Machine-readable decision: {OUT_JSON.relative_to(ROOT)}",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("SOURCE_QUALIFICATION_REPORT_BUILT")
    print(f"JSON={OUT_JSON}")
    print(f"MARKDOWN={OUT_MD}")
    print(
        f"CAMS_ARTIFACTS_VERIFIED={sum(1 for item in cams_integrity if item['verified'])}/{len(cams_integrity)}"
    )
    print(f"OPEN_METEO_AQ_SHA_VERIFIED={aq_integrity}")
    print(f"OPEN_METEO_WEATHER_SHA_VERIFIED={wth_integrity}")
    print(f"AQ_COMPLETE_FUTURE_CAIRO_DATES={aq_full_days}")
    print(f"WEATHER_FULL_FUTURE_DATES={wth_full_days_by_var['temperature_2m']}")


if __name__ == "__main__":
    main()
