"""Read models and controlled writes for the EAQI operational OLTP dashboard.

This module deliberately stays inside the PostgreSQL operations database. It
never queries analytical Delta/Unity Catalog tables and never controls Docker.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def _dict_rows(cursor) -> list[dict[str, Any]]:
    names = [item.name for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def classify_service_sample(
    state: str | None,
    health_status: str | None,
    observed_at: datetime | None,
    *,
    now: datetime | None = None,
    freshness_minutes: int = 5,
) -> str:
    """Return a stable UI status without treating missing healthchecks as failures."""
    if observed_at is None:
        return "never sampled"
    now = now or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if now - observed_at > timedelta(minutes=freshness_minutes):
        return "stale"
    if state in {"missing", "dead", "exited", "created"}:
        return "unhealthy"
    if state != "running" or health_status == "unhealthy":
        return "unhealthy"
    if health_status == "healthy":
        return "healthy"
    return "running · no healthcheck"


def mask_recipient_ref(value: str | None) -> str:
    """Avoid exposing full external recipient references in dashboard tables."""
    if not value:
        return "—"
    value = str(value)
    if len(value) <= 4:
        return "••••"
    return f"••••{value[-4:]}"


def fetch_overview(conn, freshness_minutes: int = 5) -> dict[str, Any]:
    row = conn.execute(
        """
        WITH latest AS (
            SELECT DISTINCT ON (service_key)
                service_key, state, health_status, observed_at
            FROM service_status_events
            ORDER BY service_key, observed_at DESC
        ),
        service_counts AS (
            SELECT
                COUNT(*) FILTER (WHERE s.is_enabled) AS monitored_services,
                COUNT(*) FILTER (
                    WHERE s.is_enabled AND l.observed_at >= now() - make_interval(mins => %s)
                    AND l.state = 'running'
                ) AS running_services,
                COUNT(*) FILTER (
                    WHERE s.is_enabled AND l.observed_at >= now() - make_interval(mins => %s)
                    AND l.state = 'running' AND l.health_status = 'healthy'
                ) AS healthy_services,
                COUNT(*) FILTER (
                    WHERE s.is_enabled AND l.observed_at >= now() - make_interval(mins => %s)
                    AND (l.state <> 'running' OR l.health_status = 'unhealthy')
                ) AS unhealthy_services,
                COUNT(*) FILTER (
                    WHERE s.is_enabled AND (
                        l.observed_at IS NULL OR l.observed_at < now() - make_interval(mins => %s)
                    )
                ) AS stale_services
            FROM service_registry s
            LEFT JOIN latest l USING (service_key)
        )
        SELECT
            service_counts.*,
            (SELECT COUNT(*) FROM notification_events WHERE status='open') AS open_notifications,
            (SELECT COUNT(*) FROM notification_deliveries WHERE status='pending') AS pending_deliveries,
            (SELECT COUNT(*) FROM notification_deliveries WHERE status='failed') AS failed_deliveries,
            (SELECT COUNT(*) FROM anomaly_alerts WHERE suppressed_at IS NULL) AS unsuppressed_alerts,
            (SELECT COUNT(*) FROM control_action_audit WHERE requested_at >= now() - interval '24 hours') AS control_actions_24h
        FROM service_counts
        """,
        (freshness_minutes, freshness_minutes, freshness_minutes, freshness_minutes),
    ).fetchone()
    # Keep the result shape explicit and independent of cursor row factories.
    keys = [
        "monitored_services",
        "running_services",
        "healthy_services",
        "unhealthy_services",
        "stale_services",
        "open_notifications",
        "pending_deliveries",
        "failed_deliveries",
        "unsuppressed_alerts",
        "control_actions_24h",
    ]
    return dict(zip(keys, row))


def fetch_services(
    conn,
    *,
    search: str = "",
    category: str | None = None,
    include_disabled: bool = False,
    freshness_minutes: int = 5,
) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT
            s.service_key, s.service_code, s.service_name, s.service_category,
            s.is_enabled, s.is_controllable,
            e.state, e.health_status, e.observed_at, e.restart_count,
            e.cpu_percent, e.memory_bytes, e.details,
            CASE
              WHEN e.observed_at IS NULL THEN 'never sampled'
              WHEN e.observed_at < now() - make_interval(mins => %s) THEN 'stale'
              WHEN e.state IN ('missing','dead','exited','created') THEN 'unhealthy'
              WHEN e.state <> 'running' OR e.health_status='unhealthy' THEN 'unhealthy'
              WHEN e.health_status='healthy' THEN 'healthy'
              ELSE 'running · no healthcheck'
            END AS dashboard_status
        FROM service_registry s
        LEFT JOIN LATERAL (
            SELECT * FROM service_status_events x
            WHERE x.service_key=s.service_key
            ORDER BY x.observed_at DESC LIMIT 1
        ) e ON true
        WHERE (%s OR s.is_enabled)
          AND (%s = '' OR s.service_code ILIKE %s OR s.service_name ILIKE %s)
          AND (%s::text IS NULL OR s.service_category=%s::text)
        ORDER BY s.is_enabled DESC, s.service_category, s.service_name
        """,
        (
            freshness_minutes,
            include_disabled,
            search,
            f"%{search}%",
            f"%{search}%",
            category,
            category,
        ),
    )
    return _dict_rows(cursor)


def fetch_service_history(
    conn, service_key: int, hours: int = 24
) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT observed_at, state, health_status, cpu_percent, memory_bytes,
               restart_count, details
        FROM service_status_events
        WHERE service_key=%s
          AND observed_at >= now() - make_interval(hours => %s)
        ORDER BY observed_at
        """,
        (service_key, hours),
    )
    return _dict_rows(cursor)


def fetch_alerts(
    conn,
    *,
    include_suppressed: bool = False,
    severity: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT alert_id, window_start, source_code, source_name,
               governorate_code, governorate_name, metric_code, metric_name,
               unit, observed_value, baseline_median, baseline_mad,
               deviation_score, severity, message, created_at,
               telegram_sent_at, suppressed_at, suppression_reason
        FROM anomaly_alerts
        WHERE (%s::boolean OR suppressed_at IS NULL)
          AND (%s::text IS NULL OR severity=%s::text)
        ORDER BY created_at DESC
        LIMIT %s
        """,
        (include_suppressed, severity, severity, limit),
    )
    return _dict_rows(cursor)


def suppress_alert(conn, alert_id: int, reason: str) -> bool:
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("A suppression reason is required.")
    row = conn.execute(
        """
        UPDATE anomaly_alerts
        SET suppressed_at=now(), suppression_reason=%s
        WHERE alert_id=%s AND suppressed_at IS NULL
        RETURNING alert_id
        """,
        (reason[:500], alert_id),
    ).fetchone()
    return row is not None


def fetch_notifications(
    conn,
    *,
    status: str | None = None,
    category: str | None = None,
    severity: str | None = None,
    search: str = "",
    limit: int = 100,
) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT
            e.notification_id, e.event_key, e.category, e.severity,
            e.title, e.message, e.source_component, e.status, e.dedupe_key,
            e.first_seen_at, e.last_seen_at, e.resolved_at, e.metadata,
            COUNT(DISTINCT d.delivery_id) AS delivery_count,
            COALESCE(string_agg(DISTINCT d.status, ', ' ORDER BY d.status), 'not queued') AS delivery_states
        FROM notification_events e
        LEFT JOIN notification_deliveries d USING (notification_id)
        WHERE (%s::text IS NULL OR e.status=%s::text)
          AND (%s::text IS NULL OR e.category=%s::text)
          AND (%s::text IS NULL OR e.severity=%s::text)
          AND (%s = '' OR e.title ILIKE %s OR e.message ILIKE %s OR e.event_key ILIKE %s)
        GROUP BY e.notification_id
        ORDER BY e.first_seen_at DESC
        LIMIT %s
        """,
        (
            status,
            status,
            category,
            category,
            severity,
            severity,
            search,
            f"%{search}%",
            f"%{search}%",
            f"%{search}%",
            limit,
        ),
    )
    return _dict_rows(cursor)


def resolve_notification(conn, notification_id: int) -> bool:
    row = conn.execute(
        """
        UPDATE notification_events
        SET status='resolved',
            resolved_at=COALESCE(resolved_at, now()),
            last_seen_at=GREATEST(last_seen_at, now())
        WHERE notification_id=%s AND status='open'
        RETURNING notification_id
        """,
        (notification_id,),
    ).fetchone()
    return row is not None


def fetch_delivery_summary(conn) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT status, COUNT(*) AS delivery_count,
               COALESCE(SUM(attempt_count), 0) AS attempts
        FROM notification_deliveries
        GROUP BY status
        ORDER BY status
        """
    )
    return _dict_rows(cursor)


def fetch_deliveries(
    conn, *, status: str | None = None, limit: int = 100
) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT d.delivery_id, d.status, d.attempt_count, d.attempted_at,
               d.sent_at, d.last_error, d.external_message_id,
               e.notification_id, e.category, e.severity, e.title,
               r.display_name, RIGHT(r.recipient_ref, 4) AS recipient_suffix
        FROM notification_deliveries d
        JOIN notification_events e USING (notification_id)
        JOIN notification_recipients r USING (recipient_id)
        WHERE (%s::text IS NULL OR d.status=%s::text)
        ORDER BY COALESCE(d.attempted_at, e.first_seen_at) DESC, d.delivery_id DESC
        LIMIT %s
        """,
        (status, status, limit),
    )
    return _dict_rows(cursor)


def fetch_delivery_attempts(
    conn, delivery_id: int, limit: int = 30
) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT attempt_id, attempted_at, outcome, error_type, response_code
        FROM notification_delivery_attempts
        WHERE delivery_id=%s
        ORDER BY attempted_at DESC
        LIMIT %s
        """,
        (delivery_id, limit),
    )
    return _dict_rows(cursor)


def fetch_recipients(conn) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT recipient_id, channel, display_name, is_active,
               RIGHT(recipient_ref, 4) AS recipient_suffix
        FROM notification_recipients
        ORDER BY is_active DESC, recipient_id
        """
    )
    return _dict_rows(cursor)


def fetch_preferences(conn, recipient_id: int) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT preference_id, category, enabled, min_severity,
               cooldown_seconds, updated_at
        FROM notification_preferences
        WHERE recipient_id=%s
        ORDER BY category
        """,
        (recipient_id,),
    )
    return _dict_rows(cursor)


def update_preferences(conn, recipient_id: int, values: list[dict[str, Any]]) -> int:
    updated = 0
    with conn.transaction():
        for item in values:
            cursor = conn.execute(
                """
                UPDATE notification_preferences
                SET enabled=%s, min_severity=%s, cooldown_seconds=%s, updated_at=now()
                WHERE preference_id=%s AND recipient_id=%s
                """,
                (
                    bool(item["enabled"]),
                    item["min_severity"],
                    max(0, min(604800, int(item["cooldown_seconds"]))),
                    int(item["preference_id"]),
                    recipient_id,
                ),
            )
            updated += cursor.rowcount
    return updated


def queue_test_notification(conn, event_key: str) -> bool:
    row = conn.execute(
        """
        INSERT INTO notification_events(
            event_key, category, severity, title, message, source_component
        )
        VALUES (%s, 'system', 'info', 'Operations dashboard test',
                'The EAQI operations notification pipeline received a user-requested test event.',
                'operations-dashboard')
        ON CONFLICT (event_key) DO NOTHING
        RETURNING notification_id
        """,
        (event_key,),
    ).fetchone()
    return row is not None


def fetch_control_actions(conn, limit: int = 100) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT a.action_id, a.requested_at, a.completed_at, a.actor,
               s.service_code, a.action, a.result, a.request_id, a.details
        FROM control_action_audit a
        LEFT JOIN service_registry s USING (service_key)
        ORDER BY a.requested_at DESC
        LIMIT %s
        """,
        (limit,),
    )
    return _dict_rows(cursor)


def fetch_db_diagnostics(conn) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT current_database(), current_user, version(),
               pg_size_pretty(pg_database_size(current_database())),
               pg_postmaster_start_time()
        """
    ).fetchone()
    return dict(
        zip(["database", "role", "version", "database_size", "server_started_at"], row)
    )


def fetch_migrations(conn) -> list[dict[str, Any]]:
    cursor = conn.execute(
        "SELECT version, applied_at FROM platform_migrations ORDER BY version"
    )
    return _dict_rows(cursor)


def fetch_table_stats(conn) -> list[dict[str, Any]]:
    cursor = conn.execute(
        """
        SELECT
            relname AS table_name,
            n_live_tup::bigint AS estimated_rows,
            pg_size_pretty(pg_total_relation_size(relid)) AS total_size,
            last_analyze,
            last_autoanalyze
        FROM pg_stat_user_tables
        WHERE schemaname='public'
        ORDER BY pg_total_relation_size(relid) DESC, relname
        """
    )
    return _dict_rows(cursor)
