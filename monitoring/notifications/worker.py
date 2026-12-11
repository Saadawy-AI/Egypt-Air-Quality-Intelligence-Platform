"""Central Telegram delivery worker with DB-backed deduplication, cooldowns and retry history."""

import html
import logging
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import psycopg
import requests
from psycopg.conninfo import make_conninfo

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
_cairo_formatter = logging.Formatter(
    "%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S %Z",
)
_cairo_formatter.converter = lambda timestamp: datetime.fromtimestamp(
    timestamp, ZoneInfo(os.getenv("PROJECT_TIMEZONE", "Africa/Cairo"))
).timetuple()
for _handler in logging.getLogger().handlers:
    _handler.setFormatter(_cairo_formatter)

log = logging.getLogger("NotificationWorker")
POLL = max(10, int(os.getenv("NOTIFICATION_POLL_SECONDS", "20")))


def conninfo():
    return make_conninfo(
        host=os.environ["PGHOST"],
        port=os.getenv("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
        connect_timeout=10,
        application_name="egypt-air-quality-notification-worker",
    )


def prepare(conn):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False

    with conn.transaction():
        conn.execute(
            """
            INSERT INTO notification_recipients(channel, recipient_ref, display_name)
            VALUES ('telegram', %s, 'Primary Telegram recipient')
            ON CONFLICT (channel, recipient_ref) DO NOTHING
            """,
            (chat,),
        )
        recipient_id = conn.execute(
            "SELECT recipient_id FROM notification_recipients WHERE channel='telegram' AND recipient_ref=%s",
            (chat,),
        ).fetchone()[0]

        categories = (
            ("airflow", "warning", 900),
            ("iot", "warning", 900),
            ("infrastructure", "warning", 900),
            ("pipeline", "warning", 900),
            ("ml", "warning", 900),
            ("pollution", "warning", 900),
            ("anomaly", "warning", 21600),
            ("anomaly_recovery", "info", 0),
            ("system", "warning", 900),
        )
        for category, default_severity, default_cooldown in categories:
            conn.execute(
                """
                INSERT INTO notification_preferences(
                    recipient_id, category, min_severity, cooldown_seconds, enabled
                )
                VALUES (%s, %s, %s, %s, true)
                ON CONFLICT (recipient_id, category) DO NOTHING
                """,
                (recipient_id, category, default_severity, default_cooldown),
            )
    return True


def enqueue(conn):
    """Queue eligible events and respect per-category/per-series cooldowns."""
    with conn.transaction():
        conn.execute(
            """
            INSERT INTO notification_deliveries(notification_id, recipient_id, channel)
            SELECT e.notification_id, r.recipient_id, 'telegram'
            FROM notification_events e
            CROSS JOIN notification_recipients r
            LEFT JOIN notification_preferences p
              ON p.recipient_id=r.recipient_id AND p.category=e.category
            WHERE e.status='open'
              AND r.channel='telegram'
              AND r.is_active
              AND (
                p.preference_id IS NULL
                OR (
                  p.enabled
                  AND CASE p.min_severity
                    WHEN 'critical' THEN e.severity='critical'
                    WHEN 'warning' THEN e.severity IN ('warning','critical')
                    WHEN 'info' THEN true
                    ELSE false
                  END
                )
              )
              AND NOT EXISTS (
                SELECT 1
                FROM notification_deliveries previous_delivery
                JOIN notification_events previous_event
                  USING (notification_id)
                WHERE previous_delivery.recipient_id=r.recipient_id
                  AND previous_delivery.status='sent'
                  AND previous_delivery.sent_at >=
                      now() - make_interval(secs => COALESCE(p.cooldown_seconds, 900))
                  AND previous_event.category=e.category
                  AND previous_event.dedupe_key IS NOT NULL
                  AND previous_event.dedupe_key=e.dedupe_key
              )
            ON CONFLICT (notification_id, recipient_id) DO NOTHING
            """
        )


def deliver(conn):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        return 0

    rows = conn.execute(
        """
        SELECT d.delivery_id, r.recipient_ref, e.title, e.message, e.category
        FROM notification_deliveries d
        JOIN notification_recipients r USING (recipient_id)
        JOIN notification_events e USING (notification_id)
        WHERE d.status IN ('pending','failed')
          AND d.attempt_count < 8
          AND r.is_active
          AND (
            d.attempted_at IS NULL
            OR d.attempted_at <= now() - make_interval(
                secs => LEAST(3600, 30 * power(2, GREATEST(d.attempt_count - 1, 0)))::int
            )
          )
        ORDER BY d.delivery_id
        LIMIT 25
        """
    ).fetchall()

    sent = 0
    for delivery_id, chat, title, message, category in rows:
        try:
            payload = {
                "chat_id": chat,
                "text": (
                    f"<b>{html.escape(str(title))}</b>\n{html.escape(str(message))}"
                    if category in ("anomaly", "anomaly_recovery")
                    else f"{title}\n{message}"
                ),
                "disable_web_page_preview": True,
            }
            if category in ("anomaly", "anomaly_recovery"):
                payload["parse_mode"] = "HTML"
            response = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json=payload,
                timeout=12,
            )
            response.raise_for_status()
            body = response.json()
            if not body.get("ok"):
                raise RuntimeError("Telegram did not confirm delivery")

            with conn.transaction():
                conn.execute(
                    """
                    UPDATE notification_deliveries
                    SET status='sent', attempt_count=attempt_count+1,
                        attempted_at=now(), sent_at=now(),
                        external_message_id=%s, last_error=NULL
                    WHERE delivery_id=%s
                    """,
                    (str(body["result"]["message_id"]), delivery_id),
                )
                conn.execute(
                    """
                    INSERT INTO notification_delivery_attempts(
                        delivery_id, outcome, response_code
                    ) VALUES (%s, 'sent', 200)
                    """,
                    (delivery_id,),
                )
            sent += 1
        except Exception as exc:
            with conn.transaction():
                conn.execute(
                    """
                    UPDATE notification_deliveries
                    SET status='failed', attempt_count=attempt_count+1,
                        attempted_at=now(), last_error=%s
                    WHERE delivery_id=%s
                    """,
                    (type(exc).__name__, delivery_id),
                )
                conn.execute(
                    """
                    INSERT INTO notification_delivery_attempts(
                        delivery_id, outcome, error_type
                    ) VALUES (%s, 'failed', %s)
                    """,
                    (delivery_id, type(exc).__name__),
                )
            log.warning(
                "Telegram delivery failed for delivery_id=%s (%s)",
                delivery_id,
                type(exc).__name__,
            )
    return sent


def run():
    missing_logged = False
    while True:
        try:
            with psycopg.connect(conninfo()) as conn:
                if not prepare(conn):
                    if not missing_logged:
                        log.warning(
                            "Telegram credentials are not configured; delivery queue is idle."
                        )
                    missing_logged = True
                else:
                    missing_logged = False
                    enqueue(conn)
                    count = deliver(conn)
                    if count:
                        log.info("Telegram notifications delivered: %s", count)
        except Exception as exc:
            log.error("Notification worker cycle failed (%s)", type(exc).__name__)
        time.sleep(POLL)


if __name__ == "__main__":
    run()
