from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCKERFILE = ROOT / "12_Infrastructure_DevOps" / "Docker" / "monitoring.Dockerfile"


def test_monitoring_image_default_command_targets_a_copied_module() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    match = re.search(r"^CMD\s+(\[.*\])\s*$", dockerfile, flags=re.MULTILINE)
    assert match is not None, "monitoring image must declare an exec-form default CMD"

    command = json.loads(match.group(1))
    assert command[:3] == ["python", "-u", "-m"]
    assert command[3] == "monitoring.notifications.worker"
    assert (ROOT / "10_Notifications" / "notifications" / "worker.py").is_file()
    assert "COPY 10_Notifications/notifications /app/monitoring/notifications" in dockerfile
    assert "monitoring.alerts.anomaly_detector" not in dockerfile
