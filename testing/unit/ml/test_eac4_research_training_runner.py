from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.training import train_eac4_reanalysis_research as runner
from ml.training.training_gate import TrainingReleaseBlocked


def test_research_runner_checks_release_before_loading_data(monkeypatch):
    def block(_task):
        raise TrainingReleaseBlocked("approval missing")

    def forbidden_load(_path):
        raise AssertionError("dataset loading must not happen before release approval")

    monkeypatch.setattr(runner, "require_training_release", block)
    monkeypatch.setattr(runner, "load_candidate", forbidden_load)
    with pytest.raises(TrainingReleaseBlocked, match="approval missing"):
        runner.main()


def test_research_runner_uses_exact_manifest_returned_by_approval(
    tmp_path, monkeypatch
):
    approved_manifest = tmp_path / "approved_manifest.json"
    approved_manifest.write_text(json.dumps({"approval": "bound"}), encoding="utf-8")
    loaded = {}

    monkeypatch.setattr(
        runner,
        "require_training_release",
        lambda task: {
            "task": task,
            "dataset_manifest_path": str(approved_manifest),
            "status": "APPROVED",
        },
    )
    monkeypatch.setattr(
        runner,
        "load_candidate",
        lambda path: (
            loaded.setdefault("path", Path(path)) or None,
            {"placeholder": True},
        ),
    )

    def fake_fit(data, manifest, release):
        loaded["manifest"] = manifest
        loaded["release"] = release
        return {"result": "research-only"}

    monkeypatch.setattr(runner, "fit_research_models", fake_fit)
    result = runner.main()
    assert result == 0
    assert loaded["path"] == approved_manifest.resolve()
    assert loaded["release"]["dataset_manifest_sha256"]
