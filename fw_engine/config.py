from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def project_root() -> Path:
    # fw_engine/ is a top-level directory in the repo
    return Path(__file__).resolve().parent.parent


def config_dir() -> Path:
    base = project_root() / "config" / "failure_witness"
    if base.exists():
        return base
    return project_root() / "config"


def load_config(name: str) -> dict[str, Any]:
    path = config_dir() / name
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)
