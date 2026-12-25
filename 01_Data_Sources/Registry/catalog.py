"""Validated, fail-closed catalog for every EAQI data-source family.

The catalog is intentionally separate from SOURCE_REGISTRY: that registry
contains only external sources with implemented Event Hubs ingestion adapters.
This broader catalog records research archives, partner-delivery sources,
reference dimensions and future candidates without pretending they are live
connectors or operationally qualified.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


CATALOG_PATH = Path(__file__).with_name("catalog.json")

RUNTIME_STATUSES = {
    "runtime_client_enabled",
    "local_research_archive",
    "awaiting_data_delivery",
    "candidate_only",
    "reference_only",
    "derived_only",
}


class SourceCatalogError(ValueError):
    """Raised when the source catalog violates its schema or governance rules."""


def validate_source_catalog(
    catalog: dict[str, Any],
    runtime_registry: dict[str, Any] | None = None,
) -> list[str]:
    """Return all catalog validation errors; no source is silently promoted."""
    errors: list[str] = []
    if not isinstance(catalog, dict):
        return ["catalog root must be an object"]

    if catalog.get("catalog_version") != "1.1.0":
        errors.append("catalog_version must be '1.1.0'")

    geography = catalog.get("geography")
    if not isinstance(geography, dict) or geography.get("target_governorates") != 27:
        errors.append("geography.target_governorates must be 27; provider coverage belongs in source-specific qualification")

    sources = catalog.get("sources")
    if not isinstance(sources, list) or not sources:
        return errors + ["sources must be a non-empty list"]

    if runtime_registry is None:
        from ingestion.sources import SOURCE_REGISTRY

        runtime_registry = dict(SOURCE_REGISTRY)

    from ingestion.config.settings import settings

    configured_variables = {
        "open_meteo_air_quality": list(settings.OPEN_METEO_AIR_QUALITY_VARIABLES),
        "open_meteo_weather": list(settings.OPEN_METEO_WEATHER_VARIABLES),
    }

    seen: set[str] = set()
    for index, source in enumerate(sources):
        prefix = f"sources[{index}]"
        if not isinstance(source, dict):
            errors.append(f"{prefix} must be an object")
            continue

        source_id = source.get("source_id")
        if not isinstance(source_id, str) or not source_id.strip():
            errors.append(f"{prefix}.source_id must be a non-empty string")
        elif source_id in seen:
            errors.append(f"duplicate source_id: {source_id}")
        else:
            seen.add(source_id)

        status = source.get("runtime_status")
        if status not in RUNTIME_STATUSES:
            errors.append(f"{prefix}.runtime_status is unsupported: {status!r}")

        runtime_code = source.get("runtime_source_code")
        if status == "runtime_client_enabled":
            if not runtime_code:
                errors.append(
                    f"{prefix} needs runtime_source_code for an enabled client"
                )
            elif runtime_code not in runtime_registry:
                errors.append(
                    f"{prefix}.runtime_source_code {runtime_code!r} is not in SOURCE_REGISTRY"
                )
        elif runtime_code is not None:
            errors.append(
                f"{prefix}.runtime_source_code must be null unless the client is enabled"
            )

        if not source.get("provider") or not source.get("product"):
            errors.append(f"{prefix} needs provider and product")
        if not source.get("family") or not source.get("independence_group"):
            errors.append(f"{prefix} needs family and independence_group")
        if not isinstance(source.get("blockers"), list):
            errors.append(f"{prefix}.blockers must be a list")

        if source_id in configured_variables:
            if source.get("variables") != configured_variables[source_id]:
                errors.append(
                    f"{prefix}.variables must exactly match the runtime request configuration"
                )

        if source_id == "openaq_station_observations":
            if source.get("variables") != [
                "sensor.parameter.name (dynamic; read from each OpenAQ sensor record)"
            ]:
                errors.append(
                    f"{prefix}.variables must describe dynamic per-sensor parameters, not a fixed pollutant list"
                )
            snapshot = source.get("inventory_snapshot")
            if not isinstance(snapshot, dict) or not snapshot.get("observed_at_utc"):
                errors.append(f"{prefix}.inventory_snapshot needs an evidence timestamp")
            elif source.get("training_label_eligible") is True and snapshot.get(
                "training_labels_approved"
            ) == 0:
                errors.append(
                    f"{prefix} cannot be training-label eligible when the latest qualified snapshot approved zero labels"
                )

        if source.get("operational_predictor_eligible") is True:
            gate = source.get("operational_gate_status")
            if gate != "PASS" or source.get("blockers"):
                errors.append(
                    f"{prefix} cannot be operationally eligible without a PASS gate and no blockers"
                )

        if source.get("training_label_eligible") is True:
            if source.get("family") != "ground_station_observations":
                errors.append(
                    f"{prefix} cannot be a training label unless it is a ground-station observation"
                )
            if not source.get("training_approval_ref"):
                errors.append(
                    f"{prefix} needs training_approval_ref before label eligibility can be true"
                )

        if source.get("ingestion_mode") == "approved_partner_file_intake":
            if not source.get("authorization_status") or not source.get(
                "intake_templates"
            ):
                errors.append(
                    f"{prefix} partner intake needs authorization status and intake templates"
                )

    if seen and len(seen) != len(sources):
        errors.append("source_id values must be unique")
    return errors


def load_source_catalog(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the versioned source catalog."""
    catalog_path = Path(path) if path is not None else CATALOG_PATH
    try:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SourceCatalogError(
            f"Unable to read source catalog: {catalog_path}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise SourceCatalogError(
            f"Invalid JSON source catalog at line {exc.lineno}, column {exc.colno}"
        ) from exc

    errors = validate_source_catalog(catalog)
    if errors:
        raise SourceCatalogError("; ".join(errors))
    return catalog


def build_ingestion_readiness_summary(
    catalog: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Summarize source routes without making network calls or launching jobs."""
    payload = catalog if catalog is not None else load_source_catalog()
    errors = validate_source_catalog(payload)
    if errors:
        raise SourceCatalogError("; ".join(errors))

    sources = payload["sources"]
    status_counts = dict(sorted(Counter(s["runtime_status"] for s in sources).items()))
    routes = []
    for source in sources:
        status = source["runtime_status"]
        if status == "runtime_client_enabled":
            if source.get("requires_api_key") and source.get("optional_when_unconfigured"):
                route_status = "CLIENT_IMPLEMENTED_OPTIONAL_AUTH"
            elif source.get("scheduled_orchestration"):
                route_status = "CLIENT_IMPLEMENTED_SCHEDULED"
            else:
                route_status = "CLIENT_IMPLEMENTED"
        elif status == "local_research_archive":
            route_status = "LOCAL_ARCHIVE_RESEARCH_ONLY"
        elif status == "awaiting_data_delivery":
            route_status = "WAITING_FOR_PROVIDER_DATA"
        elif status == "candidate_only":
            route_status = "NOT_YET_QUALIFIED"
        elif status == "reference_only":
            route_status = "REFERENCE_DIMENSION_ONLY"
        else:
            route_status = "DERIVED_ASSET_ONLY"
        routes.append(
            {
                "source_id": source["source_id"],
                "runtime_status": status,
                "route_status": route_status,
                "runtime_source_code": source.get("runtime_source_code"),
                "activation_condition": source.get("activation_condition"),
                "scheduled_orchestration": list(source.get("scheduled_orchestration", [])),
                "requires_api_key": bool(source.get("requires_api_key")),
                "operational_predictor_eligible": bool(
                    source.get("operational_predictor_eligible")
                ),
                "training_label_eligible": bool(source.get("training_label_eligible")),
                "blockers": list(source["blockers"]),
            }
        )

    return {
        "catalog_version": payload["catalog_version"],
        "source_count": len(sources),
        "runtime_status_counts": status_counts,
        "implemented_runtime_clients": sum(
            source["runtime_status"] == "runtime_client_enabled" for source in sources
        ),
        "scheduled_orchestration_sources": sum(
            bool(source.get("scheduled_orchestration"))
            for source in sources
            if source["runtime_status"] == "runtime_client_enabled"
        ),
        "optional_auth_runtime_clients": sum(
            bool(source.get("requires_api_key") and source.get("optional_when_unconfigured"))
            for source in sources
            if source["runtime_status"] == "runtime_client_enabled"
        ),
        "operational_predictor_eligible_sources": sum(
            source.get("operational_predictor_eligible") is True for source in sources
        ),
        "training_label_eligible_sources": sum(
            source.get("training_label_eligible") is True for source in sources
        ),
        "routes": routes,
    }
