from __future__ import annotations

import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
panel_root = root / "data/processed/ml_multisource_v6"
manifest_path = panel_root / "panel_manifest.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


rebound = []
for name, metadata in manifest["panels"].items():
    current_path = root / metadata["file"]
    candidate = panel_root / Path(metadata["file"]).name
    if not candidate.is_file():
        raise FileNotFoundError(f"v6 copied panel does not exist: {candidate}")
    candidate_hash = sha256(candidate)
    if candidate_hash != metadata["sha256"]:
        raise RuntimeError(f"v6 copied panel hash differs from registry for {name}")
    metadata["file"] = candidate.relative_to(root).as_posix()
    rebound.append(name)

manifest_path.write_text(
    json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
)
print(
    {
        "rebound_panels": len(rebound),
        "paths_all_point_to_v6": all(
            metadata["file"].startswith("data/processed/ml_multisource_v6/")
            for metadata in manifest["panels"].values()
        ),
        "panel_count": len(manifest["panels"]),
    }
)
