# 10 Notifications

Operational notification delivery and platform telemetry workers.

- `notifications/worker.py`: Telegram delivery, deduplication, cooldowns and retry history.
- `notifications/platform_collector.py`: read-only Docker telemetry and lifecycle transitions into the OLTP notification ledger.
- Compose runs both modules using the container import path `monitoring.notifications.*`; the image assembles the two source layers into that stable runtime package path.
- PostgreSQL OLTP migrations are maintained in `12_Infrastructure_DevOps/PostgreSQL/migrations/`.
