# 10 Notifications

Notification delivery and platform telemetry collectors. Runtime modules remain under `monitoring/notifications/` because existing Python imports, Docker build contexts and Compose mounts depend on their established paths.

## Current implementation

- [monitoring/notifications/](../monitoring/notifications/)
- [docker-compose.yml](../docker-compose.yml)
- [postgres/migrations/](../postgres/migrations/)

## Compatibility boundary

This folder represents the Notifications capability in the approved repository layout. It does not introduce an additional `Notification_Workers/` layer. Keep executable modules at their current paths until a separately reviewed migration updates all dependent imports, containers, tests and operational configuration.
