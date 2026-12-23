"""Collect Docker lifecycle, health and resource telemetry with bounded retention."""

from __future__ import annotations

import json
import logging
import os
import time
from urllib.request import urlopen

import psycopg
from psycopg.conninfo import make_conninfo

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("PlatformCollector")
PROJECT = os.getenv("COMPOSE_PROJECT_NAME")
API = os.getenv("DOCKER_API_URL", "http://docker-socket-proxy:2375").rstrip("/")
INTERVAL = max(20, int(os.getenv("COLLECTOR_INTERVAL_SECONDS", "60")))
RETENTION_DAYS = max(7, int(os.getenv("SERVICE_STATUS_RETENTION_DAYS", "30")))


def docker_get(path: str, timeout: int = 8):
    with urlopen(API + path, timeout=timeout) as response:
        return json.loads(response.read())


def resolve_compose_project(containers: list[dict]) -> str:
    """Identify this collector's Compose project without assuming a fixed name."""
    if PROJECT:
        return PROJECT
    projects = {
        labels.get("com.docker.compose.project")
        for item in containers
        for labels in [item.get("Labels") or {}]
        if labels.get("com.docker.compose.service") == "platform-collector"
        and labels.get("com.docker.compose.project")
    }
    if len(projects) != 1:
        raise RuntimeError(
            "Could not uniquely identify the platform-collector Compose project; "
            "set COMPOSE_PROJECT_NAME explicitly."
        )
    return next(iter(projects))


def resource_sample(
    container_id: str,
) -> tuple[int | None, float | None, int | None, str]:
    """Return restart count, bounded CPU percentage, memory bytes and health."""
    try:
        inspected = docker_get(f"/containers/{container_id}/json")
        state = inspected.get("State") or {}
        health = (state.get("Health") or {}).get("Status")
        health_status = health if health in {"healthy", "unhealthy"} else "unknown"
        restart_count = inspected.get("RestartCount")
    except Exception as exc:
        return None, None, None, f"inspect_error:{type(exc).__name__}"

    cpu_percent = None
    memory_bytes = None
    try:
        stats = docker_get(f"/containers/{container_id}/stats?stream=false", timeout=5)
        cpu = stats.get("cpu_stats") or {}
        previous = stats.get("precpu_stats") or {}
        cpu_delta = (cpu.get("cpu_usage") or {}).get("total_usage", 0) - (
            previous.get("cpu_usage") or {}
        ).get("total_usage", 0)
        system_delta = cpu.get("system_cpu_usage", 0) - previous.get(
            "system_cpu_usage", 0
        )
        online_cpus = (
            cpu.get("online_cpus")
            or len((cpu.get("cpu_usage") or {}).get("percpu_usage") or [])
            or 1
        )
        if cpu_delta > 0 and system_delta > 0:
            cpu_percent = min(
                100.0, max(0.0, 100.0 * cpu_delta / system_delta * online_cpus)
            )
        memory = stats.get("memory_stats") or {}
        memory_bytes = memory.get("usage")
    except Exception as exc:
        log.debug(
            "Resource stats unavailable for container %s (%s)",
            container_id[:12],
            type(exc).__name__,
        )

    return restart_count, cpu_percent, memory_bytes, health_status


def emit_transition(
    conn, service: str, previous: tuple, state: str, health: str, status: str
):
    previous_state, previous_health = previous
    if previous_state == "running" and state != "running":
        category, severity, event_type = "infrastructure", "critical", "down"
        title = f"Service stopped: {service}"
        message = f"{service} is {state}. Docker status: {status}"
    elif previous_state != "running" and state == "running":
        category, severity, event_type = "infrastructure", "warning", "recovered"
        title = f"Service recovered: {service}"
        message = f"{service} is running again."
    elif previous_health == "healthy" and health == "unhealthy":
        category, severity, event_type = "infrastructure", "critical", "unhealthy"
        title = f"Service unhealthy: {service}"
        message = f"{service} health check is unhealthy. Docker status: {status}"
    elif previous_health == "unhealthy" and health == "healthy":
        category, severity, event_type = "infrastructure", "warning", "health-recovered"
        title = f"Service health recovered: {service}"
        message = f"{service} health check is healthy again."
    else:
        return

    bucket = int(time.time() // 300)
    conn.execute(
        """
        INSERT INTO notification_events(
            event_key,category,severity,title,message,source_component,dedupe_key
        ) VALUES(%s,%s,%s,%s,%s,'docker-collector',%s)
        ON CONFLICT(event_key) DO NOTHING
        """,
        (
            f"service-{event_type}:{service}:{bucket}",
            category,
            severity,
            title,
            message,
            f"service:{service}",
        ),
    )


def registered_service_sample(current: dict, service_code: str) -> tuple:
    """Return the current Docker sample or an explicit missing-container state."""
    return current.get(service_code) or (
        "missing",
        "unhealthy",
        None,
        None,
        None,
        "Container absent from Docker inventory",
        "",
    )


def _service_sample_details(
    container_id: str,
    docker_status: str,
    cpu_percent: float | None,
    memory_bytes: int | None,
) -> dict:
    """Build safe operational metadata without assuming optional samples exist."""
    return {
        "docker_status": docker_status,
        "container_id_prefix": (container_id or "")[:12],
        "container_missing": not bool(container_id),
        "resource_metrics_available": cpu_percent is not None
        or memory_bytes is not None,
    }


def main():
    info = make_conninfo(
        host=os.environ["PGHOST"],
        port=os.getenv("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
        connect_timeout=10,
        application_name="egypt-air-quality-platform-collector",
    )
    last_retention = 0.0
    while True:
        try:
            containers = docker_get("/containers/json?all=1")
            project = resolve_compose_project(containers)
            current = {}
            for item in containers:
                labels = item.get("Labels") or {}
                if labels.get("com.docker.compose.project") != project:
                    continue
                service = labels.get("com.docker.compose.service")
                if not service:
                    continue
                state = item.get("State", "unknown")
                status = item.get("Status", "")
                restart_count, cpu_percent, memory_bytes, inspected_health = (
                    resource_sample(item.get("Id", ""))
                )
                health = inspected_health
                if state != "running":
                    health = "unhealthy"
                current[service] = (
                    state,
                    health,
                    restart_count,
                    cpu_percent,
                    memory_bytes,
                    status,
                    item.get("Id", ""),
                )

            with psycopg.connect(info) as conn:
                with conn.transaction():
                    # The registry is the expected long-running service inventory.
                    # Disabled/retired/profile-only services are intentionally skipped.
                    registry_rows = conn.execute(
                        """
                        SELECT service_key,service_code
                        FROM service_registry
                        WHERE is_enabled
                        ORDER BY service_code
                        """
                    ).fetchall()
                    for key, service in registry_rows:
                        (
                            state,
                            health,
                            restarts,
                            cpu,
                            memory,
                            status,
                            container_id,
                        ) = registered_service_sample(current, service)

                        previous = conn.execute(
                            """
                            SELECT state,health_status FROM service_status_events
                            WHERE service_key=%s ORDER BY observed_at DESC LIMIT 1
                            """,
                            (key,),
                        ).fetchone()
                        conn.execute(
                            """
                            INSERT INTO service_status_events(
                                service_key,state,health_status,restart_count,
                                cpu_percent,memory_bytes,details
                            ) VALUES(%s,%s,%s,%s,%s,%s,%s::jsonb)
                            """,
                            (
                                key,
                                state,
                                health,
                                restarts,
                                cpu,
                                memory,
                                json.dumps(
                                    _service_sample_details(
                                        container_id, status, cpu, memory
                                    )
                                ),
                            ),
                        )
                        if previous:
                            emit_transition(
                                conn, service, previous, state, health, status
                            )

                    now = time.monotonic()
                    if now - last_retention >= 3600:
                        deleted = conn.execute(
                            "DELETE FROM service_status_events WHERE observed_at < now() - make_interval(days => %s)",
                            (RETENTION_DAYS,),
                        ).rowcount
                        last_retention = now
                        if deleted:
                            log.info(
                                "Pruned %s service samples older than %s days",
                                deleted,
                                RETENTION_DAYS,
                            )

            time.sleep(INTERVAL)
        except Exception as exc:
            log.exception("Collector cycle failed")
            time.sleep(min(INTERVAL, 30))


if __name__ == "__main__":
    main()
