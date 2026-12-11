# 11 Monitoring Quality

Cross-layer health, anomaly rules, operational read models, validation, logs and telemetry foundations.

## Runtime package

- `monitoring/oltp_repository.py`: operational dashboard read models.
- `monitoring/alerts/`: anomaly rules and alert classification.
- `monitoring/requirements.txt`: runtime dependencies.
- Notification delivery/collector workers are separated into `10_Notifications/notifications/`.

## Areas

- [Data_Quality](./Data_Quality/README.md)
- [Pipeline_Health](./Pipeline_Health/README.md)
- [Logging](./Logging/README.md)
- [Validation](./Validation/README.md)
